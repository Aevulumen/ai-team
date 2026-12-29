"""Create and check local handoff manifests with Python 3.9+."""

import argparse
import hashlib
import json
import os
import re
import stat
import sys
from pathlib import Path

if __package__:
    from .skill_audit import create_output
else:
    from skill_audit import create_output

MAX_ENTRIES = 1000
MAX_PATH = 512
MAX_MANIFEST = 2 * 1024 * 1024
CHUNK_SIZE = 1024 * 1024
ROLES = ("protect", "edit", "create")
HEX_SHA256 = re.compile(r"[0-9a-f]{64}")
INVALID_COMPONENT = re.compile(r'[<>:"\\|?*\x00-\x1f\x7f-\x9f\u2028-\u202e\u2066-\u2069\ud800-\udfff]')
RESERVED_NAME = re.compile(r"CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|(?:COM|LPT)[1-9¹²³]")
TEMPLATE = Path(__file__).resolve().with_suffix(".html")
MARKER = '<script id="guard-data" type="application/json">__GUARD_JSON__</script>'
READ_FLAGS = (
    os.O_RDONLY
    | getattr(os, "O_BINARY", 0)
    | getattr(os, "O_NONBLOCK", 0)
)


class GuardError(Exception):
    pass


def valid_component(name):
    return (
        bool(name)
        and not name.endswith((".", " "))
        and not INVALID_COMPONENT.search(name)
        and not RESERVED_NAME.fullmatch(name.split(".", 1)[0].rstrip(" ").upper())
    )


def validate_paths(entries):
    if not 1 <= len(entries) <= MAX_ENTRIES:
        raise GuardError("清单条目数须为 1 到 1000。")

    keys = set()
    for entry in entries:
        path = entry["path"]
        if type(path) is not str or len(path) > MAX_PATH:
            raise GuardError("清单包含非法相对路径。")
        parts = path.split("/")
        if not all(valid_component(part) for part in parts):
            raise GuardError("清单包含非法相对路径。")
        key = tuple(part.casefold() for part in parts)
        if key in keys:
            raise GuardError("清单包含重复路径或大小写冲突。")
        keys.add(key)

    for key in keys:
        if any(key[:length] in keys for length in range(1, len(key))):
            raise GuardError("清单包含文件与子路径冲突。")


def unique_fields(pairs):
    fields = {}
    for key, value in pairs:
        if key in fields:
            raise GuardError("清单 JSON 包含重复字段。")
        fields[key] = value
    return fields


def parse_manifest(raw):
    if len(raw) > MAX_MANIFEST:
        raise GuardError("清单超过 2 MiB。")
    try:
        manifest = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_fields)
    except (ValueError, RecursionError):
        raise GuardError("清单须为无 BOM 的 UTF-8 JSON。") from None

    if (
        not isinstance(manifest, dict)
        or manifest.keys() != {"schema", "files"}
        or type(manifest["schema"]) is not int
        or manifest["schema"] != 1
        or not isinstance(manifest["files"], list)
    ):
        raise GuardError("清单结构或版本无效。")

    entries = manifest["files"]
    if not 1 <= len(entries) <= MAX_ENTRIES:
        raise GuardError("清单条目数须为 1 到 1000。")
    for entry in entries:
        if not isinstance(entry, dict) or entry.keys() != {"path", "role", "sha256"}:
            raise GuardError("清单条目字段无效。")
        role, digest = entry["role"], entry["sha256"]
        if role not in ROLES:
            raise GuardError("清单条目角色无效。")
        if role == "create":
            if digest is not None:
                raise GuardError("新增条目的原始指纹须为 null。")
        elif type(digest) is not str or not HEX_SHA256.fullmatch(digest):
            raise GuardError("原始指纹须为 64 位小写十六进制 SHA-256。")

    validate_paths(entries)
    return sorted(entries, key=lambda entry: entry["path"])


def is_link(info):
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)
    )


def checked_root(path):
    if not path:
        raise GuardError("请指定根目录。")
    root = Path(path)
    info = root.lstat()
    if is_link(info) or not stat.S_ISDIR(info.st_mode):
        raise GuardError("根目录须是实际存在的普通目录。")
    return root.resolve(strict=True)


def entry_stat(root, relative):
    parts = relative.split("/")
    path = root
    for index, part in enumerate(parts):
        path = path / part
        try:
            info = path.lstat()
        except FileNotFoundError:
            return None
        required_type = stat.S_ISREG if index == len(parts) - 1 else stat.S_ISDIR
        if is_link(info) or not required_type(info.st_mode):
            raise OSError("条目路径类型不正确。")
    return info


def file_stamp(info):
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns)


def read_entry(root, relative, hash_file=True):
    try:
        initial = entry_stat(root, relative)
        if initial is None:
            return "missing", None
        if not hash_file:
            return "present", None

        flags = READ_FLAGS | getattr(os, "O_NOFOLLOW", 0)
        digest = hashlib.sha256()
        with os.fdopen(os.open(root / relative, flags), "rb") as source:
            opened = os.fstat(source.fileno())
            current = entry_stat(root, relative)
            if (
                not stat.S_ISREG(opened.st_mode)
                or current is None
                or file_stamp(opened) != file_stamp(initial)
                or file_stamp(opened) != file_stamp(current)
            ):
                return "unreadable", None
            for chunk in iter(lambda: source.read(CHUNK_SIZE), b""):
                digest.update(chunk)
            final = entry_stat(root, relative)
            if (
                final is None
                or file_stamp(final) != file_stamp(opened)
                or file_stamp(os.fstat(source.fileno())) != file_stamp(opened)
            ):
                return "unreadable", None
        return "present", digest.hexdigest()
    except OSError:
        return "unreadable", None


def path_key(path):
    # Windows resolve() may preserve an extended prefix on only one side.
    if os.name == "nt":
        value = str(path)
        if value.startswith(("\\\\?\\", "\\\\.\\")):
            value = value[4:]
            if value[:4].lower() == "unc\\":
                value = "\\\\" + value[4:]
            path = Path(value)
    return tuple(part.casefold() for part in path.parts)


def write_new(root, output, entries, data):
    """Keep both output types disjoint from the declared files, including pending ones."""
    path = Path(output)
    if not valid_component(path.name):
        raise GuardError("输出文件名无效。")
    destination = path.parent.resolve(strict=True) / path.name
    output_keys = {path_key(path.absolute()), path_key(destination)}
    for entry in entries:
        target = root / entry["path"]
        keys = {path_key(target)}
        # A missing leaf can still have a long/short directory alias on Windows.
        # Never traverse a rejected link to find out where it points.
        if entry.get("status") in ("missing", "pending") or (
            "status" not in entry and entry["role"] == "create"
        ):
            keys.add(path_key(target.resolve()))
        for out in output_keys:
            for key in keys:
                if out[:len(key)] == key or key[:len(out)] == out:
                    raise GuardError("输出路径与清单条目冲突。")
    try:
        with open(destination, "xb", opener=create_output) as handle:
            handle.write(data)
    except FileExistsError:
        raise GuardError("输出文件已存在，禁止覆盖。") from None


def snapshot(root, output, roles):
    entries = [
        {"path": relative, "role": role, "sha256": None}
        for role, paths in roles.items()
        for relative in paths
    ]
    validate_paths(entries)
    entries.sort(key=lambda entry: entry["path"])

    for entry in entries:
        relative = entry["path"]
        role = entry["role"]
        state, digest = read_entry(root, relative, hash_file=role != "create")
        required_state = "missing" if role == "create" else "present"
        if state != required_state:
            raise GuardError(
                "新增条目须尚未存在，且现有父目录须为普通目录。"
                if role == "create"
                else "保护及编辑条目须为可读取的普通文件。"
            )
        entry["sha256"] = digest

    raw = (json.dumps({"schema": 1, "files": entries}, ensure_ascii=False) + "\n").encode("utf-8")
    if len(raw) > MAX_MANIFEST:
        raise GuardError("清单超过 2 MiB。")
    write_new(root, output, entries, raw)
    return hashlib.sha256(raw).hexdigest()


def build_report(root, raw, expected=None):
    """Verify exactly the bytes that will be parsed, before looking up any entries."""
    fingerprint = hashlib.sha256(raw).hexdigest()
    if expected is not None:
        if not re.fullmatch(r"[0-9a-fA-F]{64}", expected):
            raise GuardError("指定的清单 SHA-256 须为 64 位十六进制值。")
        if fingerprint != expected.lower():
            raise GuardError("清单指纹与指定值不符。请向发起者确认版本后再核验。")
    entries = parse_manifest(raw)
    files = []
    summary = dict(total=len(entries), blocked=0, changed=0, pending=0, unchanged=0)
    for entry in entries:
        relative, role, before = entry["path"], entry["role"], entry["sha256"]
        state, after = read_entry(root, relative)
        if state == "unreadable":
            status = "unreadable"
        elif role == "create":
            status = "pending" if state == "missing" else "created"
        elif state == "missing":
            status = "missing"
        else:
            status = "unchanged" if before == after else "changed"

        blocked = status in ("missing", "unreadable") or (
            role == "protect" and status == "changed"
        )
        group = "blocked" if blocked else ("changed" if status == "created" else status)
        summary[group] += 1
        files.append(dict(path=relative, role=role, status=status, before=before, after=after,
                          blocked=blocked))

    return dict(schema=1, manifest_sha256=fingerprint, pinned=expected is not None,
                verdict="blocked" if summary["blocked"] else "ok", summary=summary,
                files=files)


def read_manifest(path):
    with os.fdopen(os.open(path, READ_FLAGS), "rb") as source:
        if not stat.S_ISREG(os.fstat(source.fileno()).st_mode):
            raise GuardError("清单须为普通文件。")
        return source.read(MAX_MANIFEST + 1)


def html_bytes(report):
    template = TEMPLATE.read_text(encoding="utf-8")
    if template.count(MARKER) != 1:
        raise GuardError("报告模板须包含唯一的数据占位标记。")
    payload = json.dumps(report, ensure_ascii=True).translate(
        str.maketrans({"<": r"\u003c", ">": r"\u003e", "&": r"\u0026"})
    )
    tag = MARKER.replace("__GUARD_JSON__", payload)
    return template.replace(MARKER, tag).encode("utf-8")


class ChineseParser(argparse.ArgumentParser):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, allow_abbrev=False, **kwargs)

    def error(self, message):
        raise GuardError("命令或参数无效，请用 --help 查看用法。")


def print_report(report, as_json):
    if as_json:
        print(json.dumps(report, ensure_ascii=True))
        return
    result = "有阻断" if report["verdict"] == "blocked" else "无清单越界"
    print(
        "核验{}。共 {total} 项，阻断 {blocked} 项，待复核变动 {changed} 项，"
        "待创建 {pending} 项，未变 {unchanged} 项。".format(result, **report["summary"])
    )
    pin = "与指定值一致" if report["pinned"] else "未与指定值比对"
    print(f"清单 SHA-256 {report['manifest_sha256']}（{pin}）")
    print("仅核对清单点名的路径。写入权限、旧进程退出、恢复队列和独立审查均须另查。")


def main(argv=None):
    parser = ChineseParser(prog="handoff_guard.py", description="生成并核对本地交接清单。")
    commands = parser.add_subparsers(dest="command", required=True)
    snapshot_parser = commands.add_parser("snapshot", help="生成新清单并打印清单指纹")
    snapshot_parser.add_argument("--root", required=True, help="文件根目录")
    snapshot_parser.add_argument("--out", required=True, help="新清单路径")
    for role, label in zip(ROLES, ("须原样保留", "允许编辑", "预期新增")):
        snapshot_parser.add_argument(f"--{role}", action="append", default=[], metavar="PATH",
                                     help=f"{label}的相对路径，可重复指定，目录用 / 分隔")
    check_parser = commands.add_parser("check", help="核对清单，遇到阻断返回 1，输入或输出错误返回 2")
    check_parser.add_argument("--root", required=True, help="待核对的目录")
    check_parser.add_argument("--manifest", required=True, help="交接清单路径")
    check_parser.add_argument("--expect-sha256", metavar="HEX", help="发起者另行提供的清单指纹")
    check_parser.add_argument("--json", action="store_true", help="将机器可读的结果写到标准输出")
    check_parser.add_argument("--html", metavar="NEWFILE", help="另存离线报告，拒绝覆盖")

    try:
        args = parser.parse_args(argv)
        root = checked_root(args.root)
        if args.command == "snapshot":
            digest = snapshot(root, args.out, {role: getattr(args, role) for role in ROLES})
            print(f"已生成交接清单。原始 SHA-256 {digest}")
            return 0
        report = build_report(root, read_manifest(args.manifest), args.expect_sha256)
        if args.html is not None:
            write_new(root, args.html, report["files"], html_bytes(report))
        print_report(report, args.json)
        return 1 if report["verdict"] == "blocked" else 0
    except GuardError as error:
        print(f"错误　{error}", file=sys.stderr)
        return 2
    except (OSError, ValueError, RuntimeError):
        print("错误　无法读取目录、清单或模板，或无法独占创建输出文件。", file=sys.stderr)
        return 2


if __name__ == "__main__":
    # The CLI promises UTF-8 even when a redirected Windows stream uses a legacy code page.
    # Configure before creating files so a successful write cannot fail on a Chinese notice.
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    sys.exit(main())
