# ADR-0016：v1.0 发布溯源——tag/Release 缺失的处理与分发物绑定

| 项目 | 内容 |
|---|---|
| 状态 | **Proposed**（草案，等待用户批准；未实施） |
| 日期 | 2026-11-22 |
| 决策者 | 项目所有者（用户） |
| 相关阶段 | v1.1.1（审计提出）/ v1.1.2 及之后 |
| 影响范围 | Git tag、GitHub Release、`release/`、`release-desktop/`、`docs/release-process.md`、`docs/reports/v1.0-acceptance-report.md` 措辞、`docs/user-guide/github-action.md`、`docs/user-guide/install.md`、README |

## 背景

v1.1.1 审计（`docs/reports/v1.1.1-baseline-audit.md` §2、§11、§14 C-01）发现：

- 仓库 `axin0X/CryptaLoom` **没有任何 tag**（本地与远端），**没有任何 GitHub Release**；
- `release.yml` **从未运行**（`gh run list --workflow=release.yml` 返回空）；
- 但 `release/` 与 `release-desktop/` 目录里存在 `1.0.0` 的 wheel、安装脚本、Windows NSIS 安装包，且 `SHA256SUMS` 与文件内容**一致**（审计已逐条校验通过）；
- 这两个目录都在 `.gitignore` 内，不受版本控制；wheel 内条目的时间戳被归一化为 `2020-02-02`（可复现构建），因此**无法**从产物反推构建时点或对应 commit。

而 `docs/release-process.md` 定义的发布流程要求：先提交 `release: v1.0.0`，再 `git tag -a v1.0.0` + push，由 `release.yml` 校验 `tag == "v" + __version__`。该流程**没有被执行**。

连带后果已记录在审计中：

- **H-03**：`docs/user-guide/github-action.md` 与 `docs/release-process.md` 让用户写 `uses: axin0X/CryptaLoom@v1.0.0`，而该 ref 不存在；
- 外部任何“从 Release 下载并核对 SHA256SUMS”的路径都不成立（没有 Release 页面）；
- v1.1.2 的品牌迁移缺少“旧版本”的权威锚点：无法说“从 v1.0.0 升级到 CryptaLoom”，因为 v1.0.0 在 Git 里不存在。

约束（来自任务书 §0.2/§0.7）：

- Agent **不得**未经授权提交、推送、创建/删除 tag、创建 Release、修改 remote 或仓库权限；
- 历史记录不得伪造：不能把今天的构建“补签”成当时的发布。

## 备选方案

| 方案 | 做法 | 优点 | 缺点 |
|---|---|---|---|
| **A. 补建发布点** | 在**当前 HEAD**（或用户指定的 commit）打 annotated tag `v1.0.0`，走 `release.yml` 产出 Release 与校验和 | 立即获得可引用、可下载、可回溯的 v1.0 基线；Action 文档中的 `@v1.0.0` 生效；v1.1.2 的“旧版升级测试”有明确来源 | 该 tag 指向的产物是**今天重建**的，而非“当时那份”；必须如实标注“重建于 2026-11-22”，不能声称是原始发布物 |
| **B. 明确声明“未发布内部基线”** | 不建 tag；在 README / v1.0 报告 / 安装文档把 v1.0 描述为“内部基线，未对外发布”；Action 文档改为“仅支持同仓库 `uses: ./`” | 完全诚实；零伪造风险；不引入新的发布状态 | 无外部可下载产物；Action 无法被外部引用；品牌迁移的“兼容旧用户”叙事只能是“兼容旧数据/旧配置”，无法兼容“旧下载” |
| **C. 只在 `v1.1.3+` 首次正式发布** | 接受 v1.0 无发布点，把第一个正式 Release 放在品牌迁移之后（如 `v1.1.4`） | 减少一次“重建历史”的复杂度 | 在 v1.1.2 的升级测试中，仍需自行构造“旧版安装/旧数据库”样本（可从当前 `release/` 目录取，但缺 tag 背书） |

## 决策

**提议由用户二选一：A（补建发布点，并显式标注“重建”）或 B（明确声明未发布内部基线）。** Agent 不自行执行任何一个。

推荐顺序：

1. **若项目即将对外（公开仓库/发布 Action）→ 选 A**。理由：没有可引用 ref 的 Action 等于不可用；`v1.0.0` 是后续所有兼容叙事的根。
2. **若短期仍为内部开发 → 选 B**，并在 v1.1.2 前把文档里所有 `@v1.0.0` 的示例改成“同仓库 `uses: ./`”或保留但注明“待发布”。
3. **不选“默默保留现状”**：现状是“文档说有发布、Git 里没有发布”，这会让后续所有版本对比失去基线，也让审计结论自相矛盾。

无论 A 还是 B，**必须**同步以下三件事：

- 在 `docs/reports/v1.0-acceptance-report.md` 顶部加一行“发布状态”事实说明（当前该文件称 v1.0 为“稳定版与可分发版本”，与无 tag 冲突）；
- 在 `docs/release-process.md` §2 增加“若跳过 tag 步骤，必须在报告中声明为内部基线”的规则；
- 在 `docs/user-guide/github-action.md` 的 `uses:` 示例旁注明 ref 的可用条件。

## 后果

### 正面（方案 A）

- 获得唯一的版本锚点：`v1.0.0` → commit → 产物 → SHA256；
- 外部用户可下载并校验；Action 可被引用（前提是仓库可见性也解决）；
- v1.1.2 的“旧版数据/安装升级测试”有明确输入。

### 负面 / 代价（方案 A）

- tag 指向的是重建产物，**不是** 2026-11-22 之前那份本地 `release/` 目录里的文件（后者哈希虽已记录，但无构建溯源）；
- 一旦公开 Release，之前所有“未发布”的内部实验记录都会暴露在版本叙事里；
- 需要一次性授权：创建 tag、推送、触发 release workflow。

### 正面（方案 B）

- 零伪造；审计与文档完全一致；
- 不需要任何远端写操作。

### 负面 / 代价（方案 B）

- Action 的外部可用性在 v1.1.x 期间持续为“否”；
- 品牌迁移的验收标准“从旧品牌 v1.0 安装/数据升级”只能覆盖**数据/配置**，不能覆盖“安装包升级”；
- 未来首次正式发布时，需要一次“首个 Release 之前”的额外说明。

### 需要后续处理

- [ ] 用户决定 A 或 B（本 ADR 状态改为 Accepted 后实施）
- [ ] 若 A：确认目标 commit（建议 `3e2510f` 或专为发布准备的提交）、tag 消息、是否同时创建 Release
- [ ] 若 A：`release.yml` 的 `release_notes.py --version 1.0.0` 硬编码需改为从 tag 推导（当前写死 `1.0.0`，见审计 §7.3）
- [ ] 若 B：改写 README、v1.0 报告、`docs/user-guide/install.md`、`docs/user-guide/github-action.md` 的发布措辞
- [ ] 两种方案都要：把 `release/`、`release-desktop/` 的产物哈希写入 `docs/reports/v1.1.1-baseline-manifest.json`（已完成）作为“本地存在过的证据”

## 验证方式

- 方案 A：`git tag -l v1.0.0` 与 `git ls-remote --tags origin` 均有值；`gh release view v1.0.0` 返回资产列表；下载资产后 `SHA256SUMS` 校验通过；`uses: axin0X/CryptaLoom@v1.0.0` 在测试仓库中真实跑通（前提：仓库可被该测试仓库访问）。
- 方案 B：`rg '@v1\.0\.0' docs README.md` 的每一处都有“未发布/仅同仓库”注释；v1.0 报告顶部有发布状态说明。

## 参考

- `docs/reports/v1.1.1-baseline-audit.md` §2、§11、§14（C-01、H-03）
- `docs/reports/v1.1.1-baseline-manifest.json` → `artifacts.release_provenance`
- `docs/release-process.md` §2、§4、§6
- `docs/reports/v1.0-acceptance-report.md` §1、§9
- `docs/PROJECT_PLAN_V2.md` §0.7（禁止未经授权创建 tag/Release）
