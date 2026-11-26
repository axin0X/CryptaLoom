# 安装、升级与卸载（v1.1.0 Release；v1.2.0 开发线未发布；桌面壳已恢复本地运行与本地打包）

本页面向第一次使用 CryptaLoom 的外部用户。v1.1.0 Release 提供 wheel、Windows/Linux 安装脚本与 `SHA256SUMS`；也可用 `scripts/package.py` 本地构建。桌面壳的本地运行与本地打包已于 2026-11-24 恢复（[ADR-0019](../adr/0019-desktop-shell-local-restored.md)），但托管 CI 与 Release 的打包发布仍暂停，Release 不含桌面安装包。发布目录至少包含：

```text
cryptaloom-1.1.0-py3-none-any.whl
cryptaloom-1.1.0.tar.gz
cryptaloom-1.1.0-install-scripts.zip
SHA256SUMS
```

`install-scripts.zip` 解压后包含 `install/windows/{install.ps1,uninstall.ps1}` 与 `install/linux/{install.sh,uninstall.sh}`，下文命令按该目录结构执行。

本机自行构建的桌面文件命名为 `CryptaLoom-1.2.0-win-x64.exe`、`CryptaLoom-1.2.0-linux-x86_64.AppImage`、`CryptaLoom-1.2.0-linux-amd64.deb`（`npm run dist:win|dist:linux --workspace cryptaloom-desktop`），仅供本地自用与演示，不进入 Release。1.0.0 桌面文件（`CryptaLoom-1.0.0-*`）只是本地保留的历史产物，不属于任何 Release。

> **命名与安装标识。** 命令为 `cryptaloom`；wheel 文件名为 `cryptaloom-*.whl`，Python 包与 `python -m cryptaloom`、数据库文件 `cryptaloom.sqlite3`、默认数据目录（Windows `%LOCALAPPDATA%\CryptaLoom`、Linux `~/.local/share/cryptaloom`）、安装目录（`%LOCALAPPDATA%\Programs\CryptaLoom`、`~/.local/opt/cryptaloom`）与 `CRYPTALOOM_*` 环境变量统一使用 CryptaLoom。

桌面壳是可选前端，依赖同一台机器上已安装的 CLI。只安装 Electron 包不会自动安装 Python 引擎。

> **运行时基线（v1.2.0）。** 从源码安装/开发要求 **Python 3.14**（CI 覆盖 3.14；3.15 因 `tree-sitter` 尚无 cp315 wheel，暂不纳入支持矩阵）与 **Node.js 26 LTS**；不再支持 Python 3.11–3.13、Node 22 与 Windows 7/8/8.1。下文 1.1.0 wheel 是已发布 Release 的产物，仍可在 Python 3.14 上安装；**v1.2.0 尚未发布，是否创建 tag/Release 由用户明确指令决定，现有 v1.1.0 Release 保持不变。**

> **发行与桌面状态。** v1.1.1–v1.1.7 已收口为 **v1.1.0 Release**，当前 main 开发线为 `1.2.0`，尚未发布；是否创建 tag/Release 由用户明确指令决定。`v1.3.1–v1.3.4` 因 CI 额度耗尽暂时跳过；v1.4 Java 支持与 v1.5 开发者体验已完成，v1.5 未发布、不创建 tag/Release。桌面壳运行在受支持的 **Electron 45.5.0**（Chromium 156 / Node 24，上游支持至 2027-04-27）上；本地运行与本地打包已于 2026-11-24 恢复（[ADR-0019](../adr/0019-desktop-shell-local-restored.md)），但托管 CI/Release 打包发布仍暂停：`release.yml` 的 desktop job 保持关闭，**不发布桌面包、不提交新 Release**。本地构建产物为 **unsigned**，Windows SmartScreen 可能提示未知发布者，校验和只证明完整性。

## 1. Windows（正式支持）

要求：Windows 10/11 x64；Python 3.14（`python --version` 可用）。3.15 暂不纳入支持矩阵；Windows 7/8/8.1 不再支持。扫描 Java 源码或 JAR **不需要安装 JDK**；JAR 由纯 Python 字节码库只读解析。

### 1.1 安装 CLI

```powershell
powershell -NoProfile -ExecutionPolicy Bypass `
  -File .\install\windows\install.ps1 `
  -Wheel .\cryptaloom-1.1.0-py3-none-any.whl
```

安装位置为 `%LOCALAPPDATA%\Programs\CryptaLoom`，不会请求管理员权限。默认会把 `bin` 目录加入当前用户的 `PATH`；不想改 PATH 时加 `-NoPath`。安装脚本会写入启动器：`cryptaloom.cmd`（唯一入口）。

验证：

```powershell
cryptaloom --version
cryptaloom doctor
```

若 `cryptaloom` 还不可用，打开新的终端，或直接运行：

```powershell
& "$env:LOCALAPPDATA\Programs\CryptaLoom\bin\cryptaloom.cmd" doctor
```

### 1.2 安装 Electron 桌面壳（可选）

```powershell
Start-Process .\CryptaLoom-1.2.0-win-x64.exe
```

这是 per-user 的 NSIS 安装程序，默认安装到 `%LOCALAPPDATA%\Programs\CryptaLoom Desktop`。静默安装可加 `/S`。安装完成后从开始菜单或桌面快捷方式启动 “CryptaLoom Desktop”。安装目录、快捷方式与 `appId` 均使用 CryptaLoom 标识。

桌面壳启动时会：

1. 检查 `127.0.0.1:8765/api/health`；
2. 没有运行中的服务时，从 `CRYPTALOOM_BIN`、已安装目录或 `PATH` 查找 CLI `cryptaloom`；
3. 启动 `cryptaloom serve --port 8765`；
4. 等待 JSON 健康检查通过（HTTP 200、`status=ok`、`service=cryptaloom`、非空 `version`），校验页面 `cryptaloom-ui` 标记后以同源方式加载本地 Web UI。

如果 CLI 不在默认查找路径，可在启动前设置：

```powershell
$env:CRYPTALOOM_BIN = "D:\tools\cryptaloom\bin\cryptaloom.cmd"
```

或者把 CLI 的 `bin` 目录加入用户 `PATH`。桌面壳不会上传源码，也不会打开非回环网络页面。

> **Windows 7/8/8.1 已移出支持范围。** 当前基线要求 Windows 10/11 x64；Python 3.14 与 Electron 45 均不在这三个系统上提供运行时。1.0.0 安装包（Electron 22）只是历史产物，不再更新；需要当前版本时请本地构建 1.2.0 包（`npm run dist:win --workspace cryptaloom-desktop`）。

### 1.3 卸载

```powershell
powershell -NoProfile -ExecutionPolicy Bypass `
  -File .\install\windows\uninstall.ps1
```

默认保留数据。彻底删除本地数据：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass `
  -File .\install\windows\uninstall.ps1 -PurgeData
```

卸载脚本会移除安装根目录内的 `cryptaloom.cmd`。Electron 桌面壳从 “设置 → 应用” 卸载，或运行：

```powershell
& "$env:LOCALAPPDATA\Programs\CryptaLoom Desktop\Uninstall CryptaLoom Desktop.exe"
```

卸载桌面壳不会删除 CLI 或其数据。

## 2. Linux（正式支持）

要求：x86-64 Linux；Ubuntu 22.04+ / Debian 12+；Python 3.14（3.15 暂不纳入支持矩阵）；`python3-venv`。CI 在 Ubuntu 上验证。更老的 glibc 发行版不再支持。

### 2.1 安装 CLI

```bash
bash install/linux/install.sh cryptaloom-1.1.0-py3-none-any.whl
```

安装到 `~/.local/opt/cryptaloom`，并在 `~/.local/bin/cryptaloom` 创建符号链接。确认 `~/.local/bin` 在 `PATH` 中：

```bash
export PATH="$HOME/.local/bin:$PATH"
cryptaloom --version
cryptaloom doctor
```

安装根目录可用 `CRYPTALOOM_INSTALL_ROOT` 覆盖。

### 2.2 安装 Electron 桌面壳（可选）

AppImage（本地构建的 1.2.0 包；不随 Release 发布）：

```bash
chmod +x CryptaLoom-1.2.0-linux-x86_64.AppImage
./CryptaLoom-1.2.0-linux-x86_64.AppImage
```

Ubuntu 22.04 及以后若缺少 FUSE 运行时：

```bash
sudo apt-get install libfuse2
```

Debian/Ubuntu 包（本地构建的 1.2.0 包；不随 Release 发布）：

```bash
sudo dpkg -i CryptaLoom-1.2.0-linux-amd64.deb
sudo apt-get install -f   # 如有缺失依赖
cryptaloom-desktop
```

桌面壳仍要求 `cryptaloom` 在 `PATH` 中，或通过 `CRYPTALOOM_BIN` 指定。不要在 `root` 下运行 Electron；Chromium sandbox 会拒绝启动。

> **老 Linux 已移出支持范围。** 当前基线为 Ubuntu 22.04+ / Debian 12+；Python 3.14 与 Electron 45 不再面向更老的 glibc 发行版。1.0.0 的 Electron 22 包只是历史产物，不再更新；需要当前版本时请本地构建 AppImage/deb（`npm run dist:linux --workspace cryptaloom-desktop`）。

### 2.3 卸载

```bash
bash install/linux/uninstall.sh
```

卸载脚本会移除 `~/.local/bin/cryptaloom` 链接，默认保留 `~/.local/share/cryptaloom`。彻底删除：

```bash
bash install/linux/uninstall.sh --purge-data
```

Deb 卸载使用 `sudo apt remove cryptaloom-desktop`。AppImage 直接删除文件即可。

## 3. 升级

1. 先备份：`cryptaloom data backup --output <path>`；
2. 关闭桌面壳和正在运行的扫描；
3. 用新版本安装脚本/安装包覆盖安装；
4. 运行 `cryptaloom doctor`，确认版本与 schema；
5. 打开 Web UI 检查项目、扫描记录与报告。

CLI 安装脚本会复用已有 venv 并升级 wheel；用户数据不变。数据库从旧 schema 前向迁移到 v8。**不支持把新 schema 的数据库直接交给旧版本使用**，回退时按[兼容性矩阵](../compatibility.md#3-数据库升级与降级)恢复升级前备份。

## 4. 数据位置

| 平台 | 数据目录 |
|---|---|
| Windows | `%LOCALAPPDATA%\CryptaLoom` |
| Linux | `${XDG_DATA_HOME:-~/.local/share}/cryptaloom` |
| 覆盖 | CLI 全局参数 `--data-dir`；环境变量 `CRYPTALOOM_DATA_DIR` |

数据库为 `cryptaloom.sqlite3`，备份默认写入 `backups/`。目录名与文件名统一使用 CryptaLoom，覆盖安装不会新建空数据目录。源码、报告和数据库都留在本机；产品没有遥测或远程上传。

## 5. 安装失败排查

- `python` 不在 PATH：给 Windows 安装脚本传 `-Python <path-to-python.exe>`。
- `python3 -m venv` 失败：安装 `python3-venv`（Debian/Ubuntu）。
- 公司网络阻断 PyPI：配置可信镜像后重试；不要从不明来源下载 wheel。
- 端口 8765 被占用：设置 `CRYPTALOOM_PORT` 后同时启动 `cryptaloom serve --port <port>` 和桌面壳；或先关闭占用进程。
- 桌面壳提示 “Web UI 资源缺失”：安装的是不含 Web 资源的旧包，重新安装与当前版本匹配、包含 Web 资源的完整包（当前开发线为 v1.2.0；本地构建亦可）。
- 安装包校验：`SHA256SUMS` 由发布工作流生成，可用系统自带 `sha256sum`/`Get-FileHash` 核对。
