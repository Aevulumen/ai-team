# ai-team

**v1.9.1** · [安装核心技能](#只安装核心技能) · [离线检查与场景验证](checks/README.md)

AI Team 默认优先让不同模型协作，只有一个合格模型时也能工作。直接说“用 AI Team”并给出目标和限制即可，无需每次指定多模型、购买指定订阅或安装 Orca。普通项目中，未调用团队的请求沿用原有处理方式。

本版将按需启动的只读方案设计从统筹中单列，创意拓展优先交 Gemini，之后的审查与收束优先交 GPT。沿用用户选定的协调者模型与档位。

## 直接使用

把 [skills/ai-team](skills/ai-team/SKILL.md) 整个目录放入支持的技能目录，保留 `references/`。也可以在当前仓库直接指定入口文件。下面三条请求分别适合探索、实现和审查。

> 用 AI Team 设计批量导入失败后的恢复流程。接口暂时不能改，请比较两条可行路径，给出推荐理由和验收例子。只做方案。

> 用 AI Team 修复搜索结果被旧请求覆盖的问题。只改相关文件，复现后验证乱序返回和清空搜索两种情况，不提交。

> 请 AI Team 独立审查这次改动。只读，覆盖基线到当前版本的完整差异，给出证据。若无法独立复核，请说明还缺什么。

## 能力分工

| 团队职责 | 合格人选的优先顺序 | 交付重点 |
| --- | --- | --- |
| Neon 统筹 | 用户自定。需要选人时 Claude → GPT → Gemini | 明确目标和授权，安排依赖及写入隔离，决定取舍并验收 |
| 只读方案设计 | 先 Gemini 创意拓展，后 GPT 审查与收束 | 给出有区分度的候选，再用契约、反例、风险与成本筛选 |
| Venus 前端实现 | Gemini → Claude → GPT | 实现交互与视觉方案，验证用户操作路径 |
| Vulcan 核心实现与验证 | GPT → Claude → Gemini | 核对契约、找反例、最小修复，给出可复现的测试证据 |
| 独立技术审查 | GPT → Claude → Gemini | 独立核查正确性、边界与回归 |
| Themis 工程审查 | Claude → GPT → Gemini | 独立核查复杂度、权限与可维护性 |
| Atlas 交付核验 | 实际工具和运行记录 | 核对版本、CI、审批和合并条件 |

先根据能力与授权按表分工，再看整项任务。优先跨家族协作，也可用同一家族中不同的合格型号。比如修复后端并独立审查时，若两个角色都首选 GPT，且 Claude 能合规承担复核，就让 GPT 修复、Claude 独立审查。已有协调者保留决策权。详见 [协作示例](skills/ai-team/references/roles.md) 和 [选模规则](skills/ai-team/references/models.md)。

- **缺员替代**。按能力和授权筛选，再按表选择。替代者须有独立有效授权，表内无人适用时也可选其他合格人选。首次派发、返修、换人及可能重开的续接按 [工作流第四节](skills/ai-team/references/workflow.md) 一次交齐目标、现场、权限、契约和验收依据。
- **优先复用缓存**。返修和各项独立复审优先回各自原会话。单会话约 256k 是软目标，按下一步输入、工具返回和生成预留空间。恢复首笔只补必要差异，先只读核实现场再展开。按 [缓存规则](skills/ai-team/references/persistence.md) 区分正常续接、压缩与中断。正常续接看首笔，压缩或中断恢复另看首笔未命中、前三笔回升速度和同轮后续最多 20 笔的表现。无用量数据也能工作，不为取样额外调用。
- **双层熔断**。同一目标内，首错暂停受影响路径，核实恢复后最多重入一次，同类故障复发即停并报告。宿主按同任务重试链（`retryOfDispatchId`）判定。`followUpOf` 只标记新任务的续接来源，不能证明沿用了会话或缓存。新链不借旧任务宿主计数，同一目标保留团队限制。上次已知累计值、本次事件增量、最新确认累计值分别报告；确认新增 0 但缺最新回执时累计仍写“未知”。宿主计数为零仍遵守团队限制，宿主已熔断不自动重试、换人、续接绕行或接管。无宿主只用团队规则。见 [恢复规则](skills/ai-team/references/recovery.md) 第六节。
- **主会话补位**时，若无合格执行者，仅原协调会话可在已有权限内完成剩余工作。已派发先按 [恢复规则](skills/ai-team/references/recovery.md) 确认旧写者已退出、无排队恢复并核对已有成果。任务交给 Neon 后，发起方不重复执行。交付时区分候选、派发、实际贡献和验收结果。
- **模型升级**时，新任务首次选模自动核对目标环境的目录。常规系列授权可覆盖同一产品线、同一能力等级的稳定新版，保留原已批档位和任务范围，须能确认不增加费用、不切换账号、不扩大权限。精确型号特批、单次许可和阶段审批不自动延续。指定版本、对照实验和在途任务保持原样。只在专项盘点、候选验证或更改长期配置时使用 `model-update`。
- **单模型兜底**。无法合规使用第二种型号或确无互补工作时，说明原因并完成已授权部分。多个独立会话可以分工，只有一个会话时复核自己的工作只算自检。
- **按贡献确认协作**。至少两个实际型号分别有可核实成果才报告多模型。不同会话、角色名和推理档位都不能证明型号不同。型号无法核实就标明未知。
- **明确要求优先**。可指定只用当前会话，也可要求必须多模型、跨家族或独立审查。缺少必需人选、服务或批准时保留该项门禁，继续其余获准工作。不自动开通服务、增加费用或切换账号。

## 选择入口

| 场景 | 入口和行为 |
| --- | --- |
| 直接调用团队 | 加载 [ai-team](skills/ai-team/SKILL.md)，当前会话统筹，优先让不同模型分工。指定只用本会话时按职责顺序完成 |
| 已在普通项目使用统一入口 | [ai-team-dispatch](skills/ai-team-dispatch/SKILL.md) 对新团队任务加载核心技能，遵循同一选模规则，支持从可信仓库的链接目标定位 |
| 明确交给 Neon Bot | 可选的 Orca 模式。用 `ai-team-dispatch` 转交，Neon 会话使用 Bot 自己配置的模型和档位，按 [SOUL.md](bots/neon/SOUL.md) 和已安装技能统筹 |

已交接的任务走原会话续接。仅讨论、维护技能或提及角色名不触发团队派发。

## 目录结构

```text
ai-team/
├── README.md                              # 使用与可选集成
├── checks/                                # 仓库内离线检查，无需安装到运行环境
├── bots/
│   └── neon/
│       └── SOUL.md                        # Neon 主控 Bot 的可复用 SOUL 模板
└── skills/
    ├── ai-team/
    │   ├── SKILL.md                       # 通用团队入口，可独立使用
    │   └── references/
    │       ├── roles.md                   # 分工、交接、冲突裁决与示例
    │       ├── models.md                  # 自动跟进模型升级、替代与专项巡检
    │       ├── capabilities.md            # 11 项独立能力及组合边界
    │       ├── git.md                     # 阶段性原子提交、完整 Commit Message 规范与四类合并策略适配
    │       ├── workflow.md                # 规划门禁、L1–L4、三种交付模式、小粒度拆派、交接、主对话收口与清理
    │       ├── review.md                  # PR/无 PR 互补审查、动态审查强度、反推定通过与合并全门禁
    │       ├── permissions.md             # 授权、数据边界与副作用防重
    │       ├── recovery.md                # 部分能力缺失、未知状态与事件恢复
    │       └── persistence.md             # 缓存、恢复首笔与持久化
    └── ai-team-dispatch/
        └── SKILL.md                       # 项目入口，可选跨会话交接
```

## 安装与验证

### 只安装核心技能

1. 从可信版本取得 `skills/ai-team/`，以 `ai-team` 为目录名安装或链接到宿主支持的位置。若只在本仓库使用，也可明确让会话读取 `skills/ai-team/SKILL.md`。
2. 在新会话确认入口可见，并尝试上面的只读方案请求。确认能读到所需参考文件、没有发起外部请求，也没有写入项目。
3. 实现、浏览器验收、CI 或独立审查按需使用相应工具。缺少工具时写明实际验证边界。离线静态检查见 [checks/README.md](checks/README.md)。

### 已安装全局项目入口

若全局 `ai-team-dispatch` 是指向本仓库的链接，编辑入口文件会直接改变链接读取到的内容。通过链接使用本地模式时，先解析链接指向的真实目录，再定位其同级的 `ai-team/`。若仅复制了单个派发目录，需让宿主能找到核心技能，或明确指定可信的核心目录。无须在同一宿主重复注册两个入口。

### 可选的 Orca 集成

仅在需要持久化 Neon 与真实跨会话协作时配置此项。使用现有获准的宿主和模型。项目按实际需求配置 Git、远端服务、CI 和部署工具。不要把某台机器的账号、付费偏好或参数表写入通用技能。本地直接使用和 Neon 调度均先核对生效的禁用项和阶段审批。策略 B 仅适用于已采用该策略的环境。复制模板不会向新安装授予任何模型权限。

1. **核对来源与现场**。确认目标 Bot、活动任务、已审查版本和安装位置。既有安装先备份核心技能、派发入口、SOUL 及链接元数据到所有技能扫描目录之外，逐文件核对 SHA-256。批量替换和生效配置变更事先取得授权。
2. **安装核心与模板**。将同一审查版本的 `skills/ai-team/` 单向同步到 `<neon-bot-home>/skills/ai-team/`。新 Bot 可按授权采用 `bots/neon/SOUL.md`。现有 Bot 先核对本机政策和差异，不直接覆盖个性化要求。保留 `MEMORY.md`、`bot.json`、`AGENTS.md` 和工具的全局设置，不编辑自动生成的 `.agents/skills` 或 `.claude/skills`。
3. **按需链接项目入口**。Windows 可参考下方示例。macOS 和 Linux 可在目标不存在时，用目录符号链接指向同一配置源的 `skills/ai-team-dispatch/`。保留现有 CC Switch 管理方式。
4. **分别验证**。核对源与目标的原始文件 SHA-256，另在新会话核验实际加载的技能及 SOUL。静态文件一致只证明文件和路径正确。检查应用、版本、权限与真实回执后，才能声称已完成跨会话调度、外部审查或部署。

### 历史记录

历史回退基线为 `v1.5.2`，`v1.7.0` 已废弃。可用 `git show fa2f74e611bc0f1a2981e05a6448a5ef1b708ffc:README.md` 查看本次调整前的模型探针、安装和运行记录。历史环境的验证和授权不自动适用于当前机器。以下链接操作仅用于可选的项目入口。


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

2. **核验新会话加载**。按实际安装方式确认 `ai-team-dispatch` 可见。用只读本地请求确认能解析核心技能。仅在需要且获授权时，另用一次真实交接验证 Neon 回传。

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
