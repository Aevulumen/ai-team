"""Compare two observations of one Orca retry chain. Never act on a receipt."""

import json
import sys
from typing import NamedTuple, Optional

if __package__:
    from . import dispatch_check as dc
else:
    import dispatch_check as dc


USAGE = ("用法  python checks/dispatch_counts.py [--json]\n"
         "从标准输入读取 UTF-8 JSON。示例见 checks/dispatch_counts.md。\n")
ZERO = {"review", "self_report", "duplicate", "preflight"}
MESSAGES = {
    "no_host": "无编排宿主，仅核对团队规则",
    "before_missing": "没有上次双源记录",
    "after_missing": "没有事后双源记录",
    "before_invalid": "上次记录不完整、冲突或不属目标链",
    "after_invalid": "事后记录不完整、冲突或并非目标派发",
    "relation": "历史回执与目标链的身份、关系或顺序冲突",
    "order": "派发顺序或前序关系不成立",
    "rollback": "同链计数回退，保留原始证据",
    "gap": "无法证明仅有一次相邻尝试",
    "unattributed": "事件归因证据不足",
    "bad_start": "启动标志需要复核",
    "breaker": "存在宿主熔断信号，立即停止自动恢复",
}


class Reading(NamedTuple):
    key: str
    parent: Optional[str]
    follow: Optional[str]
    status: Optional[str]
    count: Optional[int]


def identifier(value):
    if not isinstance(value, str) or not value or any(c.isspace() for c in value):
        raise ValueError
    return value


def field(row, key, alias):
    if key not in row:
        return row[alias]
    value = row[key]
    if alias in row and (type(value) is not type(row[alias]) or value != row[alias]):
        raise ValueError
    return value


def read_row(envelope, scope):
    """Unlike the terminal-only chain audit, a live baseline is legitimate."""
    if envelope["ok"] is not True:
        raise ValueError
    row = envelope["result"]["dispatch"]
    key = identifier(row["id"])
    parent, follow = dc.dispatch_links(row)
    if (field(row, "runId", "run_id") != scope["run"] or
            field(row, "taskId", "task_id") != scope["task"] or
            (parent is None) != (key == scope["root"]) or parent == key):
        raise ValueError
    # A bad counter doesn't erase a verified predecessor. Without that
    # distinction a replay of the parent could masquerade as the latest.
    try:
        count = field(row, "failureCount", "failure_count")
    except (KeyError, ValueError):
        count = None
    if type(count) is not int or not 0 <= count <= 2**31 - 1:
        count = None
    status = row.get("status")
    if status not in ("dispatched", "completed", "failed", "circuit_broken"):
        status = None
    return Reading(key, parent, follow, status, count)


def observation(data, side, reasons):
    if side not in data:
        reasons.append(side + "_missing")
        return None
    pair, scope = dc.obj(data[side]), data["scope"]
    try:
        if pair["host"] != scope["host"] or pair["root"] != scope["root"]:
            raise ValueError
        row = read_row(pair["worker"], scope)
        other = read_row(pair["latest"], scope)
        if (row.key, row.parent, row.follow) != (other.key, other.parent, other.follow):
            raise ValueError
        if side == "after" and row.key != scope["dispatch"]:
            raise ValueError
        # Reject contrary identity evidence, but don't require a Worker to
        # have exited. A settled Dispatch can still have a live session.
        status = row.status if row.status == other.status else None
        for name in ("worker", "latest"):
            view = pair[name]["result"]
            if not dc.matching_identity(view, row.key, scope["run"], scope["task"]):
                raise ValueError
            if not dc.matching_stage(view, row.status):
                status = None
        if status is None or row.count is None or row.count != other.count:
            reasons.append(side + "_invalid")
            return row._replace(status=status, count=None)
        return row
    except (KeyError, ValueError, TypeError):
        reasons.append(side + "_invalid")
        return None


def breaker(data, reasons):
    # Check both raw views before discarding mismatched or unreadable counts.
    if "start" in data:
        stop, valid = dc.start_signal(data["start"])
        if not valid:
            reasons.append("bad_start")
        if stop:
            return True
    for side in ("before", "after"):
        pair = dc.obj(data.get(side))
        for name in ("worker", "latest"):
            view = dc.obj(dc.obj(pair.get(name)).get("result"))
            if dc.broken_dispatch(view):
                return True
    return False


def conflicting_chain(links, root, tip):
    """At most three known rows. Reject forks and cycles, allow missing history."""
    parents = set()
    for key, claims in links.items():
        parent = claims.get("parent")
        if "parent" in claims and (parent is None) != (key == root):
            return True
        if parent is not None:
            if parent == tip or parent in parents:
                return True
            parents.add(parent)
        if key != root and claims.get("follow") is not None:
            return True
        seen = set()
        while key in links:
            if key in seen:
                return True
            seen.add(key)
            key = links[key].get("parent")
    source = links.get(root, {}).get("follow")
    return source in links or source in parents


def related_ids(rows, scope, after, same_root):
    """Bind all known retry ancestors before filtering either historical view."""
    bound = {after.key, scope["root"]}
    if after.parent is not None:
        bound.add(after.parent)
    parents = {}
    for key, row, _ in rows:
        if (same_root and scope["task"] in (row.get("taskId"), row.get("task_id"))
                and scope["run"] in (row.get("runId"), row.get("run_id"))):
            bound.add(key)
        for alias in ("retryOfDispatchId", "retry_of_dispatch_id"):
            parent = row.get(alias)
            if isinstance(parent, str) and parent:
                parents.setdefault(key, set()).add(parent)
    # Never traverse a follow-up to its source Task.
    pending = list(bound)
    while pending:
        for parent in parents.get(pending.pop(), ()):
            if parent not in bound:
                bound.add(parent)
                pending.append(parent)
    return bound


def conflicting_link(data, after):
    """Earlier views can disprove a link even when they cannot prove a count."""
    scope = data["scope"]
    pair = dc.obj(data.get("before"))
    if pair.get("host") != scope["host"]:
        return False
    root = scope["root"]
    rows = []
    for name in ("worker", "latest"):
        result = dc.obj(dc.obj(pair.get(name)).get("result"))
        row = dc.obj(result.get("dispatch"))
        key = row.get("id")
        if isinstance(key, str) and key:
            rows.append((key, row, result))

    bound = related_ids(rows, scope, after, pair.get("root") == root)
    links = {after.key: {"parent": after.parent, "follow": after.follow}}
    for key, row, result in rows:
        if key not in bound:
            continue
        for alias, expected in (("taskId", scope["task"]), ("task_id", scope["task"]),
                                ("runId", scope["run"]), ("run_id", scope["run"])):
            if alias in row and row[alias] != expected:
                return True
        if not dc.matching_identity(result, key, scope["run"], scope["task"]):
            return True
        if "status" in row and not dc.matching_stage(result, row["status"]):
            return True
        status = row.get("status")
        if key == after.key:
            if status in ("completed", "failed", "circuit_broken") and status != after.status:
                return True
        elif after.key == root or status in ("completed", "circuit_broken"):
            return True
        try:
            claims = dc.link_evidence(row)
        except ValueError:
            return True
        known = links.setdefault(key, {})
        for field, value in claims.items():
            if known.setdefault(field, value) != value:
                return True

    source = links.get(root, {}).get("follow")
    if any(key == source and scope["task"] in (row.get("taskId"), row.get("task_id"))
           for key, row, _ in rows):
        return True
    return conflicting_chain(links, root, after.key)


def possible_rollback(data, after):
    """A successful earlier view may flag regression, never supply a total."""
    pair, scope = dc.obj(data.get("before")), data["scope"]
    if pair.get("host") != scope["host"] or pair.get("root") != scope["root"]:
        return False
    for name in ("worker", "latest"):
        try:
            earlier = read_row(pair[name], scope)
        except (KeyError, ValueError, TypeError):
            continue
        if earlier.status and earlier.count is not None and earlier.count > after.count:
            return True
    return False


def compare(data):
    if not isinstance(data, dict):
        raise ValueError
    event = data.get("event")
    if data == {"event": "no_host"}:
        return dict(schema=1, previous=None, delta=None, latest=None,
                    stop=False, reasons=["no_host"])
    if not isinstance(event, str) or event not in ZERO | {"single", "unknown"}:
        raise ValueError
    scope = dc.obj(data.get("scope"))
    for name in ("host", "run", "task", "root"):
        identifier(scope.get(name))
    if "after" in data or "dispatch" in scope:
        identifier(scope.get("dispatch"))
    reasons = []
    stop = breaker(data, reasons)
    if stop:
        reasons.append("breaker")

    before = observation(data, "before", reasons)
    after = observation(data, "after", reasons)
    previous = before.count if before else None
    latest = after.count if after else None
    # A known zero belongs to the event alone. It cannot fill in a missing total.
    delta = 0 if event in ZERO else None
    if event == "unknown":
        reasons.append("unattributed")
    if after and conflicting_link(data, after):
        latest = None
        reasons.append("relation")
    elif latest is not None and possible_rollback(data, after):
        latest = None
        reasons.append("rollback")
    elif before and latest is not None:
        if (before.key == after.key and before.status not in (None, "dispatched")
                and previous is not None and previous != latest):
            latest = None
            reasons.append("order")
        elif event == "single" and previous is not None:
            next_retry = before.status == "failed" and after.parent == before.key
            if ((before.key == after.key or next_retry) and after.status != "dispatched" and
                    latest - previous in (0, 1)):
                delta = latest - previous
            else:
                reasons.append("gap")
    return dict(schema=1, previous=previous, delta=delta, latest=latest,
                stop=stop, reasons=reasons)


def describe(report):
    lines = []
    for name, label in (("previous", "上次已知累计值"), ("delta", "本次事件增量"),
                        ("latest", "最新确认累计值")):
        value = report[name]
        if value is None:
            value = "不适用" if "no_host" in report["reasons"] else "未知"
        lines.append(f"{label}  {value}")
    lines.extend(MESSAGES[reason] for reason in report["reasons"])
    lines.append("仅核对宿主计数。团队限制、验收结果与恢复权限须另查。")
    return "\n".join(lines)


def main():
    args = sys.argv[1:]
    if args in (["-h"], ["--help"]):
        return 0 if dc.emit(sys.stdout, USAGE) else 2
    if args and args != ["--json"]:
        dc.emit(sys.stderr, USAGE)
        return 2
    try:
        if sys.stdin is None:
            raise ValueError
        report = compare(dc.parse(sys.stdin.buffer.read(dc.MAX_BYTES + 1)))
    except (ValueError, OSError, RecursionError):
        dc.emit(sys.stderr, "输入错误。请核对 4 MiB 上限、UTF-8、事件和目标范围。\n")
        return 2
    text = json.dumps(report) if args else describe(report)
    if not dc.emit(sys.stdout, text + "\n"):
        dc.emit(sys.stderr, "无法写入标准输出。\n")
        return 2
    return int(bool(report["reasons"]) and "no_host" not in report["reasons"])


if __name__ == "__main__":
    sys.exit(main())
