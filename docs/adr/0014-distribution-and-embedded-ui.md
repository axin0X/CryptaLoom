# ADR-0014：wheel 内嵌 Web、per-user 安装脚本与独立桌面安装包

| 项目 | 内容 |
|---|---|
| 状态 | Accepted |
| 日期 | 2026-11-22 |
| 决策者 | CryptaLoom maintainers |
| 相关阶段 | v1.0 |
| 影响范围 | `hatch_build.py`、`scripts/package.py`、`packaging/windows|linux`、`apps/desktop/package.json`、`.github/workflows/*`、安装文档 |

## 背景

v0.9 之前，Web UI 需要用户自行 `npm run build`；wheel 只含 Python 包，安装后 `serve` 常常只有 API 而没有页面。v1.0 要求 Windows/Linux 的安装、升级、卸载与打包可重复执行，并要求桌面外壳能加载本地 UI。

约束：

- 用户机器不一定有 Node，不能要求安装后再构建前端。
- 不内置 Python 运行时（体积、许可证、补丁责任都不可控）；桌面壳只依赖用户已安装的 CLI。
- 安装必须 per-user，不需要管理员权限；升级不覆盖用户数据；卸载默认保留数据。
- 安装包和脚本必须能在 CI 的隔离 HOME/`LOCALAPPDATA` 中往返测试。
- 发布产物需要统一的 SHA256 清单；v1.0 不做代码签名。
- Windows 与 Linux 的目录习惯不同：Windows `%LOCALAPPDATA%\Programs`，Linux `~/.local/opt` + `~/.local/bin`。

## 备选方案

| 方案 | 优点 | 缺点 | Windows/Linux 影响 |
|---|---|---|---|
| A. 仅 wheel，用户自行构建 Web | 包最小、构建简单 | 安装后无 UI；要求 Node；不可复现 | 两平台都多一步且易错 |
| B. wheel 内嵌 `apps/web/dist` | 一次构建、安装即用；版本与 wheel 绑定 | wheel 变大；构建顺序必须先 Web 后 wheel | 两平台一致 |
| C. 独立 Web 压缩包 + 运行时解压 | wheel 小；可单独更新 UI | 需要额外路径/版本校验；容易出现 UI 与 API 版本错配 | 安装脚本需管理第二个目录 |
| D. 单一 Electron 安装包内置 Python | 用户零依赖 | 复制解释器与依赖供应链；体积大；补丁责任重；与 CLI 分发生态冲突 | Win7 仍受 Python 3.11+ 限制，收益有限 |

## 决策

选择 **B + 独立桌面安装包**：

- `hatch_build.py` 在构建 wheel 时把 `apps/web/dist` 复制到 `cryptaloom/web`；`serve` 优先使用 wheel 内资源，开发态回退到 `apps/web/dist`。
- `scripts/package.py` 负责构建 Web、wheel、复制安装脚本并生成 `SHA256SUMS`；wheel 是 CLI 的唯一 Python 分发物。
- Windows `install.ps1` 在 `%LOCALAPPDATA%\Programs\CryptaLoom` 建 per-user venv 与 launcher；Linux `install.sh` 在 `~/.local/opt/cryptaloom` 建 venv，并在 `~/.local/bin/cryptaloom` 建 symlink。两者默认不修改系统级 PATH，卸载默认保留数据，显式 purge 才删除并校验安装根。
- 桌面端单独由 `apps/desktop` 构建 NSIS/AppImage/deb，安装目录 `CryptaLoom Desktop` 与 CLI 的 `CryptaLoom` 分离，避免升级互相覆盖；桌面壳不内置 Python。
- CI/release 先构建 Web，再构建 wheel/安装脚本/桌面包，最后用 `scripts/checksums.py` 对所有产物生成一份 `SHA256SUMS`。

不选 A 的原因：安装后无 UI，违背“安装即用”的 v1.0 验收。不选 C 的原因：UI 与 API 的版本错配会制造比 wheel 体积更大的支持成本。不选 D 的原因：内置 Python 会把运行时补丁、许可证与 Win7 不可能性带进安装包，且与现有 CLI 安装模型冲突。

## 后果

### 正面

- 用户安装 wheel 后即可 `cryptaloom serve` 看到完整 UI，不需要 Node。
- CLI 与桌面壳可独立升级；桌面壳卸载不影响 CLI 数据。
- 安装脚本的路径、数据保留与 purge 行为可测试、可审计。
- 发布产物有统一校验清单，CI 与 release 使用同一套构建命令。

### 负面 / 代价

- wheel 体积增加（v1.0 本地构建约 419 KB，随 Web 资源增长）。
- 构建顺序固定为 Web → wheel；忘记构建 Web 会得到缺少 UI 的 wheel，因此 CI 必须断言 `cryptaloom/web/index.html` 存在。
- 安装脚本仍需从包索引拉取运行时依赖，不是完全离线安装；离线场景需自备依赖 wheel。
- 安装包 unsigned；SHA256 不提供发布者身份。
- Linux 脚本在 CI 覆盖，但本地未实机验证所有老发行版。

### 需要后续处理

- [x] `scripts/package.py`、`hatch_build.py`、Windows/Linux 安装与卸载脚本
- [x] CI distribution job 隔离 HOME/`LOCALAPPDATA` 往返
- [x] 安装、升级、卸载文档与发布流程
- [ ] 离线安装包/依赖 vendoring（不在 v1.0 承诺）
- [ ] 代码签名与公证（不在 v1.0 承诺）

## 验证方式

- 构建 wheel 后检查 `cryptaloom/web/index.html` 与 assets 存在；安装到隔离目录后 `cryptaloom --version` 返回 1.0.0，`serve` 首页 200。
- Windows 安装脚本实测 launcher 版本与 `-PurgeData`；Linux 脚本由 CI 在隔离 HOME 执行安装、版本、卸载、安装根删除断言。
- Electron NSIS 实测安装、启动、health 200、关闭清理、卸载目录为空。
- 发布流程从 tag 构建全部产物并生成 `SHA256SUMS`；未签名事实写入 release notes 与安全边界。

## 参考

- `docs/architecture/distribution.md`
- `docs/user-guide/install.md`
- `docs/release-process.md`
- `docs/PROJECT_PLAN_V1.md` 第 912–933 行
