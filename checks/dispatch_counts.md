# 离线核对一次事件的宿主失败计数

审查者正常交回退修意见，只能说明这条意见本身新增 0。若同链上次累计为 2，事后还未重新查证，应报告 **2 / 0 / 未知**。按上次已知累计值、本次事件增量、最新确认累计值的顺序阅读。

在仓库根目录使用 Python 3.9 或以上版本。保留同目录的 [dispatch_check.py](dispatch_check.md)。它可核对整条派发链，本工具只比较一个事件前后的两份观测。两者都不会查询 Orca、写入文件或发起恢复。

## 先试一遍

下面的 PowerShell 示例只有虚构数据。缺事后证据时输出上述三项，退出码为 1。

```powershell
$row = @{runId='R'; taskId='T'; id='B'; retryOfDispatchId='A'; followUpOf=$null; status='failed'; failureCount=2}
$view = @{ok=$true; result=@{dispatch=$row}}
$event = @{
    event='review'
    scope=@{host='local'; run='R'; task='T'; root='A'; dispatch='C'}
    before=@{host='local'; root='A'; worker=$view; latest=$view}
}
$event | ConvertTo-Json -Depth 12 -Compress | python -B -X utf8 checks/dispatch_counts.py
```

## 用真实回执

先用本机 Orca 原生指南确认宿主、Run、Task 和派发前序。先按 Task 查最新派发，再沿 `retryOfDispatchId` 用 Worker 查询逐次回溯同任务失败前序，确认链根。以下函数在内存中采集一次观测。按当前环境替换命令名和示例 ID。两次查询之间若最新派发已改变，保留冲突并先核实目标。不要公开回执、提交原始日志或为测试重启故障任务。

```powershell
function Get-OrcaCountObservation($TaskId, $DispatchId, $RootId) {
    $d = orca orchestration dispatch-show --environment local --task $TaskId --full --json | ConvertFrom-Json
    $w = orca orchestration worker-show --environment local --dispatch $DispatchId --full --json | ConvertFrom-Json
    @{host='local'; root=$RootId; worker=$w; latest=$d}
}

$event = @{
    event='unknown'
    scope=@{host='local'; run='run_demo'; task='task_demo'; root='ctx_first'; dispatch='ctx_first'}
}
$event.before = Get-OrcaCountObservation 'task_demo' 'ctx_first' 'ctx_first'
# 在实际事件发生后再执行下面几行。若已换到新派发，更新 scope.dispatch。
$event.after = Get-OrcaCountObservation 'task_demo' $event.scope.dispatch 'ctx_first'
& {
    $OutputEncoding = [System.Text.UTF8Encoding]::new($false)
    $event | ConvertTo-Json -Depth 50 -Compress | python -B -X utf8 checks/dispatch_counts.py --json
}
```

- `scope` 绑定本次的 `host`、`run`、`task`、`root`（沿重试关系追溯到的首个派发 ID）和 `dispatch`（期望的事后最新派发 ID）。每个标识均须为不含空白的非空字符串。仅无 `after` 时可省略 `dispatch`。同任务人工重开新序列时另建输入，保留旧记录，不带入旧累计值。
- `before`、`after` 可独立缺省。每份填写采集时核实的宿主和根，以及对应 Worker 和 Task 两份查询的原始 JSON 对象。仅用两份 `result.dispatch` 的共同字段确认计数，兼容蛇形和驼峰字段。调用者负责核实采集时点、来源、链根和事件归因。离线比较无法证明回执仍最新或自动发现所有漏项。
- 两个视图须明示 `retryOfDispatchId` 和 `followUpOf`（或 `retry_of_dispatch_id` 和 `follow_up_of_dispatch_id`），无对应关系的值为 `null`，不要给缺字段的旧回执补值。`followUpOf` 仅标明新任务的来源，不能证明会话或缓存复用。以新任务首个派发为根，不传旧任务的基线。新任务自身的重试仍指向本任务失败前序。缺字段、两者同非空、别名冲突或有证据表明前序属于其他任务时，受影响项为未知，暂停自动恢复。明确的熔断信号优先。
- 成功取得该任务的启动证据时可加 `"start":{"circuitBroken":true}` 或对应的布尔假值，也接受 `start.result.circuitBroken`。没有启动证据就省略。显式 `ok=false` 须复核。遇到启动熔断或任一视图的 `dispatch.status` 或 `projection.stage.dispatch` 为 `circuit_broken`，即使计数冲突也停止自动恢复。混入其他链的熔断信号也要停下核对来源，不能据此给目标链增加次数。
- Worker 仍在执行时可采集 `dispatched` 基线。看到 `completed` 说明派发完成，执行会话仍可能存活。核对计数时检查附带的 Worker 与投影标识，另行核实执行者退出和排队状态。
- 若上次两份视图都确认 B 的前序是 A，但对 B 的计数有分歧，仍保留前序证据。此后收到 A 的旧记录，不能把它当成最新值。收到可核实的后继 C 时，可以独立报告 C 的最新值。同一派发的重试前序与续接来源不可变。若事前两视图对 B 的前序各执一词，即使事后都指向 A，也须先核实冲突，B 的最新确认值写未知。
- 两次事前查询若分别查到 B 重试 A、C 重试 B，事前累计无法确认。两条关系仍能排除重放的 A 或 B。先汇集两份视图，沿已知的重试前序回溯。若 D 重试 C、C 重试 B，B 即使属于另一 Run 或 Task 也构成反证。不要跟入续接来源，也不要因无关旧链否定本链。可达前序身份冲突、成环、分叉或同链有效观测高于事后累计时，最新确认值也写未知。单侧观测只用于发现矛盾，不填上次累计，不算增量。缺少历史且没有反证时，仍可单独报告已核实的最新值。

| 已被证据确认的事件 | event | 增量 |
| --- | --- | --- |
| 区间内仅一次尝试 | `single` | 同一派发或失败派发的直接重试，事后已终结，两次观测一致有效且差为 0 或 1 时才取差 |
| 正常交回审查意见，含退修 | `review` | 这条意见自身为 0 |
| Worker 单独自报失败 | `self_report` | 自报本身为 0，另查有无进程退出等事件 |
| 已识别的重放或重复通知 | `duplicate` | 0，旧通知不能填入事后观测 |
| 确认未派发的预检 | `preflight` | 0 |
| 证据不足或有其他尝试 | `unknown` | 未知，即使前后累计相等 |

只有确认没有编排宿主时单独输入 `{"event":"no_host"}`，三项均不适用。宿主暂时不可查时仍使用对应事件和目标范围，缺少哪份观测就省略哪份。

## 输出约定

标准输入为单个 UTF-8 JSON 对象，可带 BOM，上限 4 MiB。输出为中文或 `--json` 的 schema 1 报告。`previous`、`delta`、`latest` 分别为非负整数或 `null`。`reasons` 给出固定原因，`no_host` 表示不适用。可单独确认最新累计时，即使缺中间记录也保留该值。计数回退时保留上次值，最新值待核。`stop` 只表示观察到明确的熔断信号，数值本身不能证明熔断。

退出码 0 表示三项齐备或不适用，1 表示有缺口、冲突或熔断，2 表示输入输出错误。任何返回值都不能代替团队故障限制、存活及队列检查、交付验收或授权。详见[恢复规则第六节](../skills/ai-team/references/recovery.md)。

运行回归测试用 `python -B -X utf8 -m unittest discover -s checks -p test_dispatch_counts.py -v`。
