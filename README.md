# ai-team

可跨项目复用的 AI 软件开发团队配置仓库，独立于具体业务项目仓库与 Orca 内部运行时数据维护。

## 设计原则

- **最小必要实现**：仅保留跨项目通用的团队角色、协作流、审查、权限、恢复与持久化规范，避免冗余模板。
- **复用 Orca 原生能力**：不自行实现 Orca 已提供的调度、收件箱、Worktree 与会话管理，也不在文档中硬编码复制大量 CLI 参数；实际命令以当前版本 Orca 原生 `orchestration` 与 `orca-cli` Skills 为准。
- **能力边界透明**：明确区分已验证能力与待接入能力，不编造未验证的模型 ID 或服务状态，不模拟外部审查成功。
- **跨项目解耦**：不包含任何特定业务项目的路径、分支名或历史 Run/Task/Dispatch ID。

## 团队架构与能力状态

Neon 为唯一持久化主控 Bot，其他成员按需通过 Orca 原生 Orchestration 启动，任务完成后允许自动释放。不接入 DeepSeek，不单独创建 Astra Worker，不引入新模型供应商或额外付费订阅。

| 角色 | 运行形态 | Agent / 模型 / 推理强度 | 核心职责 | 当前状态 |
| --- | --- | --- | --- | --- |
| **Neon** | 持久化主控 Bot | Antigravity / `gemini-4-neon`（以实际模型目录为准） / `high` | 唯一项目协调者、需求规划（规划与执行分离）、架构设计、前端开发及 UI/UX 实现、任务调度、审查决策、最终验收、合并后按授权更新本地/部署/清理、知识维护 | 核心协调、事件/Deadline 唤醒与零 `Needs you` 自动交付已验证；前端协同与合并后收尾待实测 |
| **Sol** | 按需 Worker | Codex / `gpt-6.2-sol` / 默认 `medium`（按复杂度调整） | 核心代码开发、复杂业务逻辑、单元测试、按审查与 Ops CI 分析修复缺陷（支持上下文复用） | 已验证 |
| **GitHub Codex Code Review** | 外部 PR 技术审查 | 现有 ChatGPT Plus 支持的 GitHub Codex Code Review（不单设 Astra Worker） | 技术正确性、代码实现与质量、业务逻辑与潜在 Bug、需求完成度、安全/数据一致性/回归风险审查（实际额度以官方说明与实测为准） | 有发现与 Clean Pass 返回解析及误报处置均已实测验证 |
| **Hydrogen** | 按需只读 Worker | Antigravity / `gemini-4-hydrogen` / `medium` | 工程合理性只读审查（过度防御/实现/权限、冗杂设计、不必要抽象与复杂度、易用性与最小必要实现），与技术审查互补并按需复核误报 | 已验证 |
| **Ops** | 按需独立 Worker | Antigravity / `gemini-4-hydrogen` / `medium`（与 Hydrogen 审查独立会话；确定性检查优先 Actions/`gh`/Orca） | PR/CI 状态获取、CI 失败日志分析上报、负向拦截、6 项全门禁核验（含软门禁说明）与 `--match-head-commit` 授权安全合并（禁用 `--admin`） | 已实测验证 |

## 目录结构

```text
ai-team/
├── README.md                              # 仓库说明、能力状态与安装兼容指引（本文件）
├── bots/
│   └── neon/
│       └── SOUL.md                        # Neon 主控 Bot 的可复用 SOUL 模板
└── skills/
    ├── ai-team/
    │   ├── SKILL.md                       # Neon Bot 专属团队协作规范入口（按需加载下述参考文档）
    │   └── references/
    │       ├── roles.md                   # 角色分工、模型基线与能力验证状态
    │       ├── workflow.md                # 规划门禁、L1–L4、双轨交付、前后端协同与跨会话协议
    │       ├── review.md                  # 技术/工程互补审查、反推定通过、合并门禁与复审上限
    │       ├── permissions.md             # 规划只读门禁、常规权限、高风险红线与副作用幂等
    │       ├── recovery.md                # 异常处理、未知状态边界、外部事件防重与熔断机制
    │       └── persistence.md             # 五层知识与状态持久化边界规范
    └── ai-team-dispatch/
        └── SKILL.md                       # 普通项目智能体调用 Neon 的跨项目统一入口
```

## 启用与同步方式（按需手动执行）

本仓库仅作为团队配置的权威版本源，不会自动修改运行中的 Bot 或全局配置：

- **Neon Bot 角色配置**：经用户审阅确认后，可将 `bots/neon/SOUL.md` 同步至对应 Bot 主目录的 `SOUL.md`。
- **Neon Bot 专属 Skill（`ai-team`）**：按照 Orca Bot 规范，仅安装到目标 Neon Bot 主目录下的 `skills/ai-team/`（而非全局目录），由 Orca 在新会话启动时自动为该 Bot 链接。
- **跨项目全局调用入口（`ai-team-dispatch`）**：供普通项目聊天中的 Codex、Antigravity 等智能体调用 Neon，不复制 `ai-team` 的内部调度规则。仅安装 `ai-team-dispatch` 至全局，两个客户端共用本仓库 `skills/ai-team-dispatch/` 作为唯一版本化配置源，避免多份副本漂移；**CC Switch 原有 Skill 管理方式、目录及链接保持不变**，不将 `ai-team-dispatch` 拷贝进 CC Switch 目录。

### Windows 环境下 `ai-team-dispatch` 安装与兼容性说明

#### 实测兼容性结论（特定环境与版本）

在 **Windows 10 22H2 + Orca 1.4.297 + Antigravity CLI 1.5.26** 环境下实测结果如下（仅代表该版本与环境下的实测行为，不作为所有 Antigravity 版本的普遍限制）：

- **Codex**：使用目录联接（`Junction`）指向本仓库 `skills/ai-team-dispatch`，新会话可正常发现并加载。
- **Antigravity**：使用 `Junction` 时，即使 `SKILL.md` 可正常读取且 SHA-256 与配置源一致，Antigravity 新会话仍无法发现该 Skill；更换为目录符号链接（`SymbolicLink`）后，新会话可正常发现并加载。

基于上述实测结果，Windows 推荐采用**单一 Git 配置源 + 客户端差异化链接**：

- **Codex**：`Junction`（`%USERPROFILE%\.codex\skills\ai-team-dispatch`）
- **Antigravity**：`SymbolicLink`（`%USERPROFILE%\.gemini\config\skills\ai-team-dispatch`；创建目录符号链接可能需要**管理员权限**或已开启 **Windows 开发者模式**）

#### PowerShell 安装命令

先将 `$RepoRoot` 替换为本机 `ai-team` 仓库路径后执行（命令包含目标冲突检查，不覆盖已有文件）：

```powershell
$RepoRoot    = '<path-to-ai-team>'
$DispatchSrc = Join-Path $RepoRoot 'skills\ai-team-dispatch'
$CodexLink   = Join-Path $env:USERPROFILE '.codex\skills\ai-team-dispatch'
$AgyLink     = Join-Path $env:USERPROFILE '.gemini\config\skills\ai-team-dispatch'

if (-not (Test-Path -LiteralPath $DispatchSrc)) { throw "未找到配置源: $DispatchSrc" }
if (Test-Path -LiteralPath $CodexLink) { throw "目标已存在，已中止: $CodexLink" }
if (Test-Path -LiteralPath $AgyLink)   { throw "目标已存在，已中止: $AgyLink" }

# Codex：创建 Junction（通常无需管理员权限）
cmd /c mklink /J "$CodexLink" "$DispatchSrc"

# Antigravity：创建 SymbolicLink（需管理员权限或已开启 Windows 开发者模式）
cmd /c mklink /D "$AgyLink" "$DispatchSrc"
```

#### 从 Junction 安全迁移至 SymbolicLink（Antigravity）

若 Antigravity 入口此前已按 `Junction` 创建，请按以下步骤安全迁移。**严禁**对联接点执行 `rmdir /s` 或 `Remove-Item -Recurse`，否则可能误删配置源目录内文件：

```powershell
$RepoRoot    = '<path-to-ai-team>'
$DispatchSrc = Join-Path $RepoRoot 'skills\ai-team-dispatch'
$AgyLink     = Join-Path $env:USERPROFILE '.gemini\config\skills\ai-team-dispatch'

# 1. 确认现有路径确为 Junction（避免误删真实目录）
$item = Get-Item -LiteralPath $AgyLink
if ($item.LinkType -ne 'Junction') { throw "当前并非 Junction（LinkType=$($item.LinkType)），已中止迁移" }

# 2. 仅移除联接点本身（不触碰配置源）
cmd /c rmdir "$AgyLink"

# 3. 确认配置源完好后重建为 SymbolicLink
if (-not (Test-Path -LiteralPath (Join-Path $DispatchSrc 'SKILL.md'))) { throw "配置源异常，请立即检查" }
cmd /c mklink /D "$AgyLink" "$DispatchSrc"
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
