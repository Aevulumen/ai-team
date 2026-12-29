"""Compare two standalone AI Team documentation ZIPs without extracting them."""

import argparse
from dataclasses import dataclass
from difflib import unified_diff
import hashlib
import io
from itertools import islice
import json
import os
from pathlib import Path
import stat
import struct
import sys
import zipfile
import zlib

if __package__:
    from .skill_audit import create_output
else:
    from skill_audit import create_output


MAX_ZIP_BYTES = 2 * 1024 * 1024
MAX_UNPACKED_BYTES = 2 * 1024 * 1024
MAX_ENTRIES = 128
MAX_PATH_LENGTH = 512
MAX_LINES = 4096
REQUIRED_FILE = "ai-team/SKILL.md"
MARKER = "__COMPARE_JSON__"
DATA_SCRIPT = f'<script id="compare-data" type="application/json">{MARKER}</script>'
SCRIPT_ESCAPES = str.maketrans({"<": r"\u003c", ">": r"\u003e", "&": r"\u0026"})
STATUS_LABELS = {"added": "新增", "removed": "删除", "modified": "修改", "unchanged": "无变化"}
WINDOWS_DEVICES = {"con", "prn", "aux", "nul", "conin$", "conout$"} | {
    prefix + digit for prefix in ("com", "lpt") for digit in "123456789¹²³"
}


class CompareError(Exception):
    pass


class CompareParser(argparse.ArgumentParser):
    def error(self, _message):
        raise CompareError("参数无效。用法：skill_compare.py BEFORE.zip AFTER.zip [--json] [--html NEWFILE]")


@dataclass
class Document:
    raw: bytes
    lines: list[str]

    def metadata(self):
        return {"sha256": hashlib.sha256(self.raw).hexdigest(), "size": len(self.raw)}


def entry_path(info):
    # orig_filename preserves NULs and backslashes that ZipInfo can normalize away.
    name = info.orig_filename
    if len(name) > MAX_PATH_LENGTH:
        raise CompareError(f"ZIP 条目路径超出 {MAX_PATH_LENGTH} 个字符的上限。")
    directory = name.endswith("/")
    parts = name.removesuffix("/").split("/")
    if parts[0] != "ai-team" or any(
        not part or not part.isprintable() or part.endswith((".", " "))
        or any(char in part for char in '\\:<>"|?*')
        or part.split(".", 1)[0].rstrip().casefold() in WINDOWS_DEVICES
        for part in parts
    ):
        raise CompareError("ZIP 含非法路径，路径必须位于 ai-team/ 下。")
    if not directory and (len(parts) < 2 or not parts[-1].lower().endswith(".md")):
        raise CompareError("ZIP 只能包含 ai-team/ 目录及其下的 Markdown 文件。")
    return parts, directory


def read_entry(archive, blob, info, directory):
    attrs = info.external_attr
    expected_type = stat.S_IFDIR if directory else stat.S_IFREG
    # Reject DOS volume labels and Windows reparse points as well as special Unix types.
    if stat.S_IFMT(attrs >> 16) not in (0, expected_type) or attrs & 0x408:
        raise CompareError("ZIP 含特殊文件条目。")
    if not directory and attrs & 0x10:
        raise CompareError("ZIP 条目类型与路径不符。")
    if info.flag_bits & ~0x080E:
        raise CompareError("ZIP 含加密条目或不支持的条目标志。")
    if info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
        raise CompareError("ZIP 条目仅支持 Store 和 Deflate 压缩方式。")
    if directory and info.file_size:
        raise CompareError("ZIP 目录条目含文件数据。")

    # ZipFile checks the local header, filename and entry bounds on open.
    with archive.open(info):
        flags, method, crc, packed, size, name_len, extra_len = struct.unpack_from(
            "<HH4xIIIHH", blob, info.header_offset + 6
        )
    if flags != info.flag_bits or method != info.compress_type:
        raise CompareError("ZIP 条目的本地标志或压缩方式与目录记录不符。")
    if not flags & 0x08 and (
        crc != info.CRC or packed not in (info.compress_size, 0xFFFFFFFF)
        or size not in (info.file_size, 0xFFFFFFFF)
    ):
        raise CompareError("ZIP 条目的本地大小或校验值与目录记录不符。")

    start = info.header_offset + 30 + name_len + extra_len
    data = blob[start:start + info.compress_size]
    if method == zipfile.ZIP_DEFLATED:
        # A forged size must not hide extra data or leave an unfinished stream.
        inflater = zlib.decompressobj(-zlib.MAX_WBITS)
        data = inflater.decompress(data, info.file_size + 1)
        if not inflater.eof or inflater.unused_data:
            raise CompareError("ZIP 条目的压缩数据不完整或越界。")
    if len(data) != info.file_size or zlib.crc32(data) != info.CRC:
        raise CompareError("ZIP 条目的数据大小或校验值无效。")
    return data


def read_documents(archive, blob):
    entries = archive.infolist()
    if len(entries) > MAX_ENTRIES or sum(info.file_size for info in entries) > MAX_UNPACKED_BYTES:
        raise CompareError("ZIP 超出 128 个条目或 2 MiB 解压数据的上限。")

    documents = {}
    explicit_paths = set()
    paths = {}
    for info in entries:
        parts, directory = entry_path(info)
        path = "/".join(parts)
        if path in explicit_paths:
            raise CompareError("ZIP 含重复路径。")
        explicit_paths.add(path)
        prefix = parts[0]
        for index, part in enumerate(parts):
            if index:
                prefix += "/" + part
            entry = (prefix, directory or index < len(parts) - 1)
            if paths.setdefault(prefix.casefold(), entry) != entry:
                raise CompareError("ZIP 含大小写或文件与目录冲突。")

        raw = read_entry(archive, blob, info, directory)
        if not directory:
            content = raw.decode("utf-8-sig")
            if "\x00" in content:
                raise CompareError("Markdown 文件含 NUL 字符。")
            lines = content.splitlines()
            if len(lines) > MAX_LINES:
                raise CompareError("单个 Markdown 文件超出 4096 个逻辑行的上限。")
            documents[path] = Document(raw, lines)

    if REQUIRED_FILE not in documents:
        raise CompareError("ZIP 缺少 ai-team/SKILL.md。")
    return documents


def read_package(path, label):
    try:
        if not path.is_file():
            raise CompareError("无法读取普通 ZIP 文件。")
        with path.open("rb") as stream:
            blob = stream.read(MAX_ZIP_BYTES + 1)
        if len(blob) > MAX_ZIP_BYTES:
            raise CompareError("ZIP 包体超出 2 MiB 上限。")
        with zipfile.ZipFile(io.BytesIO(blob)) as archive:
            documents = read_documents(archive, blob)
    except CompareError as error:
        raise CompareError(f"{label}：{error}") from None
    except UnicodeError:
        raise CompareError(f"{label}：无法解码 ZIP 路径或 UTF-8 Markdown 文件。") from None
    except (OSError, ValueError, zipfile.BadZipFile, RuntimeError, EOFError, struct.error, zlib.error):
        raise CompareError(f"{label}：ZIP 无法读取、已损坏或使用了不支持的格式。") from None

    package = {"name": path.name, "sha256": hashlib.sha256(blob).hexdigest(), "count": len(documents)}
    return package, documents


def compare_file(path, before, after):
    if before is None:
        status = "added"
    elif after is None:
        status = "removed"
    elif before.raw == after.raw:
        status = "unchanged"
    else:
        status = "modified"

    diff = []
    if status != "unchanged":
        old_lines = before.lines if before is not None else []
        new_lines = after.lines if after is not None else []
        # Skip exactly the two generated headers, retaining source lines beginning with +/-.
        diff = list(islice(unified_diff(old_lines, new_lines, lineterm=""), 2, None))
    return {
        "path": path,
        "status": status,
        "before": before.metadata() if before is not None else None,
        "after": after.metadata() if after is not None else None,
        "additions": sum(line.startswith("+") for line in diff),
        "deletions": sum(line.startswith("-") for line in diff),
        "format_only": status == "modified" and not diff,
        "diff": diff,
    }


def compare_packages(old_path, new_path):
    before, old_files = read_package(old_path, "旧包")
    after, new_files = read_package(new_path, "新包")
    files = [compare_file(path, old_files.get(path), new_files.get(path))
             for path in sorted(old_files.keys() | new_files.keys())]
    summary = dict.fromkeys(STATUS_LABELS, 0)
    for file in files:
        summary[file["status"]] += 1
    return {"schema": 1, "before": before, "after": after, "summary": summary, "files": files}


def write_html(destination, serialized):
    filename = os.path.basename(destination)
    if filename in ("", ".", "..") or (os.name == "nt" and ":" in filename):
        raise CompareError("HTML 目标路径无效。")
    template_path = Path(__file__).resolve().with_name("skill_compare.html")
    template = template_path.read_text(encoding="utf-8-sig")
    if template.count(MARKER) != 1 or template.count(DATA_SCRIPT) != 1:
        raise CompareError("HTML 模板必须恰有一个完整的数据标记。")
    html = template.replace(MARKER, serialized.translate(SCRIPT_ESCAPES))
    try:
        with open(destination, "x", encoding="utf-8", newline="", opener=create_output) as stream:
            stream.write(html)
    except FileExistsError:
        raise CompareError("HTML 目标已存在。") from None


def write_stdout(content):
    try:
        print(content, flush=True)
    except (OSError, ValueError):
        # Close the failed stream so interpreter shutdown does not try to flush it again.
        try:
            sys.stdout.close()
        except OSError:
            pass
        raise CompareError("无法写入标准输出。") from None


def main(argv=None):
    parser = CompareParser(prog="skill_compare.py", description="离线对比两个 AI Team 技能 ZIP 的源文件。",
                           allow_abbrev=False)
    parser.add_argument("before", metavar="BEFORE.zip", help="旧版技能包")
    parser.add_argument("after", metavar="AFTER.zip", help="新版技能包")
    parser.add_argument("--json", action="store_true", help="将包含文档差异的 JSON 写入标准输出")
    parser.add_argument("--html", metavar="NEWFILE", help="独占创建包含文档差异的离线 HTML 报告")
    try:
        args = parser.parse_args(argv)
        report = compare_packages(Path(args.before), Path(args.after))
        if args.json or args.html is not None:
            # JSON escapes preserve all Unicode text even through legacy Windows pipes.
            serialized = json.dumps(report, ensure_ascii=True)
        if args.html is not None:
            write_html(args.html, serialized)
        if args.json:
            write_stdout(serialized)
        else:
            summary = report["summary"]
            brief = "，".join(f"{label} {summary[status]}" for status, label in STATUS_LABELS.items())
            write_stdout(f"技能包对比 · {brief}\n"
                         "仅为静态源文件对比，不能证明已安装、已加载或权限已生效。\n"
                         "JSON 和 HTML 报告包含文档差异。")
        return int(any(report["summary"][status] for status in ("added", "removed", "modified")))
    except CompareError as error:
        print(error, file=sys.stderr)
    except (OSError, ValueError, RuntimeError):
        print("无法读取 HTML 模板、创建目标文件或写入输出。", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
