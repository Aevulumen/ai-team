# 多模型资源池、角色解耦与额度调度规范

本规范将团队角色与具体模型选择解耦，在既有订阅额度内充分利用多模型能力，**不新增持久化角色，不引入新模型供应商、付费 API Key、额外付费额度或定时额度轮询服务**。

## 一、可用模型资源池与参数映射

派发 Worker 前，实时可用模型列表以 `orca agent models --agent <agent> --json` 与 `agy models` 输出为准，绝不编造模型 ID。

| 平台 / 额度组 | Orca Agent | Orca `--model` ID | 支持的 `--effort` | 当前能力验证状态 |
| --- | --- | --- | --- | --- |
| **Antigravity · Gemini Models 组** | `antigravity` | `gemini-4-neon` | `low` / `medium` / `high` / `xhigh` | **已实测验证**（Neon 主控 Bot） |
| **Antigravity · Gemini Models 组** | `antigravity` | `gemini-4-hydrogen` | `low` / `medium` / `high` / `xhigh` | **已实测验证**（Hydrogen / Ops） |
| **Antigravity · Claude and GPT 组** | `antigravity` | `claude-sonnet-5-5` | `low` / `medium` / `high` | **Orca 实时发现已核验；Worker 运行态与组别扣减待确认关闭额外付费后实测** |
| **Antigravity · Claude and GPT 组** | `antigravity` | `claude-opus-5-5` | `low` / `medium` / `high` | **Orca 实时发现已核验；Worker 运行态与组别扣减待确认关闭额外付费后实测** |
| **Codex 订阅** | `codex` | `gpt-6.2-sol` | `low` / `medium` / `high` / `xhigh` / `max` / `ultra` | **已实测验证**（Sol 主力开发与审查） |
| **GitHub Codex Code Review** | 外部 PR 服务 | GitHub PR `@codex review` | — | **已实测验证**（独立 PR 审查额度） |

> **关键传参区别**：`agy models` 返回拼接格式（如 `claude-sonnet-5-5-medium`），而 `orca orchestration worker-start --agent antigravity` 必须拆分传入基础模型 ID 与推理强度（如 `--model claude-sonnet-5-5 --effort medium`）。

## 二、角色与模型解耦矩阵

| 角色 / 能力 | 默认首选 | 可选替代模型 | 使用原则 |
| --- | --- | --- | --- |
| **Neon（唯一协调者 / 前端）** | `gemini-4-neon` (`high`) | 保持固定 | 唯一持久化主控 Bot，优先保障其必要协调与收尾能力 |
| **核心代码开发与修复** | `gpt-6.2-sol` (`medium` / `high`) | `claude-sonnet-5-5` (`medium` / `high`)；复杂疑难攻坚可选 `claude-opus-5-5` (`medium` / `high`) | `gpt-6.2-sol` 继续作为主要开发模型；常规开发或 Codex 受限时可由 Sonnet 5.5 承担 |
| **本地技术审查（无 PR 轨）** | `claude-sonnet-5-5` (`medium`) 或本地 `codex review` | 复杂架构/核心接口复核可选 `claude-opus-5-5` (`medium` / `high`) | **坚持异构交叉审查**：开发者与技术审查员使用不同上下文，且优先不同模型家族 |
| **PR 技术审查（PR 轨）** | GitHub Codex Code Review | 遇限流或不可用时可补充本地异构技术审查 | 优先使用独立的 PR 审查用量 |
| **工程合理性审查（Hydrogen）** | `gemini-4-hydrogen` (`medium`) | `claude-sonnet-5-5` (`medium`) | Gemini 组偏紧且 Claude 组充裕时，可由 Sonnet 5.5 承担只读工程审查 |
| **复杂架构 / 重大方案复核** | Neon + 按需 `claude-opus-5-5` (`medium` / `high`) | `gpt-6.2-sol` (`high` / `xhigh`) | 仅高复杂度架构、疑难故障与重大方案复核调用 Opus 5.5 |
| **Ops（CI 与合并门禁）** | `gemini-4-hydrogen` (`medium`) | 暂保持原模型（仅 Gemini 组限流时受控降级至 `claude-sonnet-5-5`） | 确定性检查优先 `gh`/Actions/Orca CLI |

## 三、额度感知与软阈值调度策略

### 1. 按需只读查询（零轮询、不虚构）
- **Antigravity 额度查询**：仅在**新派发 Worker 前**或遭遇限流时，按需执行一次 `agy usage --json`（只读、零 Token 消耗），读取 `Gemini Models`（`gemini-5h` / `gemini-weekly`）与 `Claude and GPT models`（`3p-5h` / `3p-weekly`）的 `remaining_fraction`。
- **禁止后台定时轮询**：不建立定时任务或常驻进程周期刷新额度；若 `agy usage --json` 执行失败、超时或格式变化，保持默认配置并如实记录，**严禁虚构额度数据**。
- **Codex 额度边界**：当前 `codex` CLI 无直接查询额度的子命令，默认保持既有策略，仅在收到真实限流报错时执行受控降级。

### 2. 软阈值分流（非强制停止线）
取目标额度组 `5h` 与 `weekly` 两者中的较低剩余比例作为参考信号（**以下均为软引导阈值，不得作为强制停止线，允许在确有需要时用完已有订阅额度**）：

- **> 25%**：正常按任务适配性调度首选模型。
- **10% – 25%**：新派发常规开发或审查 Worker 时，优先考虑分流至另一余量更充足的模型组（例如 Gemini 组偏低而 Claude 组充裕时，将常规审查或开发分流至 `claude-sonnet-5-5`）。
- **0% – 10%**：减少非必要低优先级任务，**但允许继续执行必要开发、审查及关键任务收尾**；优先保障 Neon 的必要协调与收尾，但不强制冻结固定比例额度。
- **实际额度耗尽或触发真实限流**：受控切换至其他可用模型组继续推进，或保留完整任务现场与状态等待额度窗口刷新后恢复。

### 3. 防抖与零额外付费红线
- **严禁中途折腾在运 Worker**：不得仅为了均衡各组额度而中断、停止或切换正在正常执行的 Worker。
- **严禁触发额外付费**：仅使用现有订阅额度，**严禁开启 Antigravity `Use AI Credits` 额外付费、购买按量额度、配置付费第三方 API Key 或引入新订阅**；无法确认额外付费开关已关闭时，不擅自启用高风险新计费路径并如实告知用户。
