"""Compare an AI Team deployment with the repository's current raw bytes."""

import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import stat
import sys


if os.name == "nt":
    import ctypes
    from ctypes import wintypes
    import msvcrt

    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _create_file = _kernel32.CreateFileW
    _create_file.argtypes = (
        wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
        wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE,
    )
    _create_file.restype = wintypes.HANDLE
    _close_handle = _kernel32.CloseHandle
    _close_handle.argtypes = (wintypes.HANDLE,)
    _close_handle.restype = wintypes.BOOL
    _INVALID_HANDLE = wintypes.HANDLE(-1).value
    _GENERIC_WRITE = 0x40000000
    _CREATE_NEW = 1
    _FILE_ATTRIBUTE_NORMAL = 0x80
    _FILE_FLAG_OPEN_REPARSE_POINT = 0x00200000


CHECKS = Path(__file__).resolve().parent
REFERENCES = (
    "capabilities.md", "git.md", "models.md", "permissions.md", "persistence.md",
    "recovery.md", "review.md", "roles.md", "workflow.md",
)
SKILL_FILES = ("SKILL.md", *(f"references/{name}" for name in REFERENCES))
# Keep the deploy-only file distinct from an extra entry inside the skill tree.
SOUL = "/SOUL.md"
GROUPS = ("deploy", "agents", "claude")
STATUSES = ("ok", "missing", "changed", "extra", "unreadable")
MARKER = "__AUDIT_JSON__"
DATA_SCRIPT = f'<script id="audit-data" type="application/json">{MARKER}</script>'
SCRIPT_ESCAPES = str.maketrans({"<": r"\u003c", ">": r"\u003e", "&": r"\u0026"})
NOTE = "仅比较磁盘文件的原始字节，无法证明会话已加载技能。"
MIRROR_READ_HINT = "镜像有无法读取的项，请先检查读取权限或文件占用。"


class AuditError(Exception):
    pass


class AuditParser(argparse.ArgumentParser):
    def error(self, _message):
        raise AuditError("参数无效，请使用 --help 查看用法。")


def create_output(path, flags):
    """Opener for exclusive outputs shared by the four offline tools."""
    if os.name != "nt":
        return os.open(path, flags, 0o666)

    # Windows CRT exclusive creation can still follow a dangling symbolic link.
    handle = _create_file(path, _GENERIC_WRITE, 0, None, _CREATE_NEW,
                          _FILE_ATTRIBUTE_NORMAL | _FILE_FLAG_OPEN_REPARSE_POINT, None)
    if handle == _INVALID_HANDLE:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return msvcrt.open_osfhandle(handle, os.O_WRONLY | os.O_BINARY)
    except OSError:
        _close_handle(handle)
        raise


def ordinary(info, file_type):
    return file_type(info.st_mode) and not (
        os.name == "nt" and info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def require_directory(path):
    if not ordinary(path.lstat(), stat.S_ISDIR):
        raise OSError


def require_file(path):
    if not ordinary(path.lstat(), stat.S_ISREG):
        raise OSError


def file_hash(path):
    require_file(path)
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(65536), b""):
            digest.update(block)
    return digest.hexdigest()


def checked_hash(root, relative):
    path = root / relative
    for part in Path(relative).parts[:-1]:
        root = root / part
        require_directory(root)
    return file_hash(path)


def source_hashes():
    root = CHECKS.parent
    try:
        return {
            **{name: checked_hash(root, f"skills/ai-team/{name}") for name in SKILL_FILES},
            SOUL: checked_hash(root, "bots/neon/SOUL.md"),
        }
    except OSError:
        raise AuditError("仓库基准文件不全或无法读取。") from None


def inspect_file(path):
    try:
        return "ok", file_hash(path)
    except FileNotFoundError:
        return "missing", None
    except OSError:
        return "unreadable", None


def directory_entries(path):
    require_directory(path)
    return {entry.name for entry in path.iterdir()}


def inspect_references(root, parent_entries):
    try:
        entries = directory_entries(root / "references") if "references" in parent_entries else set()
    except OSError:
        return {f"references/{name}": ("unreadable", None) for name in REFERENCES}
    return {
        **{f"references/{name}": inspect_file(root / "references" / name)
           if name in entries else ("missing", None) for name in REFERENCES},
        **{f"references/{name}": ("extra", None) for name in entries.difference(REFERENCES)},
    }


def is_deploy_junction(path, target):
    if os.name != "nt":
        return False
    info = path.lstat()
    if getattr(info, "st_reparse_tag", 0) != stat.IO_REPARSE_TAG_MOUNT_POINT:
        return False
    # Windows readlink returns the substitution path in the extended namespace.
    link = os.readlink(path)
    if link.startswith("\\\\?\\UNC\\"):
        link = "\\\\" + link[8:]
    elif link.startswith("\\\\?\\"):
        link = link[4:]
    return Path(link) == target


def inspect_skill(home, name):
    mirror = home if name == "deploy" else home / f".{name}"
    skills = mirror / "skills"
    linked = False
    try:
        require_directory(mirror)
        if name == "claude" and is_deploy_junction(skills, home / "skills"):
            linked = True
            skills = home / "skills"
            try:
                require_directory(skills)
            except OSError:
                raise OSError from None
        else:
            require_directory(skills)
        root = skills / "ai-team"
        entries = directory_entries(root)
    except FileNotFoundError:
        return ("missing" if name == "deploy" else "absent"), {}
    except OSError:
        return "unreadable", {}

    files = {"SKILL.md": inspect_file(root / "SKILL.md") if "SKILL.md" in entries
             else ("missing", None)}
    files.update(inspect_references(root, entries))
    files.update({entry: ("extra", None) for entry in entries - {"SKILL.md", "references"}})
    return ("link" if linked else "ok"), files


def audit_group(home, name, source, deployed):
    location, observed = inspect_skill(home, name)
    prefix = "skills/ai-team/" if name == "deploy" else f".{name}/skills/ai-team/"
    if name == "deploy":
        observed[SOUL] = inspect_file(home / "SOUL.md")
    if location != "absent":
        for key in SKILL_FILES:
            observed.setdefault(key, (location, None))

    files = []
    for key, (status, actual) in sorted(observed.items()):
        expected = source.get(key) if status != "extra" else None
        if status == "ok" and actual != expected:
            status = "changed"
        deployed_hash = deployed.get(key, (None, None))[1]
        matches = actual == deployed_hash if actual is not None and deployed_hash is not None else None
        path = "SOUL.md" if key == SOUL else prefix + key
        files.append(dict(path=path, status=status, expected=expected, actual=actual,
                          matches_deploy=matches))

    counts = Counter(item["status"] for item in files)
    state = "drift" if len(files) != counts["ok"] else location
    summary = {status: counts[status] for status in STATUSES}
    return dict(name=name, state=state, summary=summary, files=files), observed


def diagnose(groups, snapshots):
    deploy, *mirrors = groups
    deployed = {key: value for key, value in snapshots[0].items() if key != SOUL}
    drifting = [index for index, group in enumerate(mirrors, 1) if group["state"] == "drift"]
    if deploy["summary"]["unreadable"]:
        return "deploy_unreadable"
    if deploy["state"] == "drift":
        return "mixed" if any(snapshots[index] != deployed for index in drifting) else "deploy_drift"
    if any(group["summary"]["unreadable"] for group in mirrors):
        return "mirror_unreadable"
    return "mirror_lag" if drifting else "ok"


def audit(home):
    source = source_hashes()
    groups, snapshots = [], []
    for name in GROUPS:
        group, snapshot = audit_group(home, name, source, snapshots[0] if snapshots else {})
        groups.append(group)
        snapshots.append(snapshot)
    diagnosis = diagnose(groups, snapshots)
    note = NOTE + MIRROR_READ_HINT if diagnosis == "mirror_unreadable" else NOTE
    return dict(schema=1, static_only=True, note=note, verdict="ok" if diagnosis == "ok" else "drift",
                diagnosis=diagnosis, groups=groups)


def write_html(raw_path, home, report):
    filename = os.path.basename(raw_path)
    if filename in ("", ".", "..") or (os.name == "nt" and ":" in filename):
        raise AuditError("HTML 目标路径无效。")
    try:
        parent = Path(raw_path).parent
        resolved = parent.resolve(strict=True)
        # Check both the requested location and the resolved directory, including aliases.
        for directory in {Path(os.path.abspath(parent)), resolved}:
            if any(home.samefile(part) for part in (directory, *directory.parents)):
                raise AuditError("HTML 目标必须位于 Bot 目录之外。")
        output = resolved / filename
        template_path = CHECKS / "skill_audit.html"
        require_file(template_path)
        template = template_path.read_text(encoding="utf-8")
        if template.count(MARKER) != 1 or DATA_SCRIPT not in template:
            raise AuditError("HTML 模板必须恰有一个审计数据标记。")
        embedded = json.dumps(report).translate(SCRIPT_ESCAPES)
        with open(output, "x", encoding="utf-8", newline="", opener=create_output) as stream:
            stream.write(template.replace(MARKER, embedded))
    except FileExistsError:
        raise AuditError("HTML 目标已存在。") from None
    except (OSError, RuntimeError, ValueError):
        raise AuditError("无法读取 HTML 模板或创建目标文件。") from None


def print_brief(report):
    labels = ("部署", "Agents 镜像", "Claude 镜像")
    states = dict(ok="一致", absent="未安装", drift="有差异", link="一致（Junction）")
    status_labels = ("一致", "缺失", "变更", "多余", "无法读取")
    print(f"AI Team 静态审计 · {states[report['verdict']]}（{report['diagnosis']}）")
    for label, group in zip(labels, report["groups"]):
        counts = "，".join(f"{title} {group['summary'][status]}"
                          for status, title in zip(STATUSES, status_labels))
        print(f"{label} · {states[group['state']]} · {counts}")
    print(report["note"])


def main(argv=None):
    parser = AuditParser(prog="skill_audit.py", description="静态检查 AI Team 部署和可选镜像。",
                         allow_abbrev=False)
    parser.add_argument("--bot-home", required=True, metavar="DIR")
    parser.add_argument("--json", action="store_true", help="将 JSON 写入标准输出")
    parser.add_argument("--html", metavar="NEWFILE", help="独占创建离线 HTML 报告")
    try:
        args = parser.parse_args(argv)
        try:
            if not args.bot_home:
                raise ValueError
            home = Path(args.bot_home).resolve(strict=True)
            require_directory(home)
        except (OSError, RuntimeError, ValueError):
            raise AuditError("Bot 目录无效或无法访问。") from None
        report = audit(home)
        if args.html is not None:
            write_html(args.html, home, report)
        if args.json:
            print(json.dumps(report))
        else:
            print_brief(report)
        return int(report["verdict"] == "drift")
    except AuditError as error:
        print(error, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
