"""Reconcile one Orca retry chain offline. Never authorize or perform recovery."""

import json
import sys
from typing import NamedTuple, Optional


MAX_BYTES = 4 * 1024 * 1024
USAGE = ("用法  python checks/dispatch_check.py [--json]\n"
         "从标准输入读取一份 UTF-8 JSON，离线核对单条 Orca 派发链。\n"
         "默认显示中文简报，--json 输出机器可读报告。\n")
TITLES = {
    "stop": "宿主熔断信号，停止自动恢复",
    "review": "保留现场，只读复核",
    "complete": "派发已完成，仍须核验交付",
}
REASONS = {
    "start": "启动回执报告熔断",
    "broken": "派发报告熔断",
    "missing": "缺少最新派发或前序记录",
    "conflict": "回执字段冲突",
    "relation": "续接来源或重试前序缺失、无效或冲突",
    "identity": "任务、运行或派发不匹配",
    "cycle": "前序关系成环",
    "extra": "存在链外记录，请按单条重试链核对",
    "count": "原生计数缺失或异常",
    "rollback": "同一重试链出现计数回退",
    "unknown": "关键字段缺失或未知",
    "live": "尚未确认全部执行者退出",
    "pending": "未取得一致的完成回执",
}
NOTE = "只核对宿主快照。团队故障次数、恢复权限、排队状态和验收结论须另查。"


class Dispatch(NamedTuple):
    run: Optional[str]
    task: Optional[str]
    key: Optional[str]
    parent: Optional[str]
    follow: Optional[str]
    status: Optional[str]
    count: Optional[int]


def unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError
    return obj


def invalid_number(_token):
    raise ValueError


def parse(raw):
    if len(raw) > MAX_BYTES:
        raise ValueError
    return json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique,
                      parse_constant=invalid_number)


def obj(value):
    return value if isinstance(value, dict) else {}


def start_signal(start):
    """Separate a positive stop from trust in the optional start envelope."""
    start = obj(start)
    parts = (start, obj(start.get("result")))
    flags = [part["circuitBroken"] for part in parts if "circuitBroken" in part]
    valid = (all(part.get("ok", True) is True for part in parts)
             and bool(flags) and all(type(flag) is bool for flag in flags)
             and flags[0] is flags[-1])
    return any(flag is True for flag in flags), valid


def broken_dispatch(view):
    stage = obj(obj(view.get("projection")).get("stage"))
    return (obj(view.get("dispatch")).get("status") == "circuit_broken" or
            stage.get("dispatch") == "circuit_broken")


def matching_stage(view, status):
    projection = obj(view.get("projection"))
    return ("stage" not in projection or
            obj(projection["stage"]).get("dispatch") == status)


def link_evidence(row):
    """Keep only explicit claims. An absent link is not an explicit null."""
    claims = {}
    for key, name, alias in (("parent", "retryOfDispatchId", "retry_of_dispatch_id"),
                             ("follow", "followUpOf", "follow_up_of_dispatch_id")):
        for field in (name, alias):
            if field not in row:
                continue
            value = row[field]
            if value is not None and (not isinstance(value, str) or not value or
                                      any(c.isspace() for c in value)):
                raise ValueError
            if claims.setdefault(key, value) != value:
                raise ValueError
    return claims


def dispatch_links(row):
    """Only a retry links attempts in this Task."""
    claims = link_evidence(row)
    if len(claims) != 2:
        raise ValueError
    parent, follow = claims["parent"], claims["follow"]
    if follow is not None and (parent is not None or follow == row.get("id")):
        raise ValueError
    return parent, follow


def extract(receipt, reasons):
    """Only compare fields shared by worker-show and dispatch-show."""
    envelope = obj(receipt)
    view = obj(envelope.get("result"))
    row = obj(view.get("dispatch"))
    if envelope.get("ok") is not True or not row:
        reasons.add("unknown")

    def field(name, alias=None):
        keys = [k for k in (name, alias) if k in row]
        if not keys:
            reasons.add("unknown")
            return None
        val = row[keys[0]]
        if len(keys) == 2 and (type(val) is not type(row[alias]) or val != row[alias]):
            reasons.add("conflict")
            return None
        return val

    def identifier(value):
        if not isinstance(value, str) or not value or any(c.isspace() for c in value):
            reasons.add("identity")
            return None
        return value

    count = field("failureCount", "failure_count")
    if type(count) is not int or not 0 <= count <= 2**31 - 1:
        reasons.add("count")
        count = None
    status = field("status")
    if broken_dispatch(view):
        reasons.add("broken")
    if not matching_stage(view, status):
        reasons.add("conflict")
    if status not in ("failed", "completed", "circuit_broken"):
        reasons.add("unknown")
        status = None
    try:
        parent, follow = dispatch_links(row)
    except ValueError:
        parent = follow = None
        reasons.add("relation")
    result = Dispatch(identifier(field("runId", "run_id")),
                      identifier(field("taskId", "task_id")), identifier(field("id")),
                      parent, follow, status, count)
    if not matching_identity(view, result.key, result.run, result.task):
        reasons.add("identity")
    return result


def matching_identity(view, key, run, task):
    """Honor every supplied identity, including alternative spellings."""
    worker = obj(view.get("worker"))
    projection = obj(view.get("projection"))
    for name, expected in (("dispatchId", key), ("dispatch_id", key),
                           ("taskId", task), ("task_id", task),
                           ("runId", run), ("run_id", run)):
        if worker.get(name, expected) != expected or projection.get(name, expected) != expected:
            return False
    return projection.get("id", key) == key


def check_worker(view, row, reasons):
    worker = obj(view.get("worker"))
    projection = obj(view.get("projection"))
    if "dispatchId" not in worker and "dispatch_id" not in worker:
        reasons.add("identity")
    if obj(projection.get("liveness")).get("verdict") != "exited":
        reasons.add("live")
    stage = obj(projection.get("stage"))
    state = worker.get("state")
    if "stage" in projection and stage.get("worker") != state:
        reasons.add("conflict")
    if projection.get("outcome", state) != state:
        reasons.add("conflict")
    if row.status == "completed":
        if state != "succeeded":
            reasons.add("conflict")
    elif state not in ("failed", "stopped"):
        reasons.add("unknown")
    return state if state in ("succeeded", "failed", "stopped") else None


def reconcile(data):
    if not isinstance(data, dict) or not isinstance(data.get("workers"), list) or "latest" not in data:
        raise ValueError
    reasons = set()
    if "start" in data:
        # Optional minimal projection of the start receipt, never a counter.
        stop, valid = start_signal(data["start"])
        if stop:
            reasons.add("start")
        if not valid:
            reasons.add("unknown")

    latest = extract(data["latest"], reasons)
    paired = False
    by_id = {}
    for pos, item in enumerate(data["workers"], 1):
        row = extract(item, reasons)
        view = obj(obj(item).get("result"))
        state = check_worker(view, row, reasons)
        if (row.run, row.task) != (latest.run, latest.task):
            reasons.add("identity")
        if row == latest and obj(item).get("ok") is True:
            paired = True
        if row.key == latest.key and (row.parent, row.follow) != (latest.parent, latest.follow):
            reasons.add("relation")
        if row.key in by_id:
            previous, prev_state, _ = by_id[row.key]
            if (previous.parent, previous.follow) != (row.parent, row.follow):
                reasons.add("relation")
            if (previous, prev_state) != (row, state):
                reasons.add("conflict")
        elif row.key:
            by_id[row.key] = (row, state, pos)

    # Follow retryOf from the task's latest dispatch. Input order and wall
    # clocks cannot tell which attempt supersedes which.
    seen = set()
    path = []
    current = latest.key
    newer_count = None
    while current:
        if current in seen:
            reasons.add("cycle")
            break
        if current not in by_id:
            reasons.add("missing")
            break
        row, state, pos = by_id[current]
        if row.follow in by_id:
            # A follow-up source cannot be a member of the new chain.
            reasons.add("relation")
        if not path and row != latest:
            reasons.add("conflict")
        if path and row.status != "failed":
            reasons.add("conflict")
        if row.count is not None:
            if newer_count is not None and row.count > newer_count:
                reasons.add("rollback")
            newer_count = row.count
            if row.count >= 3 and row.status != "circuit_broken":
                reasons.add("count")
        path.append({"input": pos, "status": row.status, "worker": state, "failure_count": row.count})
        seen.add(current)
        current = row.parent

    if len(seen) != len(by_id):
        reasons.add("extra")
    if latest.status not in ("completed", "circuit_broken"):
        reasons.add("pending")
    status = "complete"
    if reasons:
        status = "stop" if reasons & {"start", "broken"} else "review"
    # A gap further back is distinct from a missing latest Worker view.
    disputed = {"relation", "identity", "cycle", "conflict", "rollback", "extra"}
    paired = paired and obj(data["latest"]).get("ok") is True and latest.status is not None
    confirmed = latest.count if paired and not disputed & reasons else None
    return {"schema": 1, "verdict": status,
            "latest": {"status": latest.status, "failure_count": confirmed,
                       "observed_failure_count": latest.count},
            "attempts": path[::-1],
            "reasons": sorted(reasons), "note": NOTE}


def describe(report):
    latest = report["latest"]
    total = latest["failure_count"]
    lines = [TITLES[report["verdict"]],
             f"最新派发记录  {latest['status'] or '未知'}  宿主累计 {total if total is not None else '未知'}"]
    if total is None and latest.get("observed_failure_count") is not None:
        lines.append(f"Task 单侧观测 {latest['observed_failure_count']}，尚未确认")
    lines.append(f"已串联 {len(report['attempts'])} 次派发，按前序排列")
    for row in report["attempts"]:
        state = row["status"] or "未知"
        count = row["failure_count"]
        lines.append(f"输入 #{row['input']}  {state}/{row['worker'] or '未知'}  "
                     f"Worker 观测 {count if count is not None else '未知'}")
    if report["reasons"]:
        lines.append("，".join(REASONS[key] for key in report["reasons"]))
    return "\n".join(lines + [NOTE])


def emit(stream, text):
    """An error message may share the same broken pipe as the report."""
    if stream is None:
        return False
    raw = text.encode("utf-8")
    try:
        written = stream.buffer.write(raw)
        stream.buffer.flush()
        return written == len(raw)
    except (OSError, ValueError):
        # A second flush at interpreter shutdown would change the exit code to 120.
        try:
            stream.close()
        except (OSError, ValueError):
            pass
        return False


def main():
    args = sys.argv[1:]
    if "-h" in args or "--help" in args:
        return 0 if emit(sys.stdout, USAGE) else 2
    if args and args != ["--json"]:
        emit(sys.stderr, USAGE)
        return 2
    try:
        if sys.stdin is None:
            raise ValueError
        report = reconcile(parse(sys.stdin.buffer.read(MAX_BYTES + 1)))
        text = json.dumps(report, ensure_ascii=True) if "--json" in args else describe(report)
    except (ValueError, OSError, RecursionError):
        emit(sys.stderr, "输入错误。请核对 UTF-8、4 MiB 上限及 latest、workers 格式。\n")
        return 2
    if not emit(sys.stdout, text + "\n"):
        emit(sys.stderr, "无法写入标准输出。\n")
        return 2
    return int(report["verdict"] != "complete")


if __name__ == "__main__":
    sys.exit(main())
