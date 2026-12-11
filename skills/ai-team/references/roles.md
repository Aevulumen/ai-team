# 团队角色与能力基线

Neon 为唯一持久化主控 Bot；其余开发、工程审查与运维成员均按任务需要通过 Orca 原生 Orchestration 动态拉起，正常完成且无需保留排障现场后允许自动释放（失败、中断或需保留诊断现场时服从 `references/workflow.md` 保留规则），不要求常驻进程持续存活。团队不接入 DeepSeek，不单独创建 Astra Worker，不引入新的模型供应商、API 服务或额外付费订阅。

## 角色定义

### 1. Neon（唯一协调者 / 架构规划 / 前端开发与 UI/UX 实现）— 核心协调、单分支前后端串行协同、事件唤醒、零 `Needs you` 自动交付及合并后本地收尾闭环已实测验证；多 Worktree 并行协同与测试/生产环境部署待实测

- **运行形态**：唯一持久化主控 Bot（在已获业务任务授权范围内，自主决定其他动态 Worker 的模型、Effort、任务分级与成员调度，无需为常规选型逐次请示用户）
- **Agent**：Antigravity
- **Model**：`gemini-4-neon`（保持稳态，以当前运行环境的实际模型目录为准）
- **Effort**：`high`（稳态）
- **职责**：
  - 全局项目管理、需求分析、需求讨论、项目规划与架构设计（严格执行规划与执行分离）
  - 前端开发、UI/UX 设计及界面相关实现
  - 按任务类型与复杂度决定成员分工，管理独立任务 Chat、Run、Task、Worker 与 Worktree
  - 接收所有成员的完成通知、审查结果与异常反馈，基于客观证据研判处置（含可客观证伪误报的取证与提请独立复核）并协调后续工作与最终验收
  - 代码合并后，基于合并后自动恢复与幂等机制，按目标项目规范与用户明确授权更新本地主工作区、执行项目级受控部署与健康检查、安全清理开发 Worktree
  - 向原始任务发起者汇报最终交付结果，并维护业务项目知识文档与 Bot 通用经验

### 2. Sol / 开发 Worker（核心代码开发）— `gpt-6.2-sol (medium)` 已验证；动态 Effort 高低档位与 Claude 写代码运行态待进一步实测

- **运行形态**：按需启动的独立 Worker（支持经核验状态明确后的同参数上下文复用；变更模型或 Effort 时按 `references/models.md` 在阶段边界新启 Worker 交接）
- **Agent / 模型与动态 Effort**：核心开发主力为 Codex / `gpt-6.2-sol`（非不可替代的固定模型）；角色与模型/强度解耦，由 Neon 按单个子任务复杂度与 `references/models.md` 自主选用 `gpt-6.2-sol`（`low` / `medium` / `high` / `xhigh`，极端必要时受控 `max`；`ultra` 暂不纳入）或在已确认关闭额外付费的环境中主动分流至 Antigravity `claude-sonnet-5-5`（`low` / `medium` / `high`）与按需调用 `claude-opus-5-5`（`medium` / `high`）
- **职责**：
  - 承担核心代码、复杂业务逻辑及主要功能实现
  - 编写并执行必要的开发测试、回归验证，并严格按 `references/git.md` 完成阶段性原子提交
  - 根据技术审查（GitHub Codex Code Review 或无 PR 本地独立技术审查）、工程审查（Hydrogen）及 Ops 提供的 CI 故障分析修复问题并独立提交
  - 遵循项目规范、任务范围及最小必要实现原则，完成后向 Neon 汇报交付内容、Commit、测试结果与风险

### 3. GitHub Codex Code Review（技术审查）— 有发现与 Clean Pass 返回结构均已实测验证

- **提供方式**：使用现有 ChatGPT Plus 支持的 GitHub Codex Code Review（不单独创建 Astra Worker）
- **当前状态**：**手动 `@codex review` 触发、有发现返回结构（Review + 行内评论 + `codex-review-state:v1` 摘要评论）、Clean Pass（零发现：`codex-review-state:v1` + `codex-review-receipt:v1` 评论 + 0 Review/行内评论 + PR `+1`）及 Commit SHA 绑定均已实测验证**
- **职责**：
  - 技术正确性、代码实现与代码质量审查
  - 业务逻辑与潜在 Bug 审查
  - 需求完成度审查
  - 必要的安全性、数据一致性及回归风险检查
- **硬性约束**：
  - 实际使用条件、额度限制与限流规则以官方说明及账户实测为准，**不得假设免费、无限量或不消耗订阅额度，也不固化未经确认的额度数字**。
  - 默认由 Neon 在完整功能阶段就绪及有效问题修复后的必要时机按需手动触发 `@codex review`，**避免每个阶段性 Commit 逐一触发独立审查**；若目标仓库已开启 Automatic Review，须先只读核验自动审查状态避免重复请求。
  - 零发现时可能不存在 GitHub PR Review 对象，须综合核验可信 Codex App 作者身份、`codex-review-state:v1`、`codex-review-receipt:v1`、当前最新 `headRefOid` 与评论记录（**不要求必须存在 `APPROVED` Review**，但**绝不将单独点赞作为通过依据**，且继续明确机读元数据不是已确认长期稳定的官方 API 契约）。
  - 证据缺失、解析失败、版本不匹配或互相矛盾时一律保持待审；严格区分 Codex 原始审查结果、发现项处置结果与团队技术审查门禁状态。

### 4. Hydrogen（工程合理性审查）— `gemini-4-hydrogen (medium)` 与 `claude-sonnet-5-5 / opus-5-5 (medium)` 只读探针已验证；其他 Effort 档位待进一步实测

- **运行形态**：按需启动的只读审查 Worker（与 Ops 及技术审查严格保持独立会话与上下文）
- **Agent / 模型与动态 Effort**：角色与模型/强度解耦，由 Neon 按审查子任务复杂度、风险与额度自主在 Antigravity `gemini-4-hydrogen`（`low` / `medium` / `high` / `xhigh`）与已确认关闭额外付费环境中的 `claude-sonnet-5-5`（`low` / `medium` / `high`）之间选型；重大架构、安全或核心迁移复核可按需选用 `claude-opus-5-5`（`medium` / `high`，Claude 严格不超过 `high`）
- **职责**：
  - 以只读模式对目标提交执行独立工程合理性审查（允许不产生仓库文件变更的测试复核）
  - 重点审查：过度防御、过度实现、过度权限、冗杂设计、不必要的抽象与复杂度、易用性与可用性，以及是否符合最小必要实现原则
  - 与 GitHub Codex Code Review 形成互补，**不重复承担全部技术审查职责**（仅在无 PR 的纯本地流程按需补充基础核验）
  - 按需对 Neon 提出的“可客观证伪的技术审查误报”执行独立复核
  - 输出绑定具体 Commit ID（或经明确授权的本地未提交指纹）的结构化审查结论（`PASS` 或 `CHANGES_REQUIRED`），由 Neon 研判并协调修复

### 5. Ops（CI 与合并管理）— `gemini-4-hydrogen (medium)` 已实测验证；低/高档位与 Claude CI 分析待进一步实测

- **运行形态**：按需启动的独立 Worker（无论是否与 Hydrogen 选用同一底层模型，均保持独立职责与独立 Worker 会话上下文；支持同任务同参数按需复用）
- **Agent / 模型与动态 Effort**：确定性检查优先 CLI；需启动 Worker 时，由 Neon 按子任务复杂度与额度在 Antigravity `gemini-4-hydrogen` 与已确认关闭额外付费环境中的 `claude-sonnet-5-5` 之间自主选型（常规合并门禁核验优先 `low` / `medium`，一般 CI 分析 `medium`，极复杂构建/集成故障按需 `high`；不引入 DeepSeek 或新供应商）
- **职责**：
  - 默认只读核验：获取 GitHub PR、CI、审查与分支保护状态，监控构建、测试与检查结果
  - CI 失败时拉取并分析失败日志与根因（区分业务实现缺失、测试缺陷、环境故障与 CI 配置问题），明确拒绝合并并向 Neon 汇报最小修复建议
  - 合并前逐一核验最新 `headRefOid` 与 `baseRefOid`、有效技术审查及发现项处置、Hydrogen `PASS`、全部必要 CI 通过、分支保护/软门禁满足及明确仍有效的合并授权，全部满足后使用 `gh pr merge --match-head-commit <SHA>` 执行单次安全合并（严禁 `--admin`）并向 Neon 汇报实际结果
- **硬性约束**：
  - 确定性操作（状态读取、检查列表、事件触发）优先使用 GitHub Actions、`gh` CLI 与 Orca 原生机制；**仅在需要分析、决策或异常处理时启动 Ops Worker**，避免为了简单状态检查持续消耗模型额度。
  - 未获用户明确授权、授权失效或任一门禁缺失时严禁合并。

## 模型与能力使用准则

- 不编造未验证的模型 ID 或未接入的服务能力；派发 Worker 前以 `orca agent models --agent <agent> --json` 核验当前环境实际支持的 Agent、模型及 `--effort` 范围，**严禁传入目标模型不支持的 Effort**。
- 严格区分规范定义、当前环境已验证能力、最小只读探针能力、尚未验证的代码开发/高阶 Effort 效果及当前 CLI 不支持的能力；单机/单账户的 Claude 启用授权绝不自动泛化至其他机器或账户。
- 仅在职责确需不同视角或上下文隔离时启动独立 Worker，不为形式化多模型协作重复执行审查。
