# 多模型资源池、Effort 调度与额度规范

Neon 在既有订阅额度内按角色规则选择模型与 Effort。全部新派发按子任务与当前账户选型。团队不新增持久化角色，不引入新模型供应商、付费 API Key、额外付费额度或定时额度轮询服务。

## 一、可用模型资源池、参数边界与验证状态

派发 Worker 前，实时可用模型及支持的 Effort 列表始终以当前运行环境 `orca agent models --agent <agent> --json` 与 `agy models` 实际输出为准，绝不编造模型 ID，**严禁向目标模型传入运行时不支持的 `--effort`**。

| 平台 / 额度组 | Orca Agent | Orca `--model` ID | 运行时支持的 `--effort` | 能力验证与边界状态 |
| --- | --- | --- | --- | --- |
| **Antigravity · Gemini Models 组** | `antigravity` | `gemini-4-neon` | `low` / `medium` / `high` / `xhigh` | Neon 唯一持久化主控 Bot（`high` 稳态）**已验证**；作为 Venus 动态前端 Worker（`low` / `medium` / `high` / `xhigh`）的运行态与写操作**待实测** |
| **Antigravity · Gemini Models 组** | `antigravity` | `gemini-4-hydrogen` | `low` / `medium` / `high` / `xhigh` | `medium` 运行态（Themis / Atlas，历史实测主体为原 Hydrogen / Ops）**已验证**；`low` / `high` / `xhigh` 档位待进一步实测 |
| **Antigravity · Claude and GPT 组** | `antigravity` | `claude-sonnet-5-5` | `low` / `medium` / `high`（**上限 `high`，禁传 `xhigh` 及以上**） | Orca 发现、`medium` 最小只读审查探针与 `3p-*` 组扣减已在确认关闭额外付费的环境中**验证**；代码开发与前端写操作（Vulcan / Venus）及 `low`/`high` 档位待进一步实测 |
| **Antigravity · Claude and GPT 组** | `antigravity` | `claude-opus-5-5` | `low` / `medium` / `high`（**上限 `high`，禁传 `xhigh` 及以上**） | Orca 发现、`medium` 最小只读审查探针与 `3p-*` 组扣减（同等短任务消耗约为 Sonnet 5.5 的 2 倍）已在确认关闭额外付费的环境中**验证**；代码开发与前端写操作（Vulcan / Venus）、`low`/`high` 及复杂架构实测待进一步验证 |
| **Codex 订阅** | `codex` | `gpt-6.2-sol` | `low` / `medium` / `high` / `xhigh` / `max` / `ultra` | `medium` 开发（Vulcan，历史实测主体为原 Sol）与审查**已验证**；作为 Venus 前端备选的写操作待实测；`low` / `high` / `xhigh` / `max` 档位待进一步实测；`ultra` **禁止团队调度** |
| **Codex 订阅** | `codex` | `gpt-6.3-astra` | `low` / `medium` / `high` / `xhigh` / `max` / `ultra` / `persistent` | 需 Codex CLI `>= 0.177.1`；Plus 订阅下 `high` 最小只读探针（Orca 发现、`requested == effective` 与工作区洁净）**已验证**；代码开发写操作、复杂架构实战及 `low` / `medium` / `xhigh` / `max` 档位待进一步实测；`ultra` 与 `persistent` **禁止团队调度** |
| **GitHub Codex Code Review** | 外部 PR 服务 | GitHub PR `@codex review` | — | **已验证**（独立 PR 审查额度；有发现与 Clean Pass 结构均已实测） |

> **角色更名说明**：Vulcan（原 Sol）、Themis（原 Hydrogen）、Atlas（原 Ops）仅更改角色名，上表模型 ID 与 `--effort` 取值不变；表中“历史实测主体”指实测时使用的原角色名。Venus 为新增前端 Worker，沿用同一模型池与 Effort 边界。
>
> **关键传参区别**：`agy models` 返回拼接格式（如 `claude-sonnet-5-5-medium`），而 `orca orchestration worker-start --agent antigravity` 必须拆分传入基础模型 ID 与推理强度（如 `--model claude-sonnet-5-5 --effort medium`）。
>
> **跨机与跨账户授权边界**：单机或单账户下已完成 Claude 启用确认与探针验证，**绝不自动泛化为其他机器或账户自动获得启用授权**；任何新机器或新账户首次启用 Claude 模型前，仍须独立确认 Antigravity `Use AI Credits` 已关闭并获得用户明确授权。

## 二、子任务选型与职责

整体 L1–L4 决定流程和门禁。单子任务按难度、风险和质量要求选最低胜任档位：`low` 简单低风险，`medium` 常规，`high` 复杂跨模块开发、审查或排障，`xhigh` / `max` 用于运行时支持且确有必要的开发攻坚（`max` 无需逐档试错）。另按 [审查规范](review.md) 在重大风险、结论争议或有明确质量收益时，可按第四节事先获批后用 `gemini-4-hydrogen (xhigh)` 或 `gpt-6.2-sol (xhigh)` 增加独立技术复核，须核验运行时支持、额度和计费，且不扩大至 `max`。Claude 上限 `high`，团队禁用 `ultra` / `persistent`。低档不降低整体门禁。

先筛出角色胜任、运行时支持且业务授权和计费合规的模型，再按第三节额度及重置时间、风险和同参连续性择优，启动前执行第四节确认。新派发包括开发、返修、审查和 CI，合规备选无需等到真实限流即可采用。没有合规胜任者时保留现场并说明阻塞。

| 角色 / 能力 | 常用模型与备选 |
| --- | --- |
| Neon | 唯一持久化主控，保持 `gemini-4-neon (high)`；不写前端业务代码 |
| Venus | 常用 `gemini-4-neon`，`gpt-6.2-sol` 或 `claude-sonnet-5-5` 可作授权且胜任的备选；极简样式可用 `low`，常规 `medium` |
| Vulcan | 常用 `gpt-6.2-sol`，`gemini-4-neon` 或 `claude-sonnet-5-5` 可作授权且胜任的备选；常规 `medium` |
| PR 技术审查 | GitHub Codex Code Review 为门禁；本地异构审查仅作辅助。仅重大架构/安全/数据风险、审查争议或明确质量收益时增加技术视角，见 [审查规范](review.md) |
| 本地技术审查 | 异构独立 Worker（`claude-sonnet-5-5` / `gpt-6.2-sol`）或 `codex -s read-only review`；重大架构/安全/迁移可考虑 Opus 或 Sol 受控高档，高风险疑难可考虑只读 Astra |
| Themis | `gemini-4-hydrogen` / `claude-sonnet-5-5` 工程合理性只读审查；重大架构/安全/核心迁移可考虑 Opus，高风险疑难可考虑只读 Astra |
| Atlas | Actions/`gh`/Orca CLI 优先；必要时选 `gemini-4-hydrogen` / `claude-sonnet-5-5`，高风险疑难可考虑只读 Astra |

开发、工程审查、技术审查与 CI/合并门禁保持职责和会话独立，编码会话不得独立审查自己的改动。验证状态见第一节。

**Astra 攻坚**：复杂度本身不触发 Astra。遇明确技术瓶颈或高风险疑难点，按第四节获批后先用 `medium` 只读诊断（确有需要可申请 `high`），由胜任的 Venus/Vulcan 常规模型落实最小方案。仅当常规模型按方案仍无法突破硬编码瓶颈时，才可单独申请 Astra `medium` 局部最小修改，须已有开发授权且明确写入范围。随后在阶段边界立即交回常规模型。不另设 Astra 角色。

## 三、额度来源与分流

- **Antigravity**：新派发前或真实限流时按需一次 `agy usage --json`。按组及窗口 ID 识别：`Gemini Models` 的 `gemini-5h` / `gemini-weekly`，`Claude and GPT models` 的 `3p-5h` / `3p-weekly`。同组共用额度，记录当前账户各窗口重置时间，并取有效 `remaining_fraction` 中必需窗口的最低剩余比例。任一已知有效窗口为零即耗尽；否则窗口缺失、过时、数据不适用或无法核实即为未知。组间百分比不等于相同绝对量。
- **Codex**：没有经核验的自动额度来源时按未知处理。仅使用用户提供或经独立核验的当前账户快照。查询失败或格式变化如实记录。禁止虚构数据、读取凭据或认证存储、切换账户及定时或后台轮询。
- **最紧窗口**：

  | 剩余 | 新派发规则 |
  | --- | --- |
  | `>25%` | 正常选择 |
  | `10%–25%`（含两端） | 同等胜任且授权时优先更富余的模型池，收紧非必要高档 |
  | `0% < 剩余 < 10%` | 仅必要协调、审查、CI 或关键收尾，优先保障 Neon；普通新工作转合规池或等待 |
  | `0%` 或真实限流 | 排除当前受限路径，按 [恢复规范](recovery.md) 处理 |
  | 未知 | 优先用已知可用的胜任池；确需使用未知池时保守用胜任的 `low` / `medium`，注明未知，不依赖未知额度承诺关键交付 |

- **计费边界**：无法确认计费时暂停对应路径并报告。禁开 `Use AI Credits`、购买额外额度、配置付费 API Key 或新增供应商/订阅，保留第一节 Claude 单机/单账户授权要求。禁止为额度平衡而中止在运 Worker，安全异常按恢复规范处理。

## 四、派发前确认（B）

- **先明确询问用户**：拟发起任何 Astra 或 Opus 调用（所有档位，包括只读、审查、诊断与探针），或任何新增 Worker 使用 `high` 及以上档位时，必须先明确询问。包括升级、回退、重试、重派、可能新启动的续接及模型巡检探针。沿原任务路径说明任务、阶段、角色、模型、有效 Effort、用途、必要性及读写范围，获用户明确批准后才能启动。通用开发授权、历史批准及沉默均无效；确认仅限明确批准的任务阶段和参数范围，超出即重新询问。
- **保留更严限制**：既有 Neon 主控不属于新增 Worker，不自动改主控。批准不覆盖运行时、计费、角色、只读、业务权限及审查限制。核验 retry 和回退路径的继承或有效默认参数，防止静默回退绕过门禁；参数无法确认时暂停对应启动；启动回执如显示实际模型或 Effort 超出批准范围，立即按恢复规范保护现场，禁止继续或补派。未获批准可另选合规且胜任的非门禁候选或等待。
- **复用与恢复**：同参复用与阶段换新按 [工作流](workflow.md#七worker-复用与生命周期)。`orchestration send` 不修改既有 Dispatch 模型或 Effort。新启动及确认旧派发已终结后的重派均重走本规范；原生幂等重放须保持已核验的原请求和参数。状态不明按 [恢复规范](recovery.md) 保护现场。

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

- **最小只读探针**：按第四节确认后，对本次批准纳入的新模型逐一执行最小只读 Worker 派发，核验 `requested == effective`、目标 `--effort` 生效、工作区洁净；对目标执行机器及账户须**先人工确认 Antigravity `Use AI Credits` 已关闭**（单机/单账户确认不跨机泛化），并对 Antigravity 新模型逐一按需比对探针前后的 `agy usage --json` 快照，**额度组变化仅作为归属佐证，不作为零额外付费的独立证明**。`requested == effective`、目标 `--effort` 生效或额度组归属任一证据无法核实时，必须立即暂缓/停止将该模型纳入模型池及后续同步。
- **授权分层**：配置 Worktree 修改、本地 `main` 非破坏性 `ff-only` 合入、Neon 生效配置单向同步，均须具备各自明确且仍有效的用户授权；仅批准只读探针不自动获得写配置、合入主分支或同步生效权限。
- **受控配置更新与同步**：在 `ai-team` 独立配置 Worktree 最小化更新模型池、角色映射及能力验证状态（新纳入模型的写操作与高阶 Effort 在实测前须如实标注“待实测”，`SOUL.md` 默认保持稳定）；仅在针对同一最终 `HEAD` SHA 的完整累计独立只读审查 `PASS` 及既有非破坏性 `ff-only`/洁净门禁全部满足后，才 `ff-only` 合入本地 `main`；任一授权或门禁缺失即立即停止并保留现场。合入后先备份至技能扫描目录之外再单向同步至 Neon，并完成多端 SHA-256 与新会话冷启动验真。
- **发布隔离**：远程推送与版本标签仍须在汇报完整验收报告后另获用户正式授权。
