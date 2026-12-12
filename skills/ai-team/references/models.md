# 多模型资源池、动态 Effort 调度与额度优化规范

本规范将团队角色与具体模型及思考强度（Effort）解耦，在既有订阅额度内由 Neon 按任务实际需要自主、动态地完成模型与强度选型，**不新增持久化角色，不引入新模型供应商、付费 API Key、额外付费额度或定时额度轮询服务**。

## 一、可用模型资源池、参数边界与验证状态

派发 Worker 前，实时可用模型及支持的 Effort 列表始终以当前运行环境 `orca agent models --agent <agent> --json` 与 `agy models` 实际输出为准，绝不编造模型 ID，**严禁向目标模型传入运行时不支持的 `--effort`**。

| 平台 / 额度组 | Orca Agent | Orca `--model` ID | 运行时支持的 `--effort` | 能力验证与边界状态 |
| --- | --- | --- | --- | --- |
| **Antigravity · Gemini Models 组** | `antigravity` | `gemini-4-neon` | `low` / `medium` / `high` / `xhigh` | Neon 唯一持久化主控 Bot（`high` 稳态）**已验证**；作为 Venus 动态前端 Worker（`low` / `medium` / `high` / `xhigh`）的运行态与写操作**待实测** |
| **Antigravity · Gemini Models 组** | `antigravity` | `gemini-4-hydrogen` | `low` / `medium` / `high` / `xhigh` | `medium` 运行态（Themis / Atlas，历史实测主体为原 Hydrogen / Ops）**已验证**；`low` / `high` / `xhigh` 档位待进一步实测 |
| **Antigravity · Claude and GPT 组** | `antigravity` | `claude-sonnet-5-5` | `low` / `medium` / `high`（**上限 `high`，禁传 `xhigh` 及以上**） | Orca 发现、`medium` 最小只读审查探针与 `3p-*` 组扣减已在确认关闭额外付费的环境中**验证**；代码开发与前端写操作（Vulcan / Venus）及 `low`/`high` 档位待进一步实测 |
| **Antigravity · Claude and GPT 组** | `antigravity` | `claude-opus-5-5` | `low` / `medium` / `high`（**上限 `high`，禁传 `xhigh` 及以上**） | Orca 发现、`medium` 最小只读审查探针与 `3p-*` 组扣减（同等短任务消耗约为 Sonnet 5.5 的 2 倍）已在确认关闭额外付费的环境中**验证**；代码开发与前端写操作（Vulcan / Venus）、`low`/`high` 及复杂架构实测待进一步验证 |
| **Codex 订阅** | `codex` | `gpt-6.2-sol` | `low` / `medium` / `high` / `xhigh` / `max` / `ultra` | `medium` 主力开发（Vulcan，历史实测主体为原 Sol）与审查**已验证**；Venus 前端分流写操作待实测；`low` / `high` / `xhigh` / `max` 档位待进一步实测；`ultra` **暂不纳入默认调度** |
| **Codex 订阅** | `codex` | `gpt-6.3-astra` | `low` / `medium` / `high` / `xhigh` / `max` / `ultra` / `persistent`（`ultra` 与 `persistent` **暂不纳入默认调度**） | 需 Codex CLI `>= 0.177.1`；Plus 订阅下 `high` 最小只读探针（Orca 发现、`requested == effective` 与工作区洁净）**已验证**；代码开发写操作、复杂架构实战及 `low` / `medium` / `xhigh` / `max` 档位待进一步实测；`ultra` 与 `persistent` **暂不纳入默认调度** |
| **GitHub Codex Code Review** | 外部 PR 服务 | GitHub PR `@codex review` | — | **已验证**（独立 PR 审查额度；有发现与 Clean Pass 结构均已实测） |

> **`gpt-6.3-astra` 定位**：仅作为模型池内用于更复杂任务的可选高阶模型，不新增持久化角色，亦不单独设立 Astra 角色；`gpt-6.2-sol` 仍为常规及较复杂开发主力。
>
> **角色更名说明**：Vulcan（原 Sol）、Themis（原 Hydrogen）、Atlas（原 Ops）仅更改角色名，上表模型 ID 与 `--effort` 取值不变；表中“历史实测主体”指实测时使用的原角色名。Venus 为新增前端 Worker，沿用同一模型池与 Effort 边界。
>
> **关键传参区别**：`agy models` 返回拼接格式（如 `claude-sonnet-5-5-medium`），而 `orca orchestration worker-start --agent antigravity` 必须拆分传入基础模型 ID 与推理强度（如 `--model claude-sonnet-5-5 --effort medium`）。
>
> **跨机与跨账户授权边界**：单机或单账户下已完成 Claude 启用确认与探针验证，**绝不自动泛化为其他机器或账户自动获得启用授权**；任何新机器或新账户首次启用 Claude 模型前，仍须独立确认 Antigravity `Use AI Credits` 已关闭并获得用户明确授权。

## 二、双独立评估维度与动态 Effort 选择原则

### 1. 两个独立评估维度（解耦整体流程与子任务强度）
- **整体任务等级（L1–L4）**：决定工作流路径、参与角色、质量门禁与人工授权要求。
- **单个 Worker 子任务复杂度**：决定该次派发实际使用的模型与 `--effort`。
- **参考而不绑定**：L1–L4 与 Effort 的对应关系**仅作为推荐参考，不构成固定绑定**。即使整体任务为 L4，其内部简单配置修改、常规接口适配、只读日志查询等子任务也可以使用 `low` 或 `medium`；**但绝不得因局部子任务采用较低 Effort 而降低整体任务的安全、审查与验收门禁**。

### 2. Effort 分档原则
- **`low`**：简单、明确、低风险子任务（如极简局部修改、确定性小范围复核、常规合并门禁核验等）。
- **`medium`**：常规开发、标准缺陷修复、常规审查及一般 CI 故障分析。
- **`high`**：复杂业务逻辑、跨模块开发、高难度审查及复杂多步骤构建/集成排障。
- **`xhigh`**：复杂推理、疑难问题、核心架构设计与高风险技术攻坚。**不强制限定于 L4**，具有较高推理需求的 L3 子任务也可使用（仅限运行时支持 `xhigh` 的模型）。
- **`max`**：极端复杂且确有必要的受控任务。**不强制要求先完成一次 `xhigh` 失败尝试**；若任务确有必要且 Neon 能给出合理判断依据，可直接受控派发，避免机械逐级试错（仅限运行时支持 `max` 的模型，不作为常规开发默认档）。
- **日常实践偏好**：`gpt-6.2-sol` 常用 `medium` / `high` 处理常规及较复杂代码问题；`gpt-6.3-astra` 处理更复杂任务时默认首选 `high`（多数复杂场景无需更高强度，`xhigh` / `max` 仅在极端确有必要时受控使用，避免无谓消耗 Plus 额度）。
- **`ultra` 与 `persistent`**（`persistent` 为 `gpt-6.3-astra` 持久长时自治模式）：均**暂不纳入默认团队调度**，实际行为、额度消耗与受控编排隔离边界待专项验证。

### 3. 角色与模型解耦及推荐参考矩阵（非固定绑定）

Neon 保持 `gemini-4-neon (high)` 稳态并承担唯一项目经理职责（**不亲自编写前端业务代码**，前端实现由 Venus 承担）；获得业务任务授权后，**其余动态 Worker（Venus、Vulcan、Themis、Atlas）的模型与 Effort 由 Neon 根据具体子任务自主决定，不机械绑定角色默认值，亦无需为常规选型或强度调整逐次请示用户**。

| 角色 / 能力 | 主选 / 常用模型 | 动态自主选型与替代范围 | 子任务 Effort 推荐参考 | 使用原则 |
| --- | --- | --- | --- | --- |
| **Neon（唯一协调者 / UI/UX 方案与验收把关）** | `gemini-4-neon` | 保持固定 | `high`（稳态） | 唯一持久化主控 Bot，优先保障必要协调与收尾能力；不直接编写前端业务代码 |
| **Venus（前端开发 Worker）** | `gemini-4-neon`（默认主选，与 Neon 同模型但为独立会话上下文的动态 Worker） | 偏重复杂前端工程/状态逻辑或 Gemini 组额度吃紧时，可主动分流至 `claude-sonnet-5-5`（`low`–`high`，上限 `high`）或 `gpt-6.2-sol`（常用 `medium` / `high`）；极复杂前端工程攻坚按需可选 `gpt-6.3-astra (high)`（禁 `ultra` / `persistent`） | 常规 `medium`，极简样式微调 `low`，复杂 UI/交互 `high`，高难度前端攻坚优先 `high`（`gpt-6.3-astra` 默认首选 `high`，多数复杂场景无需更高）；`xhigh` 仅限支持该档位的模型在极端确有必要时受控使用；Claude 严格不超过 `high`；`gpt-6.3-astra` / `gpt-6.2-sol` 均禁 `ultra` 与 `persistent` | 运行态与写操作**待实测**；按任务适配、上下文连续性与额度选型，不机械绑定单模型 |
| **Vulcan（核心与后端开发、修复）** | `gpt-6.2-sol`（常规与较复杂开发主力，但非不可替代固定模型） | 更复杂的架构设计、跨模块开发与疑难攻坚可动态选用 `gpt-6.3-astra`（默认首选 `high`，多数场景无需更高强度；极端必要受控 `xhigh` / `max`，禁 `ultra` / `persistent`），或分流至 `claude-sonnet-5-5` / `claude-opus-5-5`；常规开发亦可选用 `claude-sonnet-5-5` | `gpt-6.2-sol` 常用 `medium` / `high`，极简子任务 `low`；`gpt-6.3-astra` 默认 `high`；Claude 严格不超过 `high` | 优先按任务适配与上下文连续性选型，不机械绑定单模型 |
| **PR 技术审查（PR 轨）** | GitHub Codex Code Review | 仅在存在重大架构/安全/数据风险、审查结论争议或确有明确质量收益时按需增加第二技术审查视角；遇限流或不可用时可补充本地异构辅助审查（**不替代 `references/review.md` 中的 PR Codex 技术审查门禁**） | —（补充本地 Worker 时按审查复杂度选 `medium` / `high`） | 默认单个合适技术审查员；不为形式重复审查 |
| **本地技术审查（无 PR 轨）** | 异构独立 Worker（`claude-sonnet-5-5` / `gpt-6.2-sol`）或本地 `codex -s read-only review` | 重大架构、安全、迁移或核心接口复核可选 `claude-opus-5-5 (high)` 或 `gpt-6.3-astra (high)`（多数场景无需高于 `high`，禁 `ultra` / `persistent`） | 局部改动 `low` / `medium`，跨模块 `high`，重大架构/安全 `claude-opus-5-5 (high)`、`gpt-6.3-astra (high)` 或 `gpt-6.2-sol (xhigh)` | 坚持独立上下文与优先异构交叉审查；普通任务单审查员，按需增加第二视角 |
| **Themis（工程合理性审查）** | `gemini-4-hydrogen` / `claude-sonnet-5-5` | 可在确认关闭额外付费的环境中主动由 `claude-sonnet-5-5` 承担；高风险架构/安全复核可选 `claude-opus-5-5` | 极简局部 `low`，常规 `medium`，跨模块/多文件 `high`，重大架构/安全 `claude-opus-5-5 (high)` 或 `gemini-4-hydrogen (xhigh)` | 只读互补审查；与技术审查及 Atlas 保持独立上下文 |
| **Atlas（CI 分析与合并门禁）** | 确定性 CLI 优先；需 Worker 时选 `gemini-4-hydrogen` 或 `claude-sonnet-5-5` | 适合的 CI 分析与常规门禁可主动分流至 `claude-sonnet-5-5` | 常规合并门禁核验 `low` / `medium`，一般 CI 分析 `medium`，极复杂构建链故障按需 `high` | 确定性状态检查优先 `gh`/Actions/Orca CLI，不无故拉起高强度 Worker |

## 三、多因素模型选择与额度感知调度

### 1. 五项综合决策因素
Neon 选择动态 Worker 模型时，综合权衡以下五项因素：
1. **任务能力适配**：编码、推理、只读审查或日志分析与模型优势的匹配度；
2. **风险及质量要求**：是否涉及安全、权限、数据迁移或核心架构；
3. **Worker 上下文连续性**：同一任务链路内优先保留既有有效上下文，减少无谓切换成本；
4. **模型额度及重置周期**：参考各组当前剩余比例与窗口刷新时间；
5. **实际运行能力及限流情况**：当前运行环境实时支持列表与是否出现限流报错。

### 2. 按需只读查询（零轮询、不虚构）
- **Antigravity 额度查询**：仅在**新派发 Worker 前**或遭遇限流时，按需执行一次 `agy usage --json`（只读、零 Token 消耗），读取 `Gemini Models`（`gemini-5h` / `gemini-weekly`）与 `Claude and GPT models`（`3p-5h` / `3p-weekly`）的 `remaining_fraction` 及重置时间。
- **禁止后台定时轮询**：不建立定时任务或常驻进程周期刷新额度；若 `agy usage --json` 执行失败、超时或格式变化，保持稳健默认选型并如实记录，**严禁虚构额度数据**。
- **Codex 额度边界**：当前 `codex` CLI **不支持**直接查询订阅额度，默认保持正常调度，仅在收到真实限流报错时执行受控切换或保留现场等待。

### 3. 主动分流原则与软阈值引导（非强制停止线）
- **主动分流而不必苦等阈值**：**不必等待某额度组低于 25% 才开始分流**；若多个模型均能胜任当前子任务，可主动选择额度相对充足且重置周期更优的资源组（如在 Gemini 组周余量明显偏紧而 Claude 组充裕时，主动由 `claude-sonnet-5-5` 承担常规开发、工程审查、本地技术审查或适合的 CI 分析）。
- **禁止机械拉平百分比**：**不得仅为了让不同额度组的剩余百分比趋于一致而切换模型，亦不得假定不同额度池具有相同的绝对可用量**。
- **25% / 10% 软引导阈值**（取目标组 `5h` 与 `weekly` 两者较低剩余比例参考；**均非强制停止线，允许在确有需要时用尽全部已有订阅额度**）：
  - **> 25%**：综合五项因素正常调度，并可在胜任前提下主动向余量更充足的资源组分流。
  - **10% – 25%**：优先考虑将可替代的新子任务分流至其他额度更充足的模型组，并收紧非必要的高强度档位。
  - **0% – 10%**：减少非必要低优先级任务，**但允许继续执行必要开发、审查及关键任务收尾**；优先保障 Neon 的必要协调与收尾能力，但不强制保留固定额度比例。
  - **实际额度耗尽或触发真实限流**：受控切换至其他可用模型组继续推进，或保留完整任务现场与状态等待额度窗口刷新后恢复。

## 四、运行中任务调整、Worker 复用与红线

- **严禁为均衡额度或调档无故中断在运 Worker**：正常执行中的 Worker 不得仅因额度平衡或 Effort 调整而被中断、停止或切换；但若发现越权操作、明确安全风险或任务现场异常，仍严格执行原有停止与现场保护规则（见 `references/recovery.md`）。
- **阶段边界变更模型或 Effort 的实测语义**：实测确认当前 Orca `orchestration send` 不支持变更 `--model` 或 `--effort`；变更下一阶段的模型或思考强度前须先核验当前版本 Orca 实际支持的会话参数变更与复用语义，**在未验证原生支持前，严禁假定向原 Dispatch 发送 follow-up 会自动修改模型或 Effort**。确需切换模型或提升/调整 Effort 时，应在**阶段边界启动新参数 Worker**，并通过**任务摘要、实际 Commit、剩余工作及关键约束**完成清晰上下文交接。
- **严禁触发额外付费**：仅使用现有订阅额度，**严禁开启 Antigravity `Use AI Credits` 额外付费、购买按量额度、配置付费第三方 API Key 或引入新订阅**；无法确认额外付费开关已关闭时，不得启用对应高风险计费路径并如实告知用户。

## 五、手动触发的模型池巡检与受控升级（`model-update`）

### 1. 触发方式与两段式分离

- 仅由用户手动触发，严禁建立定时轮询或静默改写全局配置。
- 默认进入只读巡检子模式；仅在用户确认目标变更名单并独立确认零额外付费边界后，才允许进入授权升级子模式。

### 2. 子模式 A：只读巡检与升级提案

- **实时只读采集**：`orca agent models --agent antigravity --json`、`orca agent models --agent codex --json`、`agy models` 与按需一次 `agy usage --json`；命令失败、超时或格式变化时如实标注，严禁虚构。
- **逐项比对**：与当前 `references/models.md`、`references/roles.md` 比对，输出 5 项结构化结论：
  1. 新增候选模型：模型 ID、是否支持 `--effort`、`isDefault` / 是否标记 legacy、所属平台与预计额度组；
  2. 既有池变化：下线、标记 legacy、Effort 范围变更；
  3. 角色映射建议：Venus / Vulcan / Themis / Atlas 各自建议替换主选、纳入备选或暂缓；
  4. 需人工确认的计费边界：特别是 Antigravity `Use AI Credits` 关闭确认，以及跨机/跨账户不泛化原则；
  5. 界面模型提醒：Neon 持久化主控 Bot 自身会话模型由 Orca 客户端界面选择器决定，CLI 无法自动切换界面选项；如有新旗舰可用，由用户在界面按需同步切换。

### 3. 子模式 B：授权探针验证与受控配置同步

- **最小只读探针**：对本次批准纳入的新模型逐一执行最小只读 Worker 派发，核验 `requested == effective`、目标 `--effort` 生效、工作区洁净；对目标执行机器及账户须**先人工确认 Antigravity `Use AI Credits` 已关闭**（单机/单账户确认不跨机泛化），并对 Antigravity 新模型逐一按需比对探针前后的 `agy usage --json` 快照，**额度组变化仅作为归属佐证，不作为零额外付费的独立证明**。`requested == effective`、目标 `--effort` 生效或额度组归属任一证据无法核实时，必须立即暂缓/停止将该模型纳入模型池及后续同步。
- **授权分层**：配置 Worktree 修改、本地 `main` 非破坏性 `ff-only` 合入、Neon 生效配置单向同步，均须具备各自明确且仍有效的用户授权；仅批准只读探针不自动获得写配置、合入主分支或同步生效权限。
- **受控配置更新与同步**：在 `ai-team` 独立配置 Worktree 最小化更新模型池、角色映射及能力验证状态（新纳入模型的写操作与高阶 Effort 在实测前须如实标注“待实测”，`SOUL.md` 默认保持稳定）；仅在针对同一最终 `HEAD` SHA 的完整累计独立只读审查 `PASS` 及既有非破坏性 `ff-only`/洁净门禁全部满足后，才 `ff-only` 合入本地 `main`；任一授权或门禁缺失即立即停止并保留现场。合入后先备份至技能扫描目录之外再单向同步至 Neon，并完成多端 SHA-256 与新会话冷启动验真。
- **发布隔离**：远程推送与版本标签仍须在汇报完整验收报告后另获用户正式授权。
