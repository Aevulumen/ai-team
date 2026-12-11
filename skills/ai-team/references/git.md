# 阶段性 Git 提交、提交信息规范与多合并策略适配

本规范为团队跨项目统一的 Git 阶段性提交、Commit Message 生成及多合并策略适配基准；若目标业务项目自身规范更严格，以项目规范优先。

## 一、阶段性原子提交原则

1. **按独立价值划分阶段**：在需求规划与任务拆分阶段，将中大型功能划分为具有独立业务或工程价值的阶段（如核心模块与单测、界面实现与集成测试、文档与部署规范）。
2. **阶段测试门禁后自动提交**：每个适合独立提交的阶段完成后，先执行该阶段必要测试与工作区核验，确认全部通过后即自动生成对应 Git Commit，不将大型改动全部堆积到最后一次提交，也不要求用户手动逐次提交。
3. **禁止机械拆分**：简单修改、极小修复或单一不可拆改动允许单次提交，不为了凑提交数量人为拆碎。
4. **严格隔离脏区与敏感产物**：提交前核验 `git status` 与实际 diff，严禁提交用户无关修改、密钥/凭据、临时日志或构建缓存。
5. **显式传递至实际开发 Worker**：Neon 派发开发或修复 Worker（如 Venus、Vulcan 或其他开发模型）时，必须在自包含 Spec 中写清阶段拆分计划、每阶段验收条件及本规范的 Commit Message 格式要求，不能只约束 Neon 自身。
6. **避免按每次阶段提交触发 PR 外部审查**：在完整 PR 交付轨中，阶段性提交用于保持历史清晰；外部技术审查（如 `@codex review`）默认由 Neon 在完整功能阶段就绪及有效问题修复后的必要时机触发，不逐个阶段提交重复触发；若目标仓库已开启 Automatic Review，须先只读核验自动审查状态避免重复请求。

## 二、Git Commit Message 权威规范

### 1. 提交格式

遵循 Conventional Commits 规范：

```text
<type>(<scope>): <emoji> <subject>

[body]

[footer]
```

Scope、Body 和 Footer 根据实际变更情况填写。

### 2. Type 与 Emoji

| Type | Emoji | 说明 |
| --- | --- | --- |
| `feat` | ✨ | 新增功能 |
| `fix` | 🐛 | 缺陷修复 |
| `refactor` | 🔧 | 代码重构，不改变既有行为 |
| `perf` | ⚡ | 性能优化 |
| `style` | 🎨 | 代码格式调整，不改变逻辑 |
| `docs` | 📝 | 文档更新 |
| `test` | ✅ | 测试新增或调整 |
| `build` | 📦 | 构建系统及依赖变更 |
| `chore` | 🚧 | 工程维护及其他配置调整 |
| `ci` | 👷 | CI/CD 配置变更 |
| `revert` | ⏪ | 回滚提交 |

Type 应准确反映核心变更性质，Emoji 必须与 Type 对应。

### 3. Scope 规范

- 根据实际变更提取模块、组件或功能名称。
- 使用小驼峰命名（`camelCase`），首字母小写，不包含空格。
- 优先使用项目已有的模块命名。
- 跨模块变更时，使用能够概括主要影响范围的名称。
- 无明确作用域时允许省略，不强行构造。
- 不使用分支名称或无明确语义的名称作为默认作用域。

### 4. Subject 规范

- 使用中文，准确概括核心变更。
- 优先描述变更目的与结果，其次描述实现细节。
- 使用新增、修复、优化、重构、移除等明确动词。
- 控制在 50 个字符以内，不以句号结尾。
- 避免重复描述 Type 已表达的含义及无实际意义的描述。

### 5. Body 规范

简单变更无需正文；复杂变更或包含多项关键修改时，应补充正文。

- 标题与正文之间保留一个空行。
- 使用中文，按序号列出关键变更。
- 必要时说明变更原因、影响范围及行为变化。
- 合并重复或关联内容，不逐一罗列文件及次要实现细节。
- 不重复标题已经完整表达的信息。

### 6. Footer 规范

- 存在破坏性变更时，使用 `!` 标记提交类型，并通过 `BREAKING CHANGE:` 说明具体影响及迁移方式。
- 存在明确关联的 Issue 时，使用 `Closes #编号` 或 `Refs #编号`。
- 不虚构 Issue 编号、破坏性变更或其他关联信息。

### 7. 生成原则

- 基于实际 Git Diff 生成提交信息，不推测或虚构变更。
- 优先分析暂存区；暂存区为空时，分析当前工作区变更。
- 自动识别核心变更性质、影响范围及主要目标。
- 遵循原子提交原则，每次提交聚焦一个独立目标。
- 多项关联修改应合理归纳，不遗漏关键变更。
- 不将附带的格式调整、变量重命名等次要修改作为主要提交内容。
- 不受固定项目名称、业务场景、编程语言或技术框架限制。
- 保持提交历史简洁、准确、可读、可追溯，并兼容 Changelog 生成。
- 仅输出可直接用于 Git Commit 的最终提交信息，不输出分析过程、额外解释或 Markdown 代码块。
- 无实际变更时，不生成虚假提交信息。

### 8. 输出示例

简单变更：

```text
fix(auth): 🐛 修复身份验证失效问题
```

复杂变更：

```text
refactor(core): 🔧 重构核心处理流程

1. 统一公共逻辑处理方式
2. 移除冗余实现
3. 完善异常处理机制
```

破坏性变更：

```text
refactor(api)!: 🔧 重构公共接口

BREAKING CHANGE: 移除旧版接口，调用方需迁移至新版接口
```

## 三、多合并策略与门禁/审查/清理适配

需要保留完整阶段性提交历史时，优先按目标项目规范与仓库实际允许的合并方式选用非 Squash 策略（**Merge Commit**、**Fast-forward** 或 **Rebase Merge**）。严禁擅自修改 GitHub 仓库的允许合并方式、Branch Protection 或 Rulesets。

| 合并方式 | 适用场景 | 合并命令与 Atlas 门禁适配 | 审查与 CI 版本绑定 | 本地 / 远程分支清理适配 |
| --- | --- | --- | --- | --- |
| **Fast-forward** | 无 PR 受控本地合入或线性快进 | 仅本地受控 `git merge --ff-only`，先核验祖先与洁净度 | 绑定最终交付分支 Head SHA | 遵循 `workflow.md` 普通合并本地清理完整门禁（锁定源 OID、非符号引用、排除并发后核验祖先再 `git branch -d` 或 `--no-deref` 原子删 ref 并清配置）；非 PR 远端分支遵循 `workflow.md` 远端防竞态完整门禁 |
| **Merge Commit** | 需保留完整阶段提交历史且仓库允许 Merge Commit | 全部 6 门禁不变，并核验仓库允许 Merge Commit（`gh repo view --json mergeCommitAllowed,deleteBranchOnMerge` 或 REST `allow_merge_commit`/`delete_branch_on_merge`）及项目约定；使用 `gh pr merge --match-head-commit <SHA> --merge` | 绑定 PR 最新 `headRefOid`（覆盖全部阶段提交） | 遵循 `workflow.md` 普通合并本地清理完整门禁（锁定源 OID、非符号引用、排除并发后核验祖先再 `git branch -d` 或 `--no-deref` 原子删 ref 并清配置）；远程分支遵循 `workflow.md` 远端防竞态完整门禁（隔离临时仓库已实测） |
| **Rebase Merge** | 需保留阶段提交历史且要求线性历史 | 全部 6 门禁不变，并核验仓库允许 Rebase Merge（`gh repo view --json rebaseMergeAllowed,deleteBranchOnMerge` 或 REST `allow_rebase_merge`/`delete_branch_on_merge`）及项目约定；使用 `gh pr merge --match-head-commit <SHA> --rebase` | 绑定 PR 最新 `headRefOid`；合并后目标分支产生重写后的新 SHA | **SHA 已重写、原分支非目标祖先，`git branch -d` 通常会拒绝（且受 upstream/HEAD 影响）** → 纳入与 Squash 相同的 **10 门禁受控删除**（排除活跃写入并拒绝符号引用后优先使用带已核验旧 OID 的 `git update-ref --no-deref -d refs/heads/<branch> <verified-sha>` 并清理 `branch.<name>` 配置，或受控 `git branch -D`），内容核验须同时确认目标分支实际提交与当前目标树保留交付效果，并以 `git cherry <target> <branch>` 零 `+` 作为辅助校验（防仅靠历史补丁等价忽略后续 revert；隔离临时仓库已完成正负向实测）；远程用 `--force-with-lease` |
| **Squash Merge** | 项目要求单 PR 压缩为单提交、无需保留中间阶段记录 | 全部 6 门禁不变，并核验仓库允许 Squash Merge（`gh repo view --json squashMergeAllowed,deleteBranchOnMerge` 或 REST `allow_squash_merge`/`delete_branch_on_merge`）+ `gh pr merge --match-head-commit <SHA> --squash` | 绑定 PR 最新 `headRefOid` | 沿用 10 门禁受控删除（排除活跃写入并拒绝符号引用后优先 `--no-deref` 原子旧 OID 删除并清理 `branch.<name>` 配置，或受控 `git branch -D`，核验 Merge Commit 与分支及当前目标树内容一致）及远程 `--force-with-lease`（已实测） |
