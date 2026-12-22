---
name: ai-team
description: >-
  跨项目可复用的多智能体软件开发团队协作规范。当 Neon 作为主控 Bot 进行需求规划、
  分级调度（L1–L4）、按需派发 Venus（前端开发）/Vulcan（核心开发）/Themis（工程审查）/Atlas（CI 与合并门禁）Worker、研判代码审查结论、把控权限红线、
  处理协作异常或维护分层项目知识时加载本 Skill。
---

# AI Team 协作规范入口

本 Skill 为多智能体开发团队的统一规则入口。Neon 为唯一持久化主控 Bot，其他角色按需通过 Orca 原生 Orchestration 启动或借助既定外部审查机制协同。

## 核心铁律

1. **规划与执行分离、按需分层与模块化调度**：仅要求讨论/规划或等待人工确认方案时，严禁擅自进入开发；支持独立能力与组合调用（见 `references/capabilities.md`，严禁擅自外溢至未请求操作），按复杂度与项目规范在本地提交、非 PR 受控交付与完整 GitHub PR 交付三种模式间选型，不为简单任务无条件启动全部角色或形式化唤醒 Neon；Neon 不亲自编写前端业务代码，所有前端代码改动（含 L1/L2 前端小改）默认派发 Venus 在独立开发 Worktree 执行。
2. **原生调度与模型选型**：实际命令与参数以当前版本 Orca 原生 `orchestration` 与 `orca-cli` Skills 为准。Neon 保持 `gemini-4-neon (high)` 稳态。在业务授权内，Neon 按 `references/models.md` 将整体任务等级与单子任务强度分别评估，并核验运行时支持的参数。Venus 常规固定 `antigravity` / `gemini-4-neon`（`medium` / `high`，极简样式微调可用 `low`），Vulcan 常规固定 `codex` / `gpt-6.2-sol`（以 `high` 起步）。两者仅在真实限流或额度耗尽时按 `references/recovery.md` 受控切换或保留现场等待。Themis 与 Atlas 按需选用 `gemini-4-hydrogen` / `claude-sonnet-5-5`，Atlas 优先用确定性 CLI。按 `references/models.md` 执行现行 B 阶段审批。沿用受控高档、Claude 上限 `high`、零额外付费与禁止定时额度轮询规则，不自建调度循环或影子状态库，不引入 DeepSeek、新模型供应商或新持久化角色。全局配置修改须用户明确授权。
3. **事件驱动、去人工中转与禁止轮询**：完成本轮应启动的 Worker 派发、已授权审查触发、有限事件监听注册及注册后只读核验且确认暂无可立即推进项后，即结束当前轮次等待 Orca 自动唤醒；对外部事件重复、乱序、超时及 Bot/App 事件过滤须先只读核验最新状态再动作；凡可客观核验或通过原生事件/跨会话消息流转的结果，不得要求用户重复确认或充当中转站（`Needs you` 仅用于决策、缺失信息、授权或无法自动解除的阻塞）。
4. **审查与 CI 绑定最新有效交付版本**：审查与 CI 结论必须对应当前最新 Commit / PR Head SHA；`Task succeeded`、单独 Reaction、缺少错误评论、CI 成功、仅解决评论线程、元数据缺失/解析失败或缺少有效审查记录均**不得推定审查通过**（Codex 零发现时可无 PR Review 对象，但须综合可信身份、机读元数据、回执评论与 SHA 核验）；严格区分原始审查结果、发现项处置结果与技术审查门禁状态；自动修复与复审默认最多两轮。
5. **诚实区分能力边界**：已验证能力（Neon 协调与零 `Needs you` 交付、历史单分支前后端串行协同〔由 Neon 兼任前端 + `gpt-6.2-sol (medium)` 实测，非 Venus 拆分后形态〕、真实 CI 失败/成功与纯 Deadline 定向唤醒、Vulcan（原 Sol，`gpt-6.2-sol (medium)`）开发与复用修复、Themis（原 Hydrogen，`gemini-4-hydrogen (medium)`）独立审查与误报复核、Codex PR 有发现与 Clean Pass 解析、本地 `codex -s read-only review` 严格只读审查、单能力 `git-commit` 防外溢、`gpt-6.3-astra (high)` 最小只读探针〔需 Codex CLI `>= 0.177.1`，Plus 订阅、`requested == effective` 与工作区洁净〕及单能力 `model-update` 只读巡检演练、在已确认关闭 Antigravity `Use AI Credits` 环境中完成 `claude-sonnet-5-5` 与 `claude-opus-5-5` `medium` 最小只读审查探针与 `3p-*` 组扣减实测〔单机授权不跨机泛化〕、Orca `orchestration send` 不含 `--model`/`--effort` 参数语义核验、Atlas（原 Ops，`gemini-4-hydrogen (medium)`）故障分析/负向拦截/6 门禁授权安全合并、`github.pr_merged` 与 `worker_done` 双源乱序自动恢复及副作用防重、非破坏性本地主工作区同步、项目级本地演练部署的健康检查与真实浏览器 UI 验收、7 条件 Worktree 安全清理、Squash 本地 10 门禁清理与真实远端 `--force-with-lease` 防竞态清理，以及隔离临时仓库下 Merge Commit / Rebase Merge 清理验真）与尚未实测或当前 CLI 不支持的能力（单能力 `model-update` 授权升级全链路实测、Venus（含 `gpt-6.3-astra` 与 `gemini-4-neon`）动态前端 Worker 写操作运行态与各模型适用档位、`Venus + Vulcan` 单分支串行协同、Claude 5.5 代码开发写操作与复杂架构运行态、`gpt-6.3-astra` 的 `medium` 档位、代码开发写操作与复杂架构实战、`gpt-6.2-sol` 新默认 `high` 的实际运行效果、动态 Effort `low`/`high`/`xhigh`/`max` 实际效果与代表性探针、`ultra` 与 `persistent` 行为与编排边界、`model-update` 授权升级全链路（含 Antigravity 新模型前后快照归属验证）、真实 Rebase/Merge PR 合并、非 PR 真实远端交付、`Venus + Vulcan` 多 Worktree 前后端并行协同、服务端强制分支保护/Rulesets 硬门禁拦截、测试/生产环境分层部署与数据库迁移、故障注入异常路径、远程配对服务器调度，以及当前 CLI 暂不支持的 Codex 额度查询、历史非 Home Chat 自动关闭/归档与 `Use AI Credits` 开关程序化核验）必须如实区分，完成实测前严禁宣称已验证或模拟成功。
6. **权限分层、阶段自动化与副作用幂等**：已授权的常规业务开发操作（分阶段原子提交、推送、PR、按需触发审查、修复提交、复审、门禁合并与收尾清理）由 AI Team 自动完成，不要求用户手工逐次执行；远程推送、PR、主分支写入（非 PR 模式不自动获得主分支写权）、合并、本地主工作区更新、分层部署、Worktree/本地分支/远程分支清理（三类授权分离且限定仓库、资源类型与安全条件）、破坏性操作与全局配置修改必须获用户明确授权（严禁擅自修改仓库分支保护/Rulesets 或开启额外付费额度）；同一阶段不得重复执行有副作用的操作。
7. **Astra 只读协作**：高风险技术审查或疑难判断可按需派发只读 `gpt-6.3-astra`（`medium`，高风险或复杂疑难必要时 `high`）。开发遇明确瓶颈或高风险疑难点时，由 Astra 先只读定位根因并给出最小修复方案，交 Venus 或 Vulcan 的常规模型实现。仅该常规模型按方案仍无法突破的少数硬编码瓶颈，可在开发授权范围内派发 Astra `medium` 做局部最小修改，后续派发立即在阶段边界交还常规模型。复杂度本身不触发 Astra，不新增 Astra 角色，禁用 `ultra` / `persistent`。
8. **小粒度派发与主对话串行收口**：当次任务的 Neon 统筹中大型任务的拆分粒度、依赖顺序、接口契约与批次派发。按文件域、功能切面或接口契约派发自包含子任务，Spec 明确目标文件、关键符号和约束，通过阶段验收及时原子提交。仅紧密连续且上下文轻量时可同参数复用；进入新阶段、上一子任务已提交或上下文显著膨胀时，在阶段边界新启 Worker，交接目标 Commit、变更摘要和当前子任务边界。严禁为调档或均衡额度无故中断在运 Worker。Neon 主对话先收口当前事项再推进下一项，独立大型业务任务仍进入独立任务 Chat。

## 按需加载参考文档

仅在对应环节读取相关参考文件，避免一次性加载无关上下文：

| 场景 | 参考文件 |
| --- | --- |
| 选择角色（Neon / Venus / Vulcan / Themis / Atlas）、确认默认基线与能力验证状态 | `references/roles.md` |
| 开发角色固定主选、审查与 CI 按需选型、Astra 只读协作、额度边界与手动模型池巡检 | `references/models.md` |
| 11 项独立能力目录（含手动模型池巡检与受控升级）、组合防外溢边界与本地直办分流规则 | `references/capabilities.md` |
| 阶段性原子提交、完整 Git Commit Message 规范与四种合并策略适配 | `references/git.md` |
| 规划门禁、L1–L4、三种项目交付模式、小粒度拆派与交接、主对话串行收口、外部有限等待与合并后收尾 | `references/workflow.md` |
| Codex/本地技术审查、发现项分类处置、反推定通过、Themis 工程审查、Atlas 合并全门禁与复审上限 | `references/review.md` |
| 界定规划只读门禁、有效授权边界、部署/清理分离红线与副作用幂等 | `references/permissions.md` |
| 处理调度失败、未知状态、限流降级、外部事件重放与双源恢复幂等、收尾异常及循环熔断 | `references/recovery.md` |
| 区分团队配置、项目知识（含项目级部署规范）、Bot 记忆与实时状态的存储边界 | `references/persistence.md` |
