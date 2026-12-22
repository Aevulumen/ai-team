# ai-team

可跨项目复用的 AI 软件开发团队配置仓库，独立于具体业务项目仓库与 Orca 内部运行时数据维护。

> **v1.7.0 已废弃。** 当前技能回退基线为 `v1.5.2`，完整提交 SHA 为 `bbf52d95c1c4b23c1546bfe87034d03823916acb`。

## 设计原则

- **最小必要实现**：仅保留跨项目通用的团队角色、协作流、审查、权限、恢复与持久化规范，避免冗余模板。
- **复用 Orca 原生能力**：不自行实现 Orca 已提供的调度、收件箱、Worktree 与会话管理，也不在文档中硬编码复制大量 CLI 参数；实际命令以当前版本 Orca 原生 `orchestration` 与 `orca-cli` Skills 为准。
- **能力边界透明**：明确区分已验证能力与待接入能力，不编造未验证的模型 ID 或服务状态，不模拟外部审查成功。
- **跨项目解耦**：不包含任何特定业务项目的路径、分支名或历史 Run/Task/Dispatch ID。

## 团队架构与能力状态

Neon 为唯一持久化主控 Bot，其他动态 Worker（统一采用希腊/罗马神话角色命名：Venus 前端开发、Vulcan 核心/后端开发、Themis 工程合理性审查、Atlas CI 与合并门禁）按需通过 Orca 原生 Orchestration 启动，任务完成后允许自动释放。不接入 DeepSeek，不新增持久化角色或单独设立 Astra 角色，不引入新模型供应商或额外付费订阅。

**当前调度规则**见 [模型规范](skills/ai-team/references/models.md)。Venus 和 Vulcan 的常规开发主选分别为 `gemini-4-neon` 和 `gpt-6.2-sol`，Vulcan 以 `high` 起步。主人已按策略 B 常规放行 `gpt-6.2-sol high`。任何 Astra/Opus 派发、其他模型新增 Worker 的 `high` 及以上和 `gpt-6.2-sol` 的 `xhigh` 及以上，均须先按 B 询问并获当阶段授权，重试、升级与回退同样适用。不切账号、不开额外付费。正在使用的 Neon `SOUL.md` 或主人现行权限、计费与审查要求更严格时，继续优先适用。

项目 → Neon 与 Neon → Worker 的入口见 [派发入口](skills/ai-team-dispatch/SKILL.md) 和 [工作流](skills/ai-team/references/workflow.md)。回退撤回 v1.6.0 的续接防护（`44347651d6f8c9886694a7f4975744b062f0d1af`）。Orca 原生 `send` 的续接可能返回 `follow_up`、`reopened` 或 `started_fresh`。仅在当前 Host 和原生命令参数能保证投递原会话、未命中时拒绝的情况下发送增量。可能新启或重开时，先核验有效模型、档位、额度、计费及权限，履行适用的 B 确认，再按原生指南显式派发并传入自包含 Spec。

[团队入口](skills/ai-team/SKILL.md) 提供角色、工作流与参考文档索引。v1.7.0 的常驻说明、技能与引用段落的历史离线计量及验证边界见 [输入验证](checks/README.md)。

中大型任务由当次任务的 Neon 统筹拆分与批次，按文件域、功能切面或接口契约逐段派发并及时原子提交。新阶段、已提交或上下文明显膨胀时在阶段边界换新 Worker。Neon 主对话先收口当前事项再推进下一项，独立大型业务任务仍在独立任务 Chat 处理。

| 角色 | 运行形态 | Agent / 模型 / 推理强度 | 核心职责 | 当前状态 |
| --- | --- | --- | --- | --- |
| **Neon** | 持久化主控 Bot | Antigravity / `gemini-4-neon`（稳态，以实际模型目录为准） / `high` | 唯一项目协调者、需求分析与规划（规划与执行分离）、架构设计、UI/UX 方案与视觉验收把关、任务拆分与动态成员调度（在授权业务任务内按角色规则决定模型与 Effort）、审查研判、最终验收、合并后按授权更新本地/部署/清理、知识维护；**不亲自编写前端业务代码**，前端改动（含 L1/L2 小改）默认派发 Venus | 核心协调、事件/Deadline 唤醒、零 `Needs you` 自动交付及合并后本地收尾闭环已实测验证（`high` 稳态） |
| **Venus**（新增） | 按需动态前端 Worker | 常用 `gemini-4-neon`，按模型规范选择合规备选 | 前端开发、UI/UX 页面/组件/样式/交互实现、前端测试/构建、按审查与 CI 故障分析修复前端缺陷及阶段性原子提交（仅上下文轻量且紧密连续时可同参数复用） | **待实测**：Astra、Gemini 等模型作为 Venus 的写操作与各档位，以及 `Venus + Vulcan` 单分支串行与多 Worktree 并行协同 |
| **Vulcan**（原 Sol） | 按需动态核心/后端 Worker | 常用 `gpt-6.2-sol`，以 `high` 起步，按模型规范选择合规备选 | 核心代码、后端与复杂业务逻辑开发、单元测试、阶段性原子提交、按审查与 Atlas CI 分析修复缺陷（仅上下文轻量且紧密连续时可同参数复用） | `gpt-6.2-sol`：`medium` 已验证（历史实测主体为原 Sol），新默认 `high` 及 `low`/`xhigh`/`max` 档位待进一步实测；`gpt-6.3-astra`：`high` 最小只读探针已验，写操作与复杂架构实战待实测（`ultra`/`persistent` 禁用）；Claude 5.5：`medium` 最小只读探针已验（单机授权不跨机泛化），写代码运行态及 `low`/`high` 档位待进一步实测（不支持 `xhigh` 及以上） |
| **GitHub Codex Code Review / 本地技术审查** | 外部 PR 或无 PR 本地审查 | PR 轨用 GitHub Codex Code Review；无 PR 轨支持异构独立 Worker 或本地 `codex -s read-only review`（默认单技术审查员，仅重大风险、结论争议或确有明确质量收益时加第二视角） | 技术正确性、代码实现与质量、业务逻辑与潜在 Bug、需求完成度、安全/数据一致性/回归风险审查 | PR 有发现与 Clean Pass、本地 `codex -s read-only review` 已实测；无 PR 真实远端交付待实测 |
| **Themis**（原 Hydrogen） | 按需只读 Worker | 动态选型 Antigravity `gemini-4-hydrogen`（`low`–`xhigh`）或 `claude-sonnet-5-5`（`low`–`high`）；重大架构/安全复核按需选 `claude-opus-5-5`（`medium`/`high`），高风险技术审查或疑难判断可引入只读 Astra | 工程合理性只读审查（过度防御/实现/权限、冗杂设计、不必要抽象与复杂度、易用性与最小必要实现），与技术审查互补并按需复核误报 | `gemini-4-hydrogen (medium)` 与 `claude-sonnet-5-5 / opus-5-5 (medium)` 只读探针已验证（历史实测主体为原 Hydrogen）；其余 Effort 档位待进一步实测 |
| **Atlas**（原 Ops） | 按需独立 Worker | 确定性检查优先 Actions/`gh`/Orca CLI；需 Worker 时动态选型 `gemini-4-hydrogen` 或 `claude-sonnet-5-5`（常规门禁 `low`/`medium`，复杂 CI 分析 `medium`/`high`；与 Themis 独立会话），高风险技术问题或疑难判断可引入只读 Astra | PR/CI 状态获取、CI 失败日志分析上报、负向拦截、6 项全门禁核验（含软门禁说明）与 `--match-head-commit` 授权安全合并（禁用 `--admin`） | `gemini-4-hydrogen (medium)` 已实测验证（历史实测主体为原 Ops）；低/高档位与 Claude CI 分析待进一步实测 |

> **角色命名与模型 ID 说明（v1.3.0）**：Vulcan（原 Sol）、Themis（原 Hydrogen）、Atlas（原 Ops）仅更改角色名，`gemini-4-neon`、`gemini-4-hydrogen`、`claude-sonnet-5-5`、`claude-opus-5-5`、`gpt-6.2-sol`、`@codex review` 与 `codex -s read-only review` 等底层模型 ID 与 CLI 命令保持不变；历史实测记录沿用原模型 ID 并注明实测主体；`gpt-6.3-astra` 为后续纳入模型池的局部攻坚选项（需 Codex CLI `>= 0.177.1`），不单独设立 Astra 角色。

## 目录结构

```text
ai-team/
├── README.md                              # 仓库说明、能力状态与安装兼容指引（本文件）
├── checks/                                # 仅用于仓库内离线验证，不安装到 Bot 或全局配置
├── bots/
│   └── neon/
│       └── SOUL.md                        # Neon 主控 Bot 的可复用 SOUL 模板
└── skills/
    ├── ai-team/
    │   ├── SKILL.md                       # Neon Bot 专属团队协作规范入口（按需加载下述参考文档）
    │   └── references/
    │       ├── roles.md                   # 角色分工、默认基线与能力验证状态
    │       ├── models.md                  # 常规主选、Effort、额度与手动模型池巡检升级
    │       ├── capabilities.md            # 11 项独立能力目录（含手动模型池巡检与受控升级）、组合防外溢边界与本地直办分流
    │       ├── git.md                     # 阶段性原子提交、完整 Commit Message 规范与四类合并策略适配
    │       ├── workflow.md                # 规划门禁、L1–L4、三种交付模式、小粒度拆派、交接、主对话收口与清理
    │       ├── review.md                  # PR/无 PR 互补审查、动态审查强度、反推定通过与合并全门禁
    │       ├── permissions.md             # 规划只读门禁、三类清理授权、单能力硬锁与零额外付费红线
    │       ├── recovery.md                # 异常处理、未知状态边界、限流降级、双源防重与熔断机制
    │       └── persistence.md             # 五层知识与状态持久化边界规范
    └── ai-team-dispatch/
        └── SKILL.md                       # 普通项目智能体调用 Neon 的跨项目统一入口
```

## 能力验证状态与已知限制（当前能力验证基线）

以下严格区分**已实测验证能力**与**尚未实测能力、待进一步验证项及当前 CLI 限制**，后续接入正式业务项目时须按实测边界审慎启用：

### 已实测验证能力

- **团队基建与会话隔离**：五层知识与状态边界、Neon 新会话冷启动加载、规划与执行只读门禁、跨项目 `ai-team-dispatch` 原生路由、独立任务 Chat 隔离、单能力 `git-commit` 仅生成信息防外溢实测，以及 Orca `orchestration send` 不含 `--model`/`--effort` 参数的阶段交接语义核验。
- **前后端串行协同与审查闭环**：单分支单 Worktree 严格文件边界串行协同（**历史实测主体**：原 Sol 角色 `gpt-6.2-sol (medium)` 核心代码/测试/部署规范 + **Neon 兼任前端**的实际 UI/UX 与集成测试，并非拆分出 Venus 后的形态）、GitHub Actions CI 失败与成功定向唤醒、Atlas 故障日志分析与负向拦截、Vulcan 上下文复用修复、Codex PR 有发现与 Clean Pass（零发现）交叉核验及误报经 Themis 独立复核处置、本地 `codex -s read-only review` 严格只读审查、Themis `medium` 独立只读审查、纯 Deadline 排除已终态 CI 重放的有限等待。
- **Claude 5.5 最小只读探针与额度组核验（限已独立确认关闭额外付费的环境）**：在人工确认 Antigravity `Use AI Credits` 关闭的单机环境中，已完成 `claude-sonnet-5-5` 与 `claude-opus-5-5`（`medium`）最小只读审查探针（均 `PASS`、工作区洁净、正常释放）并实证独立扣减 `Claude and GPT models`（`3p-5h` / `3p-weekly`）额度组（同等短任务 Opus 消耗约为 Sonnet 的 2 倍）；**单机启用授权绝不自动泛化至其他机器或账户**。
- **`gpt-6.3-astra (high)` 最小只读探针与 `model-update` 只读巡检**：需 Codex CLI `>= 0.177.1`；Plus 订阅下 `high` 最小只读探针（Orca 发现、`requested == effective`、工作区洁净）已验证，并已完成单能力 `model-update` 只读巡检演练。
- **安全合并与零 `Needs you` 自动收尾**：Atlas 6 项全门禁核验（含软门禁明示）与 `--match-head-commit` 授权 Squash 合并、`github.pr_merged` 与 `worker_done` 双源乱序到达自动恢复与副作用防重、非破坏性 `fast-forward` 本地主工作区同步（含祖先前置核验与更新后精确 SHA 校验）、项目级 `DEPLOY.md` 受控本地演练部署（仅绑定本地回环、隔离数据文件、健康检查 + HTTP CRUD + 真实浏览器 UI 验收）、7 条件 Worktree 原生安全清理（支持保留分支的本地 Orca Host 不传 `--force` 与 `--delete-branch`）、**真实仓库 10 门禁 Squash 本地分支受控 `git branch -D` 与真实远端 `--force-with-lease` 防竞态精确删除**，以及**隔离临时仓库下 Merge Commit（`git branch -d`）与 Rebase Merge（SHA 重写、`git cherry` 正负向拦截与受控 `git branch -D`）实测验证**。

### 尚未实测能力、待进一步验证项与当前 CLI 限制

- **Venus 动态前端 Worker 与 `Venus + Vulcan` 协同**：拆分后，`Venus`（含 `gpt-6.3-astra` 与 `gemini-4-neon`）作为动态 Worker 的写操作运行态及各模型适用档位、`Venus + Vulcan` 单分支串行协同均待实测（Neon 作为唯一持久化主控 Bot 的 `high` 稳态与历史“Neon 兼任前端 + `gpt-6.2-sol (medium)`”串行协同已验证，不等同于 Venus 运行态）。
- **动态 Effort 多档位与 Claude 写代码运行态**：除各模型已注明的实测范围外，`low` / `high` / `xhigh` / `max` 的实际运行效果、Claude 5.5 承担代码开发写操作与复杂架构攻坚的端到端表现均待进一步实测；Codex `ultra` 与 `persistent` 禁止调度；`gpt-6.3-astra` 代码开发写操作与复杂架构实战、`low`/`medium`/`xhigh`/`max` 档位均待实测；单机/新账户启用 Claude 前仍须人工独立确认 `Use AI Credits` 关闭（当前 CLI 不支持程序化核验该开关），且当前 `codex` CLI 尚不支持直接查询订阅额度。
- **服务端强制分支保护 / Rulesets**：尚未在启用 GitHub 服务端强制保护与 Required Status Checks 的仓库上实测硬门禁拦截；在受套餐限制的仓库中仍以 Atlas 6 项软门禁把关并如实标注。
- **故障注入异常路径**：以下保护逻辑已由规范与命令参数约束，但尚未通过人工造障注入实测——合并瞬间并发提交触发 `--match-head-commit` 竞态拒绝、主工作区存在脏文件或分支分叉中止同步、部署健康检查失败触发受控回滚、清理 7 项条件不满足中止清理、以及 `worker_done` 先于 `github.pr_merged` 到达后手动移除冗余监听。
- **跨环境与大规模并行**：`Venus + Vulcan` 多 Worktree 前后端真正并行开发与分支集成、测试/生产环境分层部署、数据库迁移审批及远程配对服务器（`--on`）调度尚未在真实业务项目演练。
- **第三方外部审查契约边界**：第三方 GitHub App（如 `chatgpt-codex-connector[bot]`）的审查完成事件仍不可直接作为稳定唤醒源，须继续使用排除已终态 CI 的有限 `--once --by` 等待；`codex-review-state:v1` / `codex-review-receipt:v1` 非官方承诺永久稳定 API 契约，解析异常须保持待审阻塞。
- **历史独立任务 Chat 自动关闭/归档（CLI 能力限制）**：当前版本 Orca 平台自身可能自动关闭部分已完成或闲置任务会话，CLI 已支持列举（`orca bot chats --all`）、重命名及通过 `orca bot chats open` 带历史重开多数已关闭任务 Chat，但**尚不支持由 CLI 主动关闭、归档或删除非 Home Bot Chat**；“正常完成任务 Chat 保留 7 天后关闭/归档且不默认永久删除”作为未来 CLI 支持后的管理规范，目前由用户按需通过 Orca UI 管理（严禁使用定时唤醒、后台轮询、浏览器模拟点击或修改底层会话文件绕过；Home Chat 永久保护）。
- **非 PR 交付轨与真实 Rebase/Merge PR 合并**：无 PR 受控交付（含本地独立技术审查）及真实 GitHub 仓库的 `--merge` / `--rebase` PR 合并规范已定型（Merge Commit 与 Rebase Merge 清理门禁已在隔离临时仓库完成正负向实测），真实业务仓库端到端实测待后续自然任务验证。
- **Windows 子进程 PID 记录细节**：Windows 下通过启动器拉起本地服务进程时，父启动器进程与实际监听端口的子进程 PID 可能不同，项目级部署脚本应优先指向真实可执行文件或结合端口监听进程记录 `process.json`。
- **`model-update` 授权升级子模式**：实际接入新一代模型的只读探针与配置同步全链路，待实际出现新模型升级需求时实测验证（含 Antigravity 新模型前后快照归属验证；只读巡检与既有配置同步机制已具备基础）。

## 启用、跨电脑安装与日常使用

本仓库仅作为团队配置的权威版本源。**现有环境回退**须先完成独立审查并核对活动任务。备份 Neon 当前的 10 份团队技能、共享源当前的 `ai-team-dispatch/SKILL.md` 与当前生效的 `SOUL.md`，记录全局链接和 Orca 镜像的类型与目标，逐文件比对备份与原件的 SHA-256。备份须放在 Orca 与所有代理的技能扫描根目录之外，Windows 可在 `C:/Users/YJS/.orca/backups/` 下新建目录。禁止把备份放入 Bot 技能目录或手工写入 Orca 自动镜像。现有环境仅同步两套技能，保留当前生效的 `SOUL.md` 并核验回退前后的 SHA-256 一致。以下为新环境安装指引。

- **Neon Bot 角色配置**：新环境经用户确认后，从下方已审查的配置提交取 `bots/neon/SOUL.md`，安装到对应 Bot 主目录的 `SOUL.md`。`v1.5.2` 仅提供 11 份技能文件的基线。
- **Neon Bot 专属 Skill（`ai-team`）**：按照 Orca Bot 规范，仅安装到目标 Neon Bot 主目录下的 `skills/ai-team/`（而非全局目录，且**不要直接编辑 Orca 自动生成的 `.agents/skills/` 或 `.claude/skills/`**），由 Orca 在新会话启动时自动为该 Bot 链接。
- **跨项目全局调用入口（`ai-team-dispatch`）**：供普通项目聊天中的 Codex、Antigravity 等智能体调用 Neon，不复制 `ai-team` 的内部调度规则。仅安装 `ai-team-dispatch` 至全局，两个客户端共用本仓库 `skills/ai-team-dispatch/` 作为唯一版本化配置源，避免多份副本漂移；**CC Switch 原有 Skill 管理方式、目录及链接保持不变**，不将 `ai-team-dispatch` 拷贝进 CC Switch 目录。

### 跨电脑快速安装清单（Windows / macOS / Linux）

1. **前置准备**：安装 Orca（若需使用“仅删 Worktree、保留分支”清理能力，须核验当前 Orca CLI 与目标 Host 支持省略 `--delete-branch` 时默认保留本地分支）、Git、GitHub CLI（执行 `gh auth login` 登录）及对应客户端（Antigravity / Codex），并在 Orca 中创建或确认唯一的持久化主控 Bot（Neon）。
2. **获取并核对配置源**：从包含该提交及 `v1.5.2` 标签的仓库克隆到独立配置目录 `<path-to-ai-team>`，进入该目录。将 `REVIEWED_SHA` 替换为用户确认已通过独立累计审查的完整回退提交 SHA。逐条执行，命令失败、提交或标签无法取得、校验不符时先停。

   ```sh
   git rev-parse --verify "v1.5.2^{commit}"
   git diff --exit-code bbf52d95c1c4b23c1546bfe87034d03823916acb REVIEWED_SHA -- skills/ai-team skills/ai-team-dispatch
   git rev-parse --verify "REVIEWED_SHA:bots/neon/SOUL.md"
   git show "REVIEWED_SHA:bots/neon/SOUL.md"
   ```

   标签须解析为上方完整基线 SHA，技能目录须无差异。该回退提交的 SOUL blob 须为 `55762d23397e98e26a6ab39edb0c1d114b044fa1`，并核对其中的历史审批条款，即任何 Astra/Opus 或新增 Worker 的 `high` 及以上均先按 B 询问并取得当阶段批准，且禁止切换账号、开启额外付费和绕过审查。然后执行 `git switch --detach REVIEWED_SHA`，用 `git rev-parse HEAD` 核对完整 SHA，并用 `git status --porcelain` 确认配置源洁净。整个安装从这一已审查的检出目录取文件。
3. **部署 Neon Bot 配置（先备份再同步）**：如目标已有配置，按上方备份要求办理。新环境将这次已核验的 `bots/neon/SOUL.md` 复制到 `<neon-bot-home>/SOUL.md`，用 SHA-256 核对源与目标一致；已在运行的 AI Team 回退时保留当前生效的 SOUL。将同一检出目录的 `skills/ai-team/` 复制到 `<neon-bot-home>/skills/ai-team/`。禁止从历史标签读取或复制 SOUL，禁止覆盖 `MEMORY.md`、`bot.json`、`AGENTS.md` 或手改 `.agents/skills` / `.claude/skills`。
4. **链接全局 `ai-team-dispatch`**：
   - **Windows**：按下方「Windows 环境下 `ai-team-dispatch` 安装与兼容性说明」分别为 Codex（`Junction`）与 Antigravity（`SymbolicLink`）创建链接；
   - **macOS / Linux**：先确保父目录存在（`mkdir -p ~/.codex/skills ~/.gemini/config/skills`），确认目标路径无非预期冲突后，分别为 Codex（`~/.codex/skills/ai-team-dispatch`）与 Antigravity（`~/.gemini/config/skills/ai-team-dispatch`）创建指向 `<path-to-ai-team>/skills/ai-team-dispatch` 的目录符号链接（`ln -s`）。
5. **冷启动核验**：在 Neon 新建只读会话确认实际加载的 `SOUL.md` 与预期来源及其 B 阶段审批条款一致，且可用技能列表中的 `ai-team` 已直接加载；在任意业务项目分别新建 Codex / Antigravity 会话确认可用技能列表直接包含 `ai-team-dispatch` 且不含完整 `ai-team`。
6. **接入正式业务项目**：在目标业务仓库补充 `AGENTS.md` 与 `docs/ai/`（含项目背景、待办、开发日志及满足 7 项要素的 `DEPLOY.md`），建议在远端仓库开启服务端 Branch Protection / Rulesets 与 Required Status Checks，再按需在项目聊天中显式呼叫 AI Team / Neon 项目经理启动独立任务。

### 交给 AI 一键初始化（新电脑快速部署）

在新电脑上完成下列**人工前置**后，即可把仓库链接交给 AI，一次性完成配置与验真。

#### 人工前置（AI 无法代劳）

1. 安装 Orca、Git、GitHub CLI（`gh auth login`）、Antigravity CLI 与 Codex CLI 并完成登录。需要启用局部攻坚模型 `gpt-6.3-astra` 时，Codex CLI 需 `>= 0.177.1`。
2. 在 Orca 界面手动创建持久化主控 Bot（如 Neon，选择 Antigravity 及对应模型）；Orca 不允许 AI 静默创建 Bot。
3. Windows 需开启「开发者模式」或具备管理员权限，以便为 Antigravity 创建目录 `SymbolicLink`（macOS / Linux 无此限制）。
4. 如需在新电脑启用 Claude Sonnet 5.5 / Opus 5.5，必须先针对**本机及目标账户**，在 Antigravity 界面**亲自确认 `Use AI Credits` 已关闭**，并由你**明确单独授权**后方可启用；单机或单账户授权不跨机、跨账户泛化。

#### 可直接复制交给 AI 的指令模板

```text
请按 <repo-url> 仓库的 README 完成本机 AI Team 一次性初始化与验真，已通过独立累计审查的完整回退提交为 <reviewed-sha>。

1. 克隆包含该提交与 v1.5.2 标签的仓库到 <path-to-ai-team>。按「跨电脑快速安装清单」第 2 步逐项验证标签 SHA、11 份技能与标签一致，以及 <reviewed-sha> 中回退 SOUL 的 blob 和历史阶段审批条款。通过后只检出 <reviewed-sha>；缺少对象或核验失败就停。
2. 如目标已有配置，按上方现有环境要求先备份文件与链接元数据并核对 SHA-256。新环境从已审查的检出目录复制 bots/neon/SOUL.md 到 <neon-bot-home>/SOUL.md，校验源与目标 SHA-256 一致；已在运行的 AI Team 回退时保留原有生效 SOUL。只从该检出目录同步 skills/ai-team/。不得使用历史标签的 SOUL，不得覆盖 MEMORY.md、bot.json、AGENTS.md，不得手改 .agents/skills 或 .claude/skills。
3. 按当前系统为 Codex 与 Antigravity 创建全局 ai-team-dispatch 链接，指向 <path-to-ai-team>/skills/ai-team-dispatch：Windows 下 Codex 用 Junction、Antigravity 用 SymbolicLink；macOS / Linux 用 ln -s。创建前确认目标路径无非预期冲突，不得触碰 CC Switch 的任何目录与链接。
4. 核验链接目标、关键文件 SHA-256、Orca / Git / gh / Codex CLI / Antigravity CLI 版本。分别用 `orca agent models --agent antigravity --json` 和 `orca agent models --agent codex --json` 确认 Venus 的 `gemini-4-neon` 与 Vulcan 的 `gpt-6.2-sol` 支持实际检出的 `skills/ai-team/references/models.md` 所规定的起步档位，派发时显式传入对应的 `--effort`。本模板校验的 `v1.5.2` 回退基线保留两者的 `medium` 常规档。需要启用 Astra 时另查 Codex CLI `>= 0.177.1`，并核验 `gpt-6.3-astra` 及拟用强度。此步骤仅检查目录，不派发开发任务。启动 Worker 前按 `models.md` 核验额度和计费，并执行实际生效的 SOUL.md 与本 README 所列现行 B 确认要求中更严格的条款；真实限流或额度耗尽按 `recovery.md` 处理。再做冷启动验证：Neon 会话加载的 SOUL.md 与预期来源及其 B 阶段审批条款一致，且已加载 ai-team；业务项目的 Codex / Antigravity 会话含 ai-team-dispatch 且不含完整 ai-team。
5. 全程不得执行 git push、打 tag 或其他远程写操作；遇到权限或登录问题请停止并告知我。
6. （可选）仅当我已针对本机及目标账户亲自确认 Antigravity 的 Use AI Credits 已关闭，并在此明确单独授权时，才启用 Claude Sonnet 5.5 / Opus 5.5；Opus 探针与派发仍按本 README 所列现行 B 确认要求取得当阶段批准，并把我的个人偏好写入 MEMORY.md。
```

> [!NOTE]
> 第 6 条为**可选条款**：仅当你已针对本机及目标账户在 Antigravity 界面亲自确认 `Use AI Credits` 已关闭，并愿意明确单独授权时才保留，否则请删除该条。
### Windows 环境下 `ai-team-dispatch` 安装与兼容性说明

#### 实测兼容性结论（特定环境与版本）

在 **Windows 10 22H2 + Orca 1.4.297 + Antigravity CLI 1.5.26** 环境下实测链接兼容性结论如下（仅代表该版本与环境下的实测行为，不作为所有 Antigravity 版本的普遍限制；后续动态模型目录与 CLI 行为已进一步在 **Orca 1.4.304 + Antigravity CLI 1.5.28 + Codex CLI 0.177.0** 复核，具体命令与模型支持仍以目标机器实时探测为准）：

- **Codex**：使用目录联接（`Junction`）指向本仓库 `skills/ai-team-dispatch`，新会话可正常发现并加载。
- **Antigravity**：使用 `Junction` 时，即使 `SKILL.md` 可正常读取且 SHA-256 与配置源一致，Antigravity 新会话仍无法发现该 Skill；更换为目录符号链接（`SymbolicLink`）后，新会话可正常发现并加载。

基于上述实测结果，Windows 推荐采用**单一 Git 配置源 + 客户端差异化链接**：

- **Codex**：`Junction`（`%USERPROFILE%\.codex\skills\ai-team-dispatch`）
- **Antigravity**：`SymbolicLink`（`%USERPROFILE%\.gemini\config\skills\ai-team-dispatch`；创建目录符号链接可能需要**管理员权限**或已开启 **Windows 开发者模式**）

#### PowerShell 安装命令

先将 `$RepoRoot` 替换为本机 `ai-team` 仓库路径后执行（自动创建缺失父目录、校验每步退出码；已存在且类型与目标均完全匹配当前配置源时幂等跳过，其他冲突安全中止）：

```powershell
$RepoRoot    = '<path-to-ai-team>'
$DispatchSrc = Join-Path $RepoRoot 'skills\ai-team-dispatch'
if (-not (Test-Path -LiteralPath (Join-Path $DispatchSrc 'SKILL.md'))) { throw "未找到配置源: $DispatchSrc" }
$ExpectedSrc = (Resolve-Path -LiteralPath $DispatchSrc).Path.TrimEnd('\')

$Specs = @(
  @{ Link = (Join-Path $env:USERPROFILE '.codex\skills\ai-team-dispatch');          Type = 'Junction';     Flag = '/J' },
  @{ Link = (Join-Path $env:USERPROFILE '.gemini\config\skills\ai-team-dispatch'); Type = 'SymbolicLink'; Flag = '/D' }
)

foreach ($spec in $Specs) {
  $link = $spec.Link
  $parent = Split-Path -Parent $link
  if (-not (Test-Path -LiteralPath $parent)) {
    New-Item -ItemType Directory -Path $parent -Force | Out-Null
  }
  if (Test-Path -LiteralPath $link) {
    $existing = Get-Item -LiteralPath $link
    $target = ($existing.Target | Select-Object -First 1)
    $resolvedTarget = if ($target) { (Resolve-Path -LiteralPath $target -ErrorAction SilentlyContinue).Path } else { $null }
    if ($existing.LinkType -eq $spec.Type -and $resolvedTarget -and ($resolvedTarget.TrimEnd('\') -ieq $ExpectedSrc)) {
      Write-Output "已正确链接，跳过: $link"
      continue
    }
    throw "目标已存在且不匹配预期配置源或链接类型，已中止: $link (LinkType=$($existing.LinkType), Target=$target)"
  }
  cmd /c mklink $($spec.Flag) "$link" "$ExpectedSrc"
  if ($LASTEXITCODE -ne 0) {
    throw "创建 $($spec.Type) 失败（退出码 $LASTEXITCODE）: $link（SymbolicLink 需管理员权限或已开启 Windows 开发者模式）"
  }
}
```

#### 从 Junction 安全迁移至 SymbolicLink（Antigravity）

若 Antigravity 入口此前已按 `Junction` 创建，请按以下步骤安全迁移。脚本会先校验新配置源并记录原联接目标，若重建符号链接失败则自动恢复原联接。**严禁**对联接点执行 `rmdir /s` 或 `Remove-Item -Recurse`，否则可能误删配置源目录内文件：

```powershell
$RepoRoot    = '<path-to-ai-team>'
$DispatchSrc = Join-Path $RepoRoot 'skills\ai-team-dispatch'
$AgyLink     = Join-Path $env:USERPROFILE '.gemini\config\skills\ai-team-dispatch'

# 1. 移除前先校验目标配置源完好
if (-not (Test-Path -LiteralPath (Join-Path $DispatchSrc 'SKILL.md'))) { throw "配置源异常，已中止迁移: $DispatchSrc" }
$ExpectedSrc = (Resolve-Path -LiteralPath $DispatchSrc).Path.TrimEnd('\')

# 2. 确认现有路径确为 Junction 并记录原目标（避免误删真实目录或失败后无法恢复）
$item = Get-Item -LiteralPath $AgyLink -ErrorAction Stop
if ($item.LinkType -ne 'Junction') { throw "当前并非 Junction（LinkType=$($item.LinkType)），已中止迁移" }
$OldTarget = ($item.Target | Select-Object -First 1)
if (-not $OldTarget) { throw "无法读取原 Junction 目标，已中止迁移" }

# 3. 仅移除联接点本身（不触碰配置源）
cmd /c rmdir "$AgyLink"
if ($LASTEXITCODE -ne 0) { throw "移除旧 Junction 失败（退出码 $LASTEXITCODE），已中止迁移" }

# 4. 重建为 SymbolicLink；失败时自动恢复原 Junction
cmd /c mklink /D "$AgyLink" "$ExpectedSrc"
if ($LASTEXITCODE -ne 0) {
  $createExit = $LASTEXITCODE
  cmd /c mklink /J "$AgyLink" "$OldTarget"
  if ($LASTEXITCODE -ne 0) {
    throw "创建 SymbolicLink 失败（退出码 $createExit），且恢复原 Junction 失败，请手动执行: cmd /c mklink /J `"$AgyLink`" `"$OldTarget`""
  }
  throw "创建 SymbolicLink 失败（退出码 $createExit，需管理员权限或已开启 Windows 开发者模式）；已自动恢复原 Junction -> $OldTarget"
}
```

#### 安装后验证

1. **核验链接类型、目标路径与 SHA-256 一致性**：

```powershell
$RepoRoot    = '<path-to-ai-team>'
$DispatchSrc = Join-Path $RepoRoot 'skills\ai-team-dispatch'
$CodexLink   = Join-Path $env:USERPROFILE '.codex\skills\ai-team-dispatch'
$AgyLink     = Join-Path $env:USERPROFILE '.gemini\config\skills\ai-team-dispatch'

# 预期：Codex 为 Junction，Antigravity 为 SymbolicLink，两者 Target 均指向 $DispatchSrc
Get-Item -LiteralPath $CodexLink, $AgyLink | Select-Object FullName, LinkType, Target | Format-List

# 预期：三处 SKILL.md 均可正常读取且 SHA-256 完全一致
Get-FileHash -LiteralPath (Join-Path $DispatchSrc 'SKILL.md'), `
  (Join-Path $CodexLink 'SKILL.md'), `
  (Join-Path $AgyLink 'SKILL.md') -Algorithm SHA256 | Format-Table -AutoSize
```

2. **核验新会话实际 Skill 加载**：在普通业务项目中分别**新建** Codex 会话与 Antigravity 会话，确认可用技能列表直接包含 `ai-team-dispatch`（不依赖磁盘搜索），且不包含仅属于 Neon Bot 的完整 `ai-team`。

#### 安全回滚（仅移除链接，不删除配置源）

移除 Windows 目录 `Junction` 与目录 `SymbolicLink` 均使用 `cmd /c rmdir`（切勿使用 `rmdir /s` 或 `Remove-Item -Recurse`）：

```powershell
$RepoRoot    = '<path-to-ai-team>'
$DispatchSrc = Join-Path $RepoRoot 'skills\ai-team-dispatch'
$CodexLink   = Join-Path $env:USERPROFILE '.codex\skills\ai-team-dispatch'
$AgyLink     = Join-Path $env:USERPROFILE '.gemini\config\skills\ai-team-dispatch'

if ((Get-Item -LiteralPath $CodexLink -ErrorAction SilentlyContinue).LinkType -in @('Junction', 'SymbolicLink')) {
  cmd /c rmdir "$CodexLink"
}
if ((Get-Item -LiteralPath $AgyLink -ErrorAction SilentlyContinue).LinkType -in @('Junction', 'SymbolicLink')) {
  cmd /c rmdir "$AgyLink"
}

# 确认配置源与 CC Switch 目录均完好
Test-Path -LiteralPath (Join-Path $DispatchSrc 'SKILL.md')
```
