---
name: ai-team-dispatch
description: >-
  仅在用户明确要求 AI Team、Neon 项目经理或多智能体团队协作执行时投递。单纯提及、讨论团队或任务复杂不触发。
---

# 项目会话 → Neon

意图不清先问。Neon 是唯一协调者，交接后只转达结果和决策，未经用户改令不绕行、并发实现或自行接管。

1. 按原生入口选 CLI，一次工具调用在内存分别捕获 `orca skills get orchestration` 和 `orca skills get orca-cli`（不加 `--json`）。按实际标题只输出两份首个二级标题前的内容和完整适用节。前者取 `Recipe`、`Safety`、`References`，唤醒加 `When Orca wakes you`。后者取 `Start Here`、`Messaging agents`、`Conditional references`，查树加 `Worktrees`。补齐原生必读节与参考，参数不明查 `--help`。标行号，同 Host、版本和内容指纹只补仍不可见的行，必要时在内存重取比对，变化或不明重核。
2. 同一决策点独立只读一次收齐，按身份筛选，分项保留退出码、匹配、歧义和错误，只补缺项或失败项。`orca bot list` 实时定位 Neon，缺失即报告，不创建。独立新请求用 `--chat new`，主题含项目和短目标。续接、返修、状态查询用 `orca bot chats --bot <neon>` 核验原 `--chat <chat_id>`，歧义请用户确认。不猜 ID、不重建、不默认走 Home、不关闭或重置活跃会话。
3. 唤醒、冲突或发送前重核路由和权限。不贴整表，不发送凭据或敏感信息。执行用 `--type handoff`，问询用 `--type question` 并保留执行权。多行用 `--body-file`。保留来源路由、原正文与回执，要求原请求回传。
4. 投递成功只报实际 Bot、类型、消息 ID、Chat 路由与主题，结束本轮等事件。回执异常先核实是否生效，必要时按原生指引凭原请求 ID 和原输入 `--retry-request`。禁止盲重试、轮询或重复派发。

## 正文与回传

新请求写明来源会话、项目、目标、能力与阶段、交付验收、仓库绝对路径、实时 Worktree 选择器、分支、完整基线 SHA、脏区与未跟踪范围、必要证据定位。明确允许、禁止、只读或规划停点、提交权和下游限制，保护用户修改。只引用易失真的原话。原 Chat 续接只补决定、变更与必要状态，延续有效授权。普通约 500、复杂约 1500 tokens，约束优先。

`reply` 可多次唤醒，禁用 `status` 代答、致谢或催促。收到独立问询用 `reply --id <question_msg_id>`，补充阻塞决策发回核验后的原任务 Chat。区分投递、接收、进展、阻塞、交付。问询只转答案与依据。按 Neon 工作流第八节核对实际交付、分支、完整 SHA、工作区、测试、独立审查、CI、PR 与合并、未验项、风险和收尾证据。缺项标明，必要时向原 Chat 问询。失败、异常或暂无回传只报已知消息 ID、Chat 和事实。
