# ADR-0019：恢复 Electron 桌面壳的本地构建与运行（托管打包发布维持暂停）

| 项目 | 内容 |
|---|---|
| 状态 | Accepted（2026-11-24 用户指示恢复桌面壳；同日明确托管 CI/Release 打包发布继续暂停） |
| 日期 | 2026-11-24 |
| 决策者 | 项目所有者（用户） |
| 相关阶段 | v1.2.0（桌面壳本地能力恢复） |
| 影响范围 | `apps/desktop/*`、`docs/architecture/distribution.md`、`docs/compatibility.md`、`docs/security-boundaries.md`、`docs/user-guide/install.md`、`docs/release-process.md`、`README.md`、`README.en.md`、`CONTRIBUTING.md`、`CHANGELOG.md` |

## 背景

v1.1.1 按用户授权暂停了新桌面包的**发布**（ADR-0015），v1.2.0 将 Electron 从 EOL 的 22.3.27 升级到受支持的 **45.4.1**（Chromium 156 / Node 24，上游支持至 2027-04-27）后，暂停的唯一理由变成**安装包未签名**（ADR-0017）。暂停期间的配置是：

- `release.yml` 的 `desktop` job 以 `if: ${{ false }}` 关闭并改名 `(PAUSED)`，`publish.needs` 不含 `desktop`；
- `ci.yml` 的 `desktop` job 只做 `node --check` 与 `electron --version` 解析，不构建安装包、不上传 artifact；
- 桌面壳源码与薄壳行为（同源加载、无 Node 渲染器、导航锁、CSP、单实例、只清理自启进程）始终完好。

2026-11-24 用户先指示“恢复当前项目的桌面壳”，随后明确边界：**CI/Release 的打包与发布暂停，CI 额度已用尽，也不提交新的 Release**。因此本次恢复的对象是**本地桌面能力**（运行、演示、按需本地构建），而不是托管打包发布链。

## 决策

1. **桌面壳恢复为可用的本地能力**：`npm ci` 后用 `npm run start --workspace cryptaloom-desktop` 启动；壳按既有顺序查找 CLI（`CRYPTALOOM_BIN` → 平台 venv → `PATH`），启动 `cryptaloom serve --port 8765`，健康检查通过后加载回环 Web UI，退出只终止自己启动的进程。
2. **本地打包保留但仅限自用/演示**：`npm run dist:win|dist:linux --workspace cryptaloom-desktop` 可产出 NSIS/AppImage/deb，写入 `release-desktop/`（已 gitignore）。这些产物**不作为发布物**，不进入版本控制，也不承诺安装矩阵。
3. **托管 CI 维持暂停**：`ci.yml` 的 `desktop` job 保持只做源码语法检查与 `electron --version` 解析，不恢复安装包构建、产物断言或 artifact 上传。恢复托管构建需要用户明确指令，并受 CI 额度约束。
4. **Release 维持暂停**：`release.yml` 的 `desktop` job 保持 `if: false` 与 `(PAUSED)` 命名，`publish.needs` 只含 `python-dist`；不创建 tag、不提交新 Release，现有 v1.1.0 Release 保持不变。
5. **unsigned 披露保留**：任何本地构建产物均为 unsigned，不得在文档或 UI 中暗示已签名；若将来发布，`SHA256SUMS` 只能描述完整性。
6. **不改安装身份**：`appId`（`io.cryptaloom.desktop`）、`productName`、安装目录、快捷方式与卸载项保持不变。

## 备选方案

| 方案 | 结果 | 未采用原因 |
|---|---|---|
| A. 恢复 CI 打包 + Release 发布（含桌面包） | 完整分发链 | 用户明确要求 CI/Release 暂停、额度用尽、不提交新 Release |
| B. 恢复 CI 构建但只在 CI 留 artifact | 分发面小 | 仍消耗 CI 额度，且无发布意义 |
| **C. 恢复本地运行与本地打包，托管链维持暂停（采用）** | 桌面壳可用、可演示，不触发计费与发布 | 本地打包能力完整，托管侧保持零消耗 |
| D. 继续完全冻结桌面壳 | 零风险 | 用户要求恢复桌面壳，且运行不依赖托管资源 |

## 后果

### 正面

- 桌面端恢复可用：窗口、后端自启、健康检查、退出清理均可实机演示；
- 本地能产出可安装的 NSIS/AppImage/deb，用于自用与演示；
- 托管 CI 与 Release 零新增消耗，不产生新 Release，也不扩散 unsigned 安装包；
- 安装身份未变，历史 1.0.0 安装可平滑升级到本地 1.2.0 包。

### 负面 / 代价

- 没有托管构建证据：桌面打包只在本地验证，CI 不含安装包构建；
- 无发布渠道：外部用户拿不到 1.2.0 桌面包，只能从源码自建；
- unsigned 风险仍在（SmartScreen 提示未知发布者）；
- Linux 包仍受 glibc 下限约束（Ubuntu 22.04+/Debian 12+），Windows 仅 10/11 x64。

### 需要后续处理

- [ ] 托管 CI 恢复后，再决定是否恢复 desktop 打包 job（需用户明确指令）
- [ ] 评估代码签名证书与密钥管理（独立 ADR）
- [ ] 桌面端安装 → 启动 → 卸载矩阵在 Windows 10/11 与 Ubuntu LTS 上留档（按需，不强绑 CI）
- [ ] 发布桌面包时补 `SHA256SUMS` 与 unsigned 披露

## 验证方式

- `yaml.safe_load` 解析两个 workflow：`ci.jobs.desktop` 仍只有 Checkout / Set up Node.js / npm ci / Check desktop shell sources；`release.jobs.desktop.if == '${{ false }}'`、名称含 `(PAUSED)`、`publish.needs == ['python-dist']`。
- 本地 `npm run dist:win --workspace cryptaloom-desktop` 产出 `release-desktop/CryptaLoom-1.2.0-win-x64.exe`。
- 本地 `CRYPTALOOM_BIN=.venv/Scripts/cryptaloom.exe npm run start --workspace cryptaloom-desktop` 实机启动：窗口标题 CryptaLoom、`/api/health` 200、首页加载、关闭后后端进程退出。
- 事件记录：不创建 tag、不触发 release workflow、不推送 `release-desktop/` 产物。

## 参考

- ADR-0013（Electron 薄壳技术形态，仍然有效）
- ADR-0015（发布暂停决定与历史验证记录）
- ADR-0017（Electron 45.4.1 运行时基线）
- ADR-0014（wheel 内嵌 Web、per-user 安装、unsigned + SHA256）
- `.github/workflows/ci.yml`、`.github/workflows/release.yml`
