"""Build a reproducible offline AI Team skill ZIP from the repository."""

import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import stat
import sys
import zipfile

if __package__:
    from .skill_audit import SKILL_FILES, create_output, ordinary
else:
    from skill_audit import SKILL_FILES, create_output, ordinary

if os.name == "nt":
    import ctypes
    from ctypes import wintypes

    # lstat may follow reparse points that are not name surrogates on Windows.
    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _get_attributes = _kernel32.GetFileAttributesW
    _get_attributes.argtypes = (wintypes.LPCWSTR,)
    _get_attributes.restype = wintypes.DWORD


SKILL_ROOT = Path(__file__).resolve().parents[1] / "skills" / "ai-team"
MAX_BYTES = 2 * 1024 * 1024
MAX_LINES = 4096
ZIP_DATE = (1980, 1, 1, 0, 0, 0)
REFERENCE_NAMES = {path.split("/")[1] for path in SKILL_FILES[1:]}
WINDOWS_DEVICES = {"con", "prn", "aux", "nul", "conin$", "conout$"} | {
    prefix + digit for prefix in ("com", "lpt") for digit in "123456789¹²³"
}


class PackError(Exception):
    pass


class PackParser(argparse.ArgumentParser):
    def error(self, _message):
        raise PackError("参数无效，请使用 --help 查看用法。")


def require_ordinary(path, file_type, label):
    try:
        if os.name == "nt":
            attributes = _get_attributes(os.fspath(path))
            if attributes == 0xFFFFFFFF:
                raise OSError
            if attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                raise PackError(f"来源 {label} 是链接或重解析点。")
        info = path.lstat()
    except OSError:
        raise PackError(f"来源 {label} 缺失或无法读取。") from None
    if not ordinary(info, file_type):
        raise PackError(f"来源 {label} 必须是普通文件或目录，不允许链接。")
    return info


def check_directory(path, expected, label):
    require_ordinary(path, stat.S_ISDIR, label)
    try:
        entries = {entry.name for entry in path.iterdir()}
    except OSError:
        raise PackError(f"无法读取来源目录 {label}。") from None
    if expected - entries:
        raise PackError(f"来源目录 {label} 缺少白名单条目。")
    if entries - expected:
        raise PackError(f"来源目录 {label} 包含额外文件或目录。")


def open_source(path, flags):
    return os.open(path, flags | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))


def require_single_link(info, relative):
    if info.st_nlink > 1:
        raise PackError(f"来源文档 {relative} 存在硬链接。")


def read_document(path, relative, remaining):
    expected = require_ordinary(path, stat.S_ISREG, relative)
    require_single_link(expected, relative)
    try:
        with open(path, "rb", opener=open_source) as stream:
            opened = os.fstat(stream.fileno())
            if not ordinary(opened, stat.S_ISREG) or not os.path.samestat(expected, opened):
                raise PackError(f"来源文档 {relative} 在读取前发生变化。")
            require_single_link(opened, relative)
            raw = stream.read(remaining + 1)
    except OSError:
        raise PackError(f"无法读取来源文档 {relative}。") from None
    if len(raw) > remaining:
        raise PackError("来源文档的总字节数超过 2 MiB。")
    try:
        content = raw.decode("utf-8-sig")
    except UnicodeError:
        raise PackError(f"来源文档 {relative} 不是有效的 UTF-8。") from None
    if not content.strip() or "\x00" in content:
        raise PackError(f"来源文档 {relative} 为空、仅含空白或含 NUL 字符。")
    if len(content.splitlines()) > MAX_LINES:
        raise PackError(f"来源文档 {relative} 超过 {MAX_LINES} 个逻辑行。")
    return raw


def build_package(source):
    require_ordinary(source.parent, stat.S_ISDIR, "skills")
    check_directory(source, {"SKILL.md", "references"}, "ai-team")
    check_directory(source / "references", REFERENCE_NAMES, "ai-team/references")

    files = []
    remaining = MAX_BYTES
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_STORED, allowZip64=False) as archive:
        for relative in SKILL_FILES:
            raw = read_document(source / relative, relative, remaining)
            remaining -= len(raw)
            member = zipfile.ZipInfo(f"ai-team/{relative}", ZIP_DATE)
            member.create_system = 3
            member.create_version = member.extract_version = 20
            member.external_attr = (stat.S_IFREG | 0o644) << 16
            archive.writestr(member, raw)
            files.append({"path": member.filename, "size": len(raw), "sha256": hashlib.sha256(raw).hexdigest()})

    blob = buffer.getvalue()
    if len(blob) > MAX_BYTES:
        raise PackError("生成的 ZIP 超过 2 MiB。")
    return blob, {
        "schema": 1, "sha256": hashlib.sha256(blob).hexdigest(), "size": len(blob),
        "count": len(files), "files": files,
    }


def output_path(raw, source):
    if os.path.basename(raw) in ("", ".", "..") or "\x00" in raw:
        raise PackError("输出文件路径无效。")
    destination = Path(raw)
    if os.name == "nt":
        parts = destination.parts[1:] if destination.anchor else destination.parts
        if destination.drive.startswith("\\\\") or any(
            part != ".." and (
                part.endswith((".", " ")) or any(char in part for char in ':<>"|?*')
                or part.split(".", 1)[0].rstrip().casefold() in WINDOWS_DEVICES
            )
            for part in parts
        ):
            raise PackError("输出文件路径无效，请指定本地普通文件名。")

    try:
        source = source.resolve(strict=True)
        lexical = Path(os.path.abspath(raw))
        if lexical.is_relative_to(source):
            raise PackError("输出文件不能位于技能来源树内。")
        parent = destination.parent.resolve(strict=True)
        if not parent.is_dir():
            raise PackError("输出的父目录必须是已有目录。")
        if parent.is_relative_to(source) or any(
            parent.samefile(directory) for directory in (source, source / "references")
        ):
            raise PackError("输出文件不能位于技能来源树内。")
    except (OSError, ValueError, RuntimeError):
        raise PackError("无法访问输出的父目录，请确认该目录已存在。") from None
    return parent / destination.name


def pack(source, raw_output):
    blob, receipt = build_package(source)
    destination = output_path(raw_output, source)
    stream = None
    try:
        with open(destination, "xb", opener=create_output) as stream:
            stream.write(blob)
    except OSError:
        if stream is not None:
            raise PackError("ZIP 写入失败，请检查新建的输出文件是否完整。") from None
        # Some platforms report access denied when the target is an existing directory.
        if os.path.lexists(destination):
            raise PackError("输出目标已存在。") from None
        raise PackError("无法独占创建输出文件，请检查路径和权限。") from None
    return receipt


def write_message(stream, message):
    try:
        print(message, file=stream, flush=True)
        return True
    except (OSError, ValueError):
        # Avoid a second flush of a broken pipe at interpreter shutdown.
        try:
            stream.close()
        except (OSError, ValueError):
            pass
        return False


def main(argv=None):
    parser = PackParser(prog="skill_pack.py", description="离线打包 AI Team 仓库技能源文件。",
                        allow_abbrev=False)
    parser.add_argument("--out", required=True, metavar="NEW.zip", help="独占创建的 ZIP 文件路径")
    parser.add_argument("--json", action="store_true", help="在标准输出写入单条 JSON 回执")
    try:
        args = parser.parse_args(argv)
        receipt = pack(SKILL_ROOT, args.out)
        message = json.dumps(receipt) if args.json else (
            f"AI Team 技能包已创建，包含 {receipt['count']} 个文件，共 {receipt['size']} 字节。\n"
            f"SHA-256 {receipt['sha256']}"
        )
        if write_message(sys.stdout, message):
            return 0
        raise PackError("技能包已创建，但无法写入标准输出。")
    except PackError as error:
        write_message(sys.stderr, str(error))
    except (OSError, ValueError, RuntimeError):
        write_message(sys.stderr, "无法读取来源或生成技能包。")
    return 2


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    sys.exit(main())
