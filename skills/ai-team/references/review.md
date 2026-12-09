# 代码审查机制、门禁核验与决策规范

代码审查的目标是发现真实技术缺陷、工程风险与设计失衡，而非制造形式化返工。团队采用**技术审查（GitHub Codex Code Review）**与**工程合理性审查（Hydrogen）**互补的双视角机制，并由 **Ops** 在合并前执行全门禁核验。

## 一、核心约束

1. **严格绑定当前有效交付版本**
   - **已提交 / PR 交付场景**：每一份审查报告与 CI 结果必须明确绑定实际核验的完整 Git Commit ID（PR 场景为最新 `headRefOid`）及对应分支名，并确认审查前后工作区洁净；核验 CI 时须同时确认 PR 关联并区分 PR Head 与 GitHub Actions 生成的合成测试合并提交（`refs/remotes/pull/<n>/merge`）。
   - **明确限定的本地未提交变更审查场景**（如用户/项目规范禁止自动提交，或明确要求“先审后提交”）：审查报告必须绑定**基线 `HEAD` Commit ID + 受审文件清单及其内容/补丁 SHA-256 指纹**，并比对审查前后工作区状态与指纹一致（零新增改动）；同时明确该结论**仅对应此精确字节快照**，不得直接充当后续新修改、任意后续提交或 PR Head SHA 的通过凭证（若后续原样提交，须核验提交树与受审内容一致；PR 合并门禁仍只采信针对最新 `headRefOid` 的已提交版本结论）。
   - 只要代码发生新提交或任何字节改动，旧版本对应的审查 `PASS` 与 CI 通过结论立即失效，**严禁**沿用旧结果作为新交付版本的通过依据；修复产生新提交后必须重新核验所有受影响的审查与 CI 结果。

2. **反推定通过铁律**
   - Orca 调度层面的 `Task succeeded` 仅表示 Worker 完成了流程并回传报告，**不等于审查 `PASS`**。
   - **单独 Reaction（如仅点 `:thumbsup:`）、缺少错误评论、CI 成功、仅解决（Resolve）评论线程、元数据缺失/解析失败、或缺少有效审查记录，均不能被推定为技术审查或工程审查通过**。
   - 有效审查报告或外部审查结果必须有明确、可核验的结论与对应 Commit 依据；无有效结论一律视为未通过（阻塞/待审）。

3. **Neon 负责有效性研判**
   - 审查结果回传后，由 Neon 结合需求范围、项目规范与客观事实证据逐项判断所提问题是否成立。
   - 仅当问题具备客观代码依据与实质影响时，才将其转化为修复任务派发给对应开发成员。

4. **禁止制造伪缺陷**
   - 不得强制审查员“必须找出问题”；若代码确实满足规范与需求，应直接给出 `PASS`。
   - 不得将个人编码风格偏好、假设性未来需求或超出当前范围的理想化重构直接认定为缺陷。

## 二、审查职责分工（互补不重复）

### 1. GitHub Codex Code Review（技术审查 — 有发现与 Clean Pass 结构均已实测）

依托现有 ChatGPT Plus 支持的 GitHub Codex Code Review（不单独创建 Astra Worker），负责 PR 维度的技术审查：

- 技术正确性审查
- 代码实现与代码质量审查
- 业务逻辑与潜在 Bug 审查
- 需求完成度审查
- 必要的安全性、数据一致性及回归风险检查

**触发与结果解析规范**：

- 实际额度与速率限制以官方说明及账户实测为准，不固化未经确认的额度结论，也不假设免费或无限量；默认由 Neon 在完整功能阶段就绪及有效问题修复后的必要时机按需触发 `@codex review`，**避免每个阶段性 Commit 逐一触发独立审查**；若目标仓库已开启 Automatic Review，须先只读核验自动审查状态避免重复请求。
- **交叉核验口径（涵盖有发现与 Clean Pass 两种已实测形态）**：
  - 先核验可信 Codex App 作者身份（如 `chatgpt-codex-connector[bot]`），并解析已实测发现的摘要评论机读元数据 `codex-review-state:v1` 中的 `status`、`commit_sha`、`has_any_findings`、`has_unresolved_findings` 字段；
  - **在技术审查门禁放行前，必须将其与可信 Codex App 在当前最新 `headRefOid` 下的 PR Review（`pulls/<n>/reviews`）、行内 Diff 评论（`pulls/<n>/comments`）及普通 Issue 评论（含 `codex-review-receipt:v1` 回执评论）交叉核验**，不得仅凭单一摘要评论判定放行；
  - **Clean Pass（零发现）实测规则**：已实测确认 Codex 零发现时可能**不存在 GitHub PR Review 对象**（`pulls/<n>/reviews` 与 `pulls/<n>/comments` 均为空），同时产出 `codex-review-state:v1`（`status="completed"`、`has_any_findings=false`、`has_unresolved_findings=false`、`commit_sha == headRefOid`）、`codex-review-receipt:v1` 普通回执评论（标明对应 Commit）及 PR `+1` Reaction。核验时**不要求必须存在 GitHub 原生 `APPROVED` Review**，但**严禁将单独点赞或无错误评论作为充分通过依据**，必须满足上述完整可信结构交叉一致。
- **契约稳定性边界与矛盾处置**：`codex-review-state:v1` 与 `codex-review-receipt:v1` 仅为**已实测发现的返回结构**，不得假定其属于长期稳定的官方 API 契约。一旦出现元数据缺失、格式变更、解析失败、限流报错、`commit_sha` 与当前最新 `headRefOid` 不匹配，或**摘要元数据与当前 Head 的实际 Review / 评论证据相互矛盾**，一律保持待审/阻塞，严禁推定通过。

### 1B. 无 PR 场景本地独立技术审查（适用于纯本地交付与非 PR 受控交付）

在不采用 GitHub PR 流程的仓库中，不得强迫其他开发者改用 PR，亦不得因此放弃技术审查：

- **审查提供方式（优先异构模型交叉审查，严禁开发者自审）**：
  - **独立只读审查 Worker**：按 `references/models.md` 派发与开发者不同会话上下文（且优先异构模型家族，如 Sol 编码则由 Antigravity `claude-sonnet-5-5` / 复杂任务 `claude-opus-5-5` 审，Claude 编码则由 `gpt-6.2-sol` 审）的严格只读 Worker；
  - **Codex 原生本地审查**：按需在只读边界内运行 `codex review`（支持 `--base <BRANCH>`、`--commit <SHA>`、`--uncommitted` 与自定义指令）辅助技术检视。
- **版本绑定与证据要求**：与 PR 轨保持同等严格标准——输出必须绑定完整交付 Commit SHA（或经授权本地未提交字节快照 SHA-256），确认审查前后工作区零改动，不得以无报错退出码推定 `PASS`。

### 2. Hydrogen（工程合理性审查 — 已验证）

以**只读模式**在目标提交上运行（允许执行不产生仓库文件变更的测试复核），与 GitHub Codex Code Review 形成互补，**不重复承担全部技术审查职责**，重点评估：

- 过度防御与过度实现
- 过度权限
- 冗杂设计与不必要的抽象及复杂度
- 易用性与可用性
- 是否符合最小必要实现原则

> 注：在无 PR 的纯本地开发轨（未触发外部技术审查）中，Neon 可在自包含 Spec 中按需请 Hydrogen 附带核对核心改动与需求的明显偏差，但不替代外部技术审查在完整 PR 轨中的职责。

## 三、技术审查发现项分类与处置规范

团队必须严格区分以下**三层状态**，不得混为一谈：

1. **Codex 原始审查结果**：外部返回的原始状态（如 Clean Pass 原始记录，或 `COMMENTED`、`status: completed`、`has_any_findings`、`has_unresolved_findings` 及具体评论内容）。
2. **发现项处置结果**：每条发现项经核验后的客观处置结论（零发现 / 已修复并重验 / 经独立复核确认的误报并已记录处置 / 待人工决策）。
3. **团队技术审查门禁状态**：综合原始结果与全部发现项处置结果后，当前最新 `headRefOid` 是否满足放行条件。

对所有审查反馈按以下四类精确处置：

| 发现项类别 | 处置流程与约束 |
| --- | --- |
| **1. 有效问题** | 由 Neon 调度对应开发成员修复、提交新版本，并重新核验受影响的审查与 CI 结果。 |
| **2. 可客观证伪的误报** | 由 Neon 整理客观事实证据（如仓库分支、测试/命令输出、规范原文），并由**独立审查成员（如 Hydrogen）复核**；复核确认属实后记录处置理由，再按授权在 PR 评论区回复说明并解决（Resolve）对应审查线程。 |
| **3. 存在争议的问题** | 涉及重大风险、架构分歧或无法靠客观事实裁决的问题，停止自动放行并提交用户决策（`Needs you`）。 |
| **4. 缺失或无效的审查结果** | 元数据缺失/解析失败、限流报错、版本不匹配或无有效记录时，视为技术审查门禁未通过（阻塞/待审），严禁推定通过。 |

- **硬性禁令**：不得静默忽略任何审查意见；不得伪造 Codex `PASS`；不得仅因手动解决（Resolve）评论线程就认定技术审查通过。

## 四、审查报告最低要求（Hydrogen）

一份可采信的工程审查报告应至少包含：

- 明确结论（`PASS` / `CHANGES_REQUIRED`）
- 绑定的交付版本标识：已提交场景为完整 Commit ID 与分支名；本地未提交变更审查场景为基线 `HEAD` Commit ID、分支名及受审文件/补丁 SHA-256 指纹
- 问题清单（无问题则明确写“无”）；每条问题须标明严重程度、文件与位置、客观依据及最小修改建议
- 只读核验与单元测试执行证据（命令、通过数、退出码，以及已提交场景的工作区洁净确认或未提交场景的审查前后状态与内容指纹一致确认）

## 五、合并前全门禁核验（Ops — 已实测验证）

Ops 默认只读核验。在完整 GitHub PR 交付轨中，执行合并前必须同时满足以下 6 项条件，且全部指向同一最新 PR `headRefOid` 与核验后的 `baseRefOid`：

1. 当前 PR 状态（`OPEN`、`MERGEABLE`）、目标分支及最新 `headRefOid` / `baseRefOid` 已实时核验确认；
2. 技术审查（GitHub Codex Code Review）结果有效，且全部发现项已按第三节规范处置完毕（三层状态清晰可核验）；
3. 工程合理性审查（Hydrogen）针对当前最新 `headRefOid` 结论为 `PASS`；
4. 当前版本全部必要 GitHub Actions / CI 检查全部通过；
5. GitHub 分支保护、Rulesets 及其他必要门禁满足（若目标仓库因套餐限制不支持服务端强制保护，则按 Ops 软门禁执行全部核验并在报告中如实标明“软门禁，非服务端强制保护”）；
6. 存在明确且仍有效的合并授权（若用户在任务开始时已明确授权指定 PR 在全部门禁通过后自动合并且授权未失效，不再重复要求用户确认；若缺少授权或超出授权范围，必须立即停止并请求用户决策）。

- **安全合并与多策略红线**：按项目约定与目标仓库实际允许的合并方式（实时核验 `gh repo view --json mergeCommitAllowed,rebaseMergeAllowed,squashMergeAllowed,deleteBranchOnMerge` 或 GitHub REST `allow_merge_commit` / `allow_rebase_merge` / `allow_squash_merge` / `delete_branch_on_merge`，不擅自修改仓库合并设置），使用 `gh pr merge --match-head-commit <SHA> <--merge|--rebase|--squash>` 执行单次安全合并；若目标仓库已开启 `deleteBranchOnMerge`（合并后 GitHub 自动删除同仓库源分支，该路径不经客户端 `--force-with-lease`），**仅当项目/用户明确选择并授权接受 GitHub 服务端自动删分支路径（与“仅限客户端 lease 删除”区分），且合并前已核验该源分支无其他开放 PR/任务依赖（合并 Head 由 `--match-head-commit` 校验）时方可继续合并**，否则必须立即停止合并并向用户汇报，不擅自修改仓库设置；**禁止使用 `--admin` 绕过保护规则**；严禁 CI 成功后绕过其他必要审查或门禁直接合并。
- **`--match-head-commit` 的边界**：`gh pr merge --match-head-commit <SHA>` **仅原子校验合并瞬间的 Head SHA 防止竞态提交，不锁定 `baseRefOid` 或其他门禁，绝不能替代上述任何门禁**；因此合并命令执行前必须立即再次核验全部必要条件。
- **变更即重验**：只要 `headRefOid`、`baseRefOid` 或任一必要门禁状态发生变化，必须重新核验全部受影响门禁。

## 六、修复与复审轮次上限

- 针对同一批有效审查意见或 CI 失败，自动“开发修复 → 重新提交 → 重新核验受影响审查与 CI”闭环默认**最多执行 2 轮**。
- 若第 2 轮复审后仍为 `CHANGES_REQUIRED`、CI 仍失败或出现观点分歧，立即停止自动循环，由 Neon 整理完整提交、测试/CI 证据与分歧点，升级交由用户进行人工决策。
