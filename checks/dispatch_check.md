# 离线核对 Orca 派发回执

遇到“刚才还显示 ready，现在能否继续”时，先核对一条任务重试链。工具沿最新派发的前序还原每次尝试，分列派发状态、Worker 状态和宿主原生累计数。它不访问 Orca，不保存输入，不发送消息，也不授予恢复权限。

## 在本机使用

使用 Python 3.9 或更高版本和标准库。以下 PowerShell 示例在仓库根目录执行。先确认宿主、Run 和 Task。用 `dispatch-show --task` 定位最新派发，逐个用 `worker-show --dispatch` 沿 `retryOfDispatchId` 回溯同任务的失败前序，直到该字段为 `null`。用得到的整条链填写 `$ids`，采集时再次核对最新派发。将示例代号换成实值。命令只读取本机宿主，回执在内存中传递，不要公开原始回执。旧版 PowerShell 管道可能将非 ASCII 字符替换成问号，示例在子作用域内为输入设置 UTF-8。

```powershell
$task = 'task_example'
$ids = @('ctx_first', 'ctx_latest')
$latest = orca orchestration dispatch-show --environment local --task $task --full --json | ConvertFrom-Json
$workers = @(foreach ($id in $ids) {
    orca orchestration worker-show --environment local --dispatch $id --full --json | ConvertFrom-Json
})
$snapshot = @{ latest = $latest; workers = $workers }
& {
    $OutputEncoding = [System.Text.UTF8Encoding]::new($false)
    $snapshot | ConvertTo-Json -Depth 40 -Compress | python -B -X utf8 checks/dispatch_check.py
}
```

若有启动回执，可在构建 `$snapshot` 后加入 `$snapshot.start = @{ circuitBroken = $true }` 或对应的 `$false`，仅在启动查询成功时提取该任务的真实布尔值。也可原样传入启动回执，保留 `ok` 和 `result.circuitBroken`。显式失败须复核，任何明确的熔断真值仍优先停下。未取得此字段时省略整个 `start`。使用绑定了其他名称的 Orca CLI 时，按本机指南替换示例中的 `orca`。

标准输入为单个 UTF-8 JSON 对象，可含 BOM，上限 4 MiB。默认输出中文，添加 `--json` 得到 schema 1 的 JSON。输入中的第一个 Worker 编号为 1。报告只显示编号、状态、计数和固定说明。核对完成后仍须回到原任务核查实时状态。

## 如何读结果

| 退出码 | 结论 | 含义 |
| --- | --- | --- |
| 1 | `stop` | 发现宿主熔断信号。停止自动恢复，核对原链。不能通过换人、补位或新建任务绕开 |
| 1 | `review` | 存在失败、缺证、矛盾、未确认退出等情况。只读取证，不推定已熔断或已获准重试 |
| 0 | `complete` | 所给单链中最新派发已完成、Worker 自报成功、全部执行者已退出。仍需核对工作产物、审查意见和团队限制 |
| 2 | 输入输出错误 | 检查大小、编码、JSON 重复键、外层结构和输出通道。无有效裁决 |

本工具从 `latest` 向前回溯。`latest.observed_failure_count` 是 Task 侧观测，`attempts` 按前序排列 Worker 的观测，同一派发只计一次。`latest.failure_count` 是确认值，最新 Task 和对应 Worker 查询都成功且一致时才填写。缺最新 Worker、两侧身份或阶段冲突时写 `null`。仅缺更早前序时可以保留已确认的最新累计，整链仍需复核。不同任务或人工重开的序列分别核对。任一视图的 `dispatch.status` 或 `projection.stage.dispatch` 出现 `circuit_broken` 都先停下核实。

两份视图都须显式给出 `retryOfDispatchId` 和 `followUpOf`，也接受 `retry_of_dispatch_id` 和 `follow_up_of_dispatch_id`。无对应关系用 `null`，不要给不完整的旧回执补值。`followUpOf` 只说明新任务链首的外部来源，不能证明原会话或缓存仍在。此链可以继续有自己的重试。只传本链的派发，不把外部来源加入 `workers`。缺字段、别名冲突、两者同非空、重试跨任务或同链计数回退等情况应复核，不把存疑的链上记录当作已确认的最新计数。

一次 Worker 自报失败，宿主累计数可以仍为 0。一次审查自报成功，审查意见仍可能要求修改。本工具不会从原生累计数推算团队故障次数，也不检查任务外的资源锁、排队恢复或权限。按 AI Team 的 `skills/ai-team/references/recovery.md` 第六节同时核对这些条件。

## 不连接 Orca 的示例

下面构造一条虚构的单次派发。派发已完成，存活证据仍缺失，因此得到 `review`。将 `unverifiable` 改成 `exited` 可观察 `complete`，在输入中附上明确的启动熔断信号则得到 `stop`。

```powershell
$row = @{ id='C'; runId='R'; taskId='T'; status='completed'; failureCount=0; retryOfDispatchId=$null; followUpOf=$null }
$view = @{
    dispatch = $row
    worker = @{ dispatchId='C'; state='succeeded' }
    projection = @{ liveness=@{ verdict='unverifiable' } }
}
$demo = @{ latest=@{ ok=$true; result=@{ dispatch=$row } }; workers=@(@{ ok=$true; result=$view }) }
$demo | ConvertTo-Json -Depth 10 | python -B -X utf8 checks/dispatch_check.py --json
```

运行离线回归测试用 `python -B -X utf8 -m unittest discover -s checks -p test_dispatch_check.py -v`。所有测试仅使用虚构样本。
