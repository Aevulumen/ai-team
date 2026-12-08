# ai-team

可跨项目复用的 AI 软件开发团队配置仓库，独立于具体业务项目仓库与 Orca 内部运行时数据维护。

## 设计原则

- **最小必要实现**：仅保留跨项目通用的团队角色、协作流、审查、权限、恢复与持久化规范，避免冗余模板。
- **复用 Orca 原生能力**：不自行实现 Orca 已提供的调度、收件箱、Worktree 与会话管理，也不在文档中硬编码复制大量 CLI 参数；实际命令以当前版本 Orca 原生 `orchestration` 与 `orca-cli` Skills 为准。
- **能力边界透明**：明确区分已验证能力与待接入能力，不编造未验证的模型 ID 或服务状态，不模拟外部审查成功。
- **跨项目解耦**：不包含任何特定业务项目的路径、分支名或历史 Run/Task/Dispatch ID。

## 团队架构与能力状态

Neon 为唯一持久化主控 Bot，其他成员按需通过 Orca 原生 Orchestration 启动，任务完成后允许自动释放。

| 角色 | 运行形态 | Agent / 模型 / 推理强度 | 核心职责 | 当前状态 |
| --- | --- | --- | --- | --- |
| **Neon** | 持久化主控 Bot | Antigravity / `gemini-4-neon`（以实际模型目录为准） / `high` | 需求分析、项目管理、架构协调、前端与界面设计、任务派发、审查决策、最终验收、项目知识维护 | 已验证 |
| **Sol** | 按需 Worker | Codex / `gpt-6.2-sol` / `medium`（复杂任务可按规则调整） | 核心代码开发、单元测试、缺陷修复、技术实现 | 已验证 |
| **Hydrogen** | 按需 Worker | Antigravity / `gemini-4-hydrogen` / `medium` | 工程合理性只读审查（过度防御/实现/抽象/权限、冗余、复杂度、易用性与可维护性） | 已验证 |
| **Astra** | 外部技术审查 | GitHub Codex Code Review | 独立技术代码审查 | 预留角色（待接入外部服务） |
| **Ops** | CI 与合入协同 | 模型与事件接入方式暂不固定 | CI 状态检查、失败日志分析、修复通知、授权与检查满足后的合并 | 预留角色（待后续测试确定） |

## 目录结构

```text
ai-team/
├── README.md                              # 仓库说明、能力状态与结构索引（本文件）
├── bots/
│   └── neon/
│       └── SOUL.md                        # Neon 主控 Bot 的可复用 SOUL 模板
└── skills/
    ├── ai-team/
    │   ├── SKILL.md                       # Neon Bot 专属团队协作规范入口（按需加载下述参考文档）
    │   └── references/
    │       ├── roles.md                   # 角色分工、模型基线与生命周期规则
    │       ├── workflow.md                # L1–L4 动态分级工作流、事件调度与跨会话交付协议
    │       ├── review.md                  # 审查绑定、有效性研判与两轮修复上限规则
    │       ├── permissions.md             # 常规开发协调权限与高风险人工授权红线
    │       ├── recovery.md                # 异常处理、状态不确定性边界与熔断机制
    │       └── persistence.md             # 五层知识与状态持久化边界规范
    └── ai-team-dispatch/
        └── SKILL.md                       # 普通项目智能体调用 Neon 的跨项目统一入口
```

## 启用与同步方式（按需手动执行）

本仓库仅作为团队配置的权威版本源，不会自动修改运行中的 Bot 或全局配置：

- **Neon Bot 角色配置**：经用户审阅确认后，可将 `bots/neon/SOUL.md` 同步至对应 Bot 主目录的 `SOUL.md`。
- **Neon Bot 专属 Skill（`ai-team`）**：按照 Orca Bot 规范，仅安装到目标 Neon Bot 主目录下的 `skills/ai-team/`（而非全局目录），由 Orca 在新会话启动时自动为该 Bot 链接。
- **跨项目全局调用入口（`ai-team-dispatch`）**：供普通项目聊天中的 Codex、Antigravity 等智能体调用 Neon，不复制 `ai-team` 的内部调度规则；安装时推荐以本仓库 `skills/ai-team-dispatch/` 作为唯一版本化配置源，按目标客户端的全局 Skill 目录建立只读引用/目录链接，避免多份规则副本独立维护。
