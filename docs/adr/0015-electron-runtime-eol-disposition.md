# ADR-0015：Electron 运行时已 EOL 的处置（升级 / 保持可选 / 移除桌面壳）

> **2026-11-24 更新：** 本 ADR 的“暂停新桌面包发布”决定被 [ADR-0019](0019-desktop-shell-local-restored.md) **部分调整**：桌面壳的本地运行与本地打包已恢复，但托管 CI/Release 的打包与发布**继续暂停**（CI 额度用尽、安装包 unsigned、不提交新 Release）。本 ADR 中“打包仍暂停”表述对托管发布仍然成立，作为历史记录保留。

> **2026-11-22 更新：** 中期方向 A（升级）已由 [ADR-0017](0017-runtime-baseline-2026-11.md) 部分实施——Electron 从 22.3.27 升到受支持的 **45.4.1**；按用户决定，桌面安装包**继续暂停发布**（原因从 EOL 变为 unsigned）。本 ADR 中“中期方向待定”的表述已过时，历史决策与验证记录保留。

| 项目 | 内容 |
|---|---|
| 状态 | **Accepted（部分）**（2026-11-22 用户批准“暂停新桌面包发布 + 取消 CI 版本硬断言”；同日按 ADR-0017 升级到 Electron 45.4.1，打包仍暂停） |
| 日期 | 2026-11-22 |
| 决策者 | 项目所有者（用户） |
| 相关阶段 | v1.1.1（审计提出并已实施即时处置）/ v1.1.2 及之后（中期方向） |
| 影响范围 | `apps/desktop/*`、`.github/workflows/ci.yml`（desktop job）、`.github/workflows/release.yml`（desktop/publish job）、`docs/architecture/distribution.md`、`docs/compatibility.md`、`docs/security-boundaries.md`、`docs/user-guide/install.md`、`docs/release-process.md`、`CONTRIBUTING.md`、`CHANGELOG.md`、安装/升级路径 |

## 背景

v1.0 的桌面壳使用 **Electron 22.3.27**，并且是**精确固定**的：`apps/desktop/package.json` 写死 `"electron": "22.3.27"`，`package-lock.json` 解析到同一版本，`ci.yml` 的 desktop job 用一个硬断言阻止任何改动（`if (p.devDependencies.electron !== '22.3.27') throw ...`）。

v1.1.1 审计（`docs/reports/v1.1.1-baseline-audit.md` §10）独立确认：

- 22.3.27 是 22.x 的**最后一个补丁**，发布于 2023-10-10，发布说明明写 "Electron 22.x.y has reached end-of-support"；
- 内嵌 **Chromium 108.0.5359.215** 与 **Node 16.17.1**，二者均早已停止安全维护；
- 安装包 `CryptaLoom-1.0.0-win-x64.exe` 的 Authenticode 状态为 **NotSigned**；`release-desktop/` 没有 `SHA256SUMS`（只有发布流程的 `publish` job 才会生成）；
- 代码注释给出的固定理由是“最后一个支持 Windows 7 SP1 的 major”，但任务书的目标平台是 **Windows 10/11 x64 + Linux x64**，Windows 7 不是目标平台；
- 渲染器侧加固是合格的（`contextIsolation: true`、`nodeIntegration: false`、`sandbox: true`、CSP、导航锁回环），所以风险集中在**运行时本身**，不是壳的配置。

约束：

- 任务书 §v1.1.1 原本要求 Agent 在审计阶段**不得**自行修改 Release workflow、发布渠道或远端设置，只报告“建议暂停新的桌面包发布”；**2026-11-22 用户明确授权**“暂停新的桌面包发布 + 取消 CI 版本硬断言”后，本 ADR 的即时处置部分才被实施（未打 tag、未创建 Release、未改远端）。
- 桌面壳是**可选交付物**，CLI 与本地 Web 是主路径；桌面壳的处置不应阻塞 v1.1.2 品牌迁移。
- 任何影响既有安装升级身份（appId、安装目录、快捷方式、卸载项）的变更都需要单独 ADR。

## 备选方案

| 方案 | 优点 | 缺点 | Windows/Linux 影响 |
|---|---|---|---|
| **A. 升级到受支持 major（如 Electron 3x+）** | 恢复安全补丁；Chromium/Node 现代化；可用最新 electron-builder 能力 | 放弃 Win7/8/8.1（本就不是目标）；需重跑双平台构建、安装/升级/卸载验证；可能触碰签名与自动更新设计 | Windows 10/11 x64 与 Linux x64 均受益；CI desktop job 的硬断言必须同步改（属配置变更，需授权） |
| **B. 保持桌面壳但降级为“可选、非发布物”（已部分实施）** | 不阻塞主路径；用户仍可自建；品牌迁移只改显示名 | EOL 运行时仍在仓库里；每 push 若不冻结就会产出不安全安装包 | 已在 CI 停用安装包构建与上传，仅保留 `node --check` 与运行时解析；Release 的 `desktop` job 关闭 |
| **C. 移除桌面壳（仅 CLI + 本地 Web）** | 最小攻击面；删掉整条 EOL 供应链；发行物更简单 | 失去双击启动体验；`apps/desktop` 历史代码需归档；文档与兼容矩阵要改 | 两平台一致；Linux 不再需要 AppImage/deb 构建依赖 |

## 决策

**用户已批准“即时处置 + 取消版本锁定”，中期方向（A 升级 / C 移除）仍未定。**

**已实施（2026-11-22，v1.1.1 授权范围内）**：

1. **暂停新的桌面包发布**：`release.yml` 的 `desktop` job 保留全部构建逻辑，但以 `if: ${{ false }}` 关闭并改名标注 `(PAUSED)`；`publish` 的 `needs` 去掉 `desktop`，Release 只含 `python-dist` 产物。
2. **CI 取消 Electron 版本硬断言**：删除 `ci.yml` 中 `electron !== '22.3.27'` 即抛错的检查，改为打印声明的版本（仅诊断）；`desktop` job 只保留 `node --check main.js/preload.js` 与 `npx --no-install electron --version`，删除安装包构建、安装包存在性断言与桌面 artifact 上传。
3. **主路径继续维护**：CLI、本地 Web（`cryptaloom serve`）、wheel/安装脚本的构建与发布不受影响。

**未实施（需要用户另行决策）**：

- 中期升级（方案 A）或移除（方案 C）：见上方“备选方案”，在 v1.2 前决策；
- Electron 升到受支持 major 后的双平台安装/升级/卸载验证矩阵；
- 桌面安装包签名方案（当前已发布包 unsigned）。

**两点说明**：

- `apps/desktop/package.json` 仍声明 `electron: "22.3.27"`（本地自测与将来构建的可解析基线），但**不再由 CI 强制**；任何升级都不需要先改 CI 断言。
- 之所以选“保留但关闭”而不是删除 job：删除等于实施方案 C（移除桌面壳），超出本次授权；关闭是可逆的，重启只需删掉 `if` 行并把 `desktop` 加回 `publish.needs`。

**已排除“保持现状继续发布”**：那等于持续分发无补丁浏览器内核且无发布者身份。方案 B 的 CI 部分已按用户授权实施（见“决策”），中期只需在 A / C 之间选择。

## 后果

### 正面

- 停止扩大 EOL 运行时的分发面（CI 与 Release 都不再产出桌面安装包）；
- 保留一条可回退的路径（`desktop` job 代码完整保留，重启只需删 `if` 行并恢复 `publish.needs`）；
- CI 不再阻断 Electron 升级，安全修复路径被打开；
- CLI 与本地 Web 未受影响。

### 负面 / 代价

- v1.0 的桌面交付物在 v1.1.x 期间冻结，已有 1.0.0 安装包继续可用但不再更新；
- 若选升级，`electron-builder` 目标、NSIS/deb 元数据、安装升级路径都要重新验证；
- 若选移除，`docs/compatibility.md` 的 Win7/旧 Linux 段落需重写。

### 已完成 / 待处理

- [x] 用户批准即时处置（暂停发布 + 取消版本硬断言）→ 2026-11-22
- [x] `release.yml`：`desktop` job 关闭并改名 `(PAUSED)`；`publish.needs` 去掉 `desktop`
- [x] `ci.yml`：删除 Electron 版本硬断言与安装包构建/断言/上传，保留语法与运行时检查
- [x] 文档同步：`docs/release-process.md`、`docs/security-boundaries.md` §6、`docs/compatibility.md`、`docs/architecture/distribution.md`、`docs/user-guide/install.md`、`CONTRIBUTING.md`、`CHANGELOG.md`
- [ ] 中期方向决策（A 升级 / C 移除），建议在 v1.2 前
- [ ] 若选 A：新增“Electron 升级”ADR，列出目标 major、双平台安装/升级/卸载验证矩阵、签名方案（或明确继续 unsigned 并接受 SmartScreen 警告）
- [ ] 为将来重新启用的桌面产物补 `SHA256SUMS`（当前 `release-desktop/` 无校验清单）
- [ ] 品牌迁移（v1.1.2）只改 Electron **显示名**（窗口标题、productName 展示、快捷方式显示文案）；`appId`/安装目录变更须另行 ADR

## 验证方式

- **已实施项**：`python -c "import yaml..."` 解析 `ci.yml`/`release.yml` 确认 `desktop.if == false`、`publish.needs == ['python-dist']`、`ci.yml` desktop 步骤仅剩 Checkout / Set up Node.js / npm ci / 源码检查；下一次 push 后 `gh run view <run> --json jobs` 应显示 desktop job 无安装包步骤、且不再有 `cryptaloom-desktop-*` artifact。
- **发布侧**：`release.yml` 触发后，`gh release view` 的资产应只含 `cryptaloom-*.whl`、`.tar.gz`、`install/`、`SHA256SUMS`，不含 `.exe`/`.AppImage`/`.deb`。
- 升级后（若选 A）：Windows 10/11 与 Ubuntu LTS 上各完成一次“安装 → 启动 → 卸载”，并记录 Electron/Chromium/Node 版本与 `npm audit` 结果。
- 移除后（若选 C）：`apps/desktop` 归档，两个 workflow 删除 desktop job，`docs/compatibility.md` 明确“无桌面壳”。

## 参考

- `docs/reports/v1.1.1-baseline-audit.md` §10、§14（H-01）
- `docs/reports/v1.1.1-baseline-manifest.json` → `electron`
- Electron 22.3.27 发布页：<https://releases.electronjs.org/release/v22.3.27>（"reached end-of-support"；Chromium 108.0.5359.215；Node 16.17.1）
- `docs/security-boundaries.md` §6（现有 EOL 与 unsigned 披露）
- `docs/PROJECT_PLAN_V2.md` §v1.1.1 第 5 条（“若确认当前发布仍使用 EOL 运行时，报告建议暂停新的桌面包发布”）
- ADR-0013（Electron 22 薄壳替代 Tauri，Accepted）
