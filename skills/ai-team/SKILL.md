---
name: ai-team
description: >-
  跨项目可复用的多智能体软件开发团队协作规范。当 Neon 作为主控 Bot 进行需求拆解、
  分级调度（L1–L4）、按需派发开发与审查 Worker、研判代码审查结论、把控权限红线、
  处理协作异常或维护分层项目知识时加载本 Skill。
---

# AI Team 协作规范入口

本 Skill 为多智能体开发团队的统一规则入口。Neon 为唯一持久化主控 Bot，其他角色按需通过 Orca 原生 Orchestration 启动。

## 核心铁律

1. **按需分层调度**：根据任务复杂度动态选择 L1–L4 流程，不为简单任务无条件启动全部角色。
2. **复用 Orca 原生能力**：实际命令与参数始终以当前版本 Orca 原生 `orchestration` 与 `orca-cli` Skills 为准，不自建调度循环或影子状态库。
3. **事件驱动、禁止轮询**：派发 Worker 后立即结束当前轮次，等待 Orca 自动唤醒。
4. **审查绑定 Commit**：审查结论必须绑定精确 Git Commit ID；`Task succeeded` 不等于审查 `PASS`；自动修复与复审默认最多两轮。
5. **诚实区分能力边界**：已验证角色（Neon / Sol / Hydrogen）可直接按规使用；预留角色（Astra / Ops）在未完成外部接入前严禁模拟成功。
6. **权限分层清晰**：常规开发协调在明确任务范围内自主推进；远程推送、合并、迁移、部署、破坏性操作及全局配置修改必须经用户明确授权。

## 按需加载参考文档

仅在对应环节读取相关参考文件，避免一次性加载无关上下文：

| 场景 | 参考文件 |
| --- | --- |
| 选择角色、确认模型/推理强度基线与能力状态 | `references/roles.md` |
| 判定 L1–L4 任务分级、跨工作区派发、Worker 复用与跨会话交付回传协议 | `references/workflow.md` |
| 组织代码审查、判断问题有效性、控制复审轮次 | `references/review.md` |
| 界定常规开发授权范围与高风险人工授权红线 | `references/permissions.md` |
| 处理权限阻塞、失败语义区分、未知状态与异常熔断 | `references/recovery.md` |
| 区分团队配置、项目知识、Bot 记忆与实时状态的存储边界 | `references/persistence.md` |
