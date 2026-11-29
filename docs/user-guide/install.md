# 安装、升级与卸载

本页有两条安装路径：用已发布的 **1.3.2** wheel 安装 CLI（§1–§2），或从源码安装（文末「首次五分钟」）。Windows/Linux 还可以本地构建**自包含桌面安装包**（§1.2/§2.2）：安装包内含冻结的 CLI、API、Web UI 与规则包，不再要求另装 Python 或 CLI。发布目录包含：

```text
cryptaloom-1.3.2-py3-none-any.whl
cryptaloom-1.3.2.tar.gz
cryptaloom-1.3.2-install-scripts.zip
SHA256SUMS
```

`install-scripts.zip` 解压后包含 `install/windows/{install.ps1,uninstall.ps1}` 与 `install/linux/{install.sh,uninstall.sh}`，下文命令按该目录结构执行。

本机自行构建的桌面文件按当前源码版本命名，例如 1.3.2 的 `CryptaLoom-1.3.2-win-x64.exe`、`CryptaLoom-1.3.2-linux-x86_64.AppImage`、`CryptaLoom-1.3.2-linux-amd64.deb`（`npm run dist:win|dist:linux --workspace cryptaloom-desktop`），不进入 Release。构建脚本会先产出 Web UI 和 PyInstaller 冻结后端，再由 electron-builder 把后端放进安装包的 `resources/backend`。

> **命名与安装标识。** 命令为 `cryptaloom`；wheel 文件名为 `cryptaloom-*.whl`，Python 包与 `python -m cryptaloom`、数据库文件 `cryptaloom.sqlite3`、默认数据目录（Windows `%LOCALAPPDATA%\CryptaLoom`、Linux `~/.local/share/cryptaloom`）、CLI 安装目录（`%LOCALAPPDATA%\Programs\CryptaLoom`、`~/.local/opt/cryptaloom`）、桌面安装目录（`%LOCALAPPDATA%\Programs\CryptaLoom Desktop`）与 `CRYPTALOOM_*` 环境变量统一使用 CryptaLoom 名称。

桌面安装包是自包含应用：`resources/backend` 内的冻结后端提供 CLI、API、Web UI 与规则包，启动时优先使用它；`CRYPTALOOM_BIN` 仍可覆盖为外部 CLI，便于源码调试。只安装 Electron 壳的旧包不再属于当前构建方式。

> **版本与运行时。** 最新发布的 wheel 是 1.3.2，可在 Python 3.14 上安装；也可从源码安装。CLI 路径要求 **Python 3.14**（3.15 因 `tree-sitter` 尚无 cp315 wheel，暂不纳入支持矩阵）；从源码构建 Web UI 还需要 **Node.js 26 LTS**；构建桌面安装包另需 PyInstaller。不支持 Python 3.11–3.13、Node 22 与 Windows 7/8/8.1。
>
> 桌面安装包运行在 **Electron 45.5.0**（Chromium 156 / Node 24，上游支持至 2027-04-27）上，内含冻结后端；安装包不随 Release 发布。本地构建产物未签名，Windows SmartScreen 可能提示未知发布者，校验和只证明完整性。

## 1. Windows（正式支持）

要求：Windows 10/11 x64；Python 3.14（`python --version` 可用）。3.15 暂不纳入支持矩阵；Windows 7/8/8.1 不再支持。扫描 Java 源码或 JAR **不需要安装 JDK**；JAR 由纯 Python 字节码库只读解析。

### 1.1 安装 CLI

```powershell
powershell -NoProfile -ExecutionPolicy Bypass `
  -File .\install\windows\install.ps1 `
  -Wheel .\cryptaloom-1.3.2-py3-none-any.whl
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

<a id="desktop-install"></a>

### 1.2 安装桌面端（可选，自包含）

```powershell
Start-Process .\CryptaLoom-1.3.2-win-x64.exe
```

这是 per-user 的 NSIS 安装程序，默认安装到 `%LOCALAPPDATA%\Programs\CryptaLoom Desktop`。静默安装可加 `/S`。安装包内含 Electron 壳和 `resources\backend` 冻结后端，不需要先安装 Python 或 CLI；安装完成后从开始菜单或桌面快捷方式启动 “CryptaLoom Desktop”。

桌面壳启动时会：

1. 如果设置了 `CRYPTALOOM_BIN`，优先使用它；否则使用安装目录内的 `resources\backend\cryptaloom.exe`；
2. 没有可复用的 `127.0.0.1:8765/api/health` 服务时，启动冻结后端 `cryptaloom serve --port 8765`；
3. 等待 JSON 健康检查通过（HTTP 200、`status=ok`、`service=cryptaloom`、非空 `version`），并要求后端报告的 `version` 与桌面壳 `app.getVersion()` 完全一致；不一致时拒绝复用该服务，错误页显示双方版本、最近 stderr，并提供“重新尝试”和“打开帮助”；
4. 校验页面 `cryptaloom-ui` 标记后以同源方式加载本地 Web UI。窗口尺寸/位置保存在 `userData/window-state.json`，关闭窗口隐藏到系统托盘，托盘菜单可显示窗口、检查更新或退出；启动 3 秒后静默检查 GitHub Releases，发现更新只提示并打开 Release 页，不自动下载或安装。

需要改用外部 CLI（例如调试源码构建）时，可在启动前设置：

```powershell
$env:CRYPTALOOM_BIN = "D:\tools\cryptaloom\bin\cryptaloom.cmd"
```

桌面壳不会上传源码，也不会打开非回环网络页面。内置后端与独立安装的 CLI 共用 `%LOCALAPPDATA%\CryptaLoom` 数据目录。

> **Windows 7/8/8.1 已移出支持范围。** 当前基线要求 Windows 10/11 x64；Python 3.14 与 Electron 45 均不在这三个系统上提供运行时。1.0.0 的安装包（Electron 22）是历史产物，不再更新；需要当前版本时请本地构建 1.3.2 包（`npm run dist:win --workspace cryptaloom-desktop`）。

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

卸载脚本会移除安装根目录内的 `cryptaloom.cmd`。Electron 桌面端从 “设置 → 应用” 卸载，或运行：

```powershell
& "$env:LOCALAPPDATA\Programs\CryptaLoom Desktop\Uninstall CryptaLoom Desktop.exe"
```

卸载桌面端会删除安装目录及其中自带的冻结后端，但保留 `%LOCALAPPDATA%\CryptaLoom` 数据；不会删除单独安装的 CLI。

## 2. Linux（正式支持）

要求：x86-64 Linux；Ubuntu 22.04+ / Debian 12+；Python 3.14（3.15 暂不纳入支持矩阵）；`python3-venv`。2026-11-29 已在 Ubuntu 22.04.5 LTS x86_64（CPython 3.14.10）完成源码 editable 安装与完整测试（**4,600 passed / 5 skipped**、覆盖率 **85.69%**），Linux 安装脚本仍**未**完成升级/卸载矩阵与安装包签名验证。更老的 glibc 发行版不再支持。

### 2.1 安装 CLI

```bash
bash install/linux/install.sh cryptaloom-1.3.2-py3-none-any.whl
```

安装到 `~/.local/opt/cryptaloom`，并在 `~/.local/bin/cryptaloom` 创建符号链接。确认 `~/.local/bin` 在 `PATH` 中：

```bash
export PATH="$HOME/.local/bin:$PATH"
cryptaloom --version
cryptaloom doctor
```

安装根目录可用 `CRYPTALOOM_INSTALL_ROOT` 覆盖。

### 2.2 安装桌面端（可选，自包含）

AppImage（本地构建的 1.3.2 包；不随 Release 发布）：

```bash
chmod +x CryptaLoom-1.3.2-linux-x86_64.AppImage
./CryptaLoom-1.3.2-linux-x86_64.AppImage
```

Ubuntu 22.04 及以后若缺少 FUSE 运行时：

```bash
sudo apt-get install libfuse2
```

Debian/Ubuntu 包（本地构建的 1.3.2 包；不随 Release 发布）：

```bash
sudo dpkg -i CryptaLoom-1.3.2-linux-amd64.deb
sudo apt-get install -f   # 如有缺失依赖
cryptaloom-desktop
```

桌面安装包内含 `resources/backend` 的冻结后端（CLI、API、Web UI 与规则包），不再要求 `cryptaloom` 在 `PATH` 中；`CRYPTALOOM_BIN` 仍可覆盖为外部 CLI。不要在 `root` 下运行 Electron；Chromium sandbox 会拒绝启动。

> **老 Linux 已移出支持范围。** 当前基线为 Ubuntu 22.04+ / Debian 12+；Python 3.14 与 Electron 45 不再面向更老的 glibc 发行版。1.0.0 的 Electron 22 包是历史产物，不再更新；需要当前版本时请本地构建 AppImage/deb（`npm run dist:linux --workspace cryptaloom-desktop`）。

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
2. 从托盘菜单退出桌面壳，并等待正在运行的扫描结束；
3. 用新版本安装脚本/安装包覆盖安装；
4. 运行 `cryptaloom doctor`，确认版本与 schema；
5. 打开 Web UI 检查项目、扫描记录与报告。

CLI 安装脚本会复用已有 venv 并升级 wheel；桌面端直接覆盖安装即可，内置后端随安装包更新。两者都保留用户数据；如果同时保留了独立 CLI，建议一起升级到同一版本。已发布 `v1.3.2` 的数据库 schema 为 v9；1.2.0 及更早的旧库在启动时会前向迁移。**不支持把新 schema 的数据库直接交给旧版本使用**，回退时按[兼容性矩阵](../compatibility.md#3-数据库升级与降级)恢复升级前备份。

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
- 端口 8765 被占用：桌面端可设置 `CRYPTALOOM_PORT` 后重启，让内置后端和窗口使用同一端口；源码运行时同时给 `cryptaloom serve` 传 `--port`。
- 桌面端提示“没有找到本地 CryptaLoom 后端”：确认安装目录下 `resources\backend\cryptaloom.exe` 存在；被杀软隔离或安装不完整时重新安装，也可用 `CRYPTALOOM_BIN` 指向外部 CLI。
- 桌面端提示 “Web UI 资源缺失”：安装包不完整或端口被其他页面占用；当前自包含包应在 `resources\backend` 内带 Web UI，旧版薄壳包请重新安装完整包。
- 安装包校验：本地构建的桌面产物用 `release-desktop/SHA256SUMS-desktop.txt` 核对；Release 的其他产物用 `SHA256SUMS`。

---

<a id="first-five"></a>

## 首次五分钟（快速体验）

目标：在一台没有 CryptaLoom 全局安装的 Windows 或 Linux 机器上完成 **安装 → doctor → 添加项目 → 扫描 → 查看报告**。本节只使用仓库内文件和本机 Python 虚拟环境，不要求预先安装开发者全局包，也不要求 Java、OpenSSL 或 Node 才能扫描源码。

> 本节演示的 Java、CBOM 与国密证据都包含在 1.3.2 里，wheel 与源码 checkout 均可；下面用源码路径，便于改动代码或本地构建。

### Windows 10/11

要求：Windows 10/11 x64、Python 3.14、PowerShell 7（`pwsh`）。源码构建 Web UI 时才需要 Node.js 26 LTS；只跑 CLI 不需要 Node。

```powershell
git clone https://github.com/axin0X/CryptaLoom.git
cd CryptaLoom
py -3.14 -m venv .venv
# 若 py launcher 不可用，且 `python --version` 为 3.14：python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install .
.\.venv\Scripts\cryptaloom.exe --version
.\.venv\Scripts\cryptaloom.exe doctor
```

如果 `apps/web/dist` 不存在且安装提示缺少 Web 资源，先构建一次 UI（需要 Node.js 26）：

```powershell
npm ci
npm run build
.\.venv\Scripts\python.exe -m pip install .
```

#### 用官方 Demo 完成第一次扫描

```powershell
pwsh -NoProfile -File .\examples\demo-project\scan.ps1
```

脚本默认把数据写到 `build\demo-data`，不会碰你的日常数据目录；报告写到 `build\demo-report\`。它会先打印 `doctor`，然后复用或新建 `cryptaloom-demo` 项目，最后扫描并导出 JSON、HTML、SARIF、CBOM。

预期摘要（当前规则基线）：

```text
5 files scanned / 5 parsed
27 findings: 26 confirmed, 1 candidate, 8 unknown
27 assets
```

#### 扫描自己的项目

```powershell
.\.venv\Scripts\cryptaloom.exe project add C:\path\to\your-repo --name my-service
# 复制输出中的 prj_...
.\.venv\Scripts\cryptaloom.exe scan prj_...
# 复制输出中的 scn_...
.\.venv\Scripts\cryptaloom.exe report scn_... --format html --output .\report.html
```

`project add` 只登记路径，不读取或上传源码；`scan` 在本地遍历和静态解析，不执行被扫描项目的构建或脚本。

### Linux x64（Ubuntu 22.04+ / Debian 12+）

要求：Python 3.14、`python3.14-venv`。构建 Web UI 时才需要 Node.js 26。

```bash
git clone https://github.com/axin0X/CryptaLoom.git
cd CryptaLoom
python3.14 -m venv .venv
# 若无 python3.14 命令，使用提供 3.14 的 python3：python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install .
.venv/bin/cryptaloom --version
.venv/bin/cryptaloom doctor
```

首次 Demo：

```bash
CRYPTALOOM_BIN=.venv/bin/cryptaloom ./examples/demo-project/scan.sh
```

脚本默认使用 `build/demo-data` 与 `build/demo-report`；上面的命令显式传入 venv 内的 CLI。若已把 `.venv/bin` 加入 `PATH`，可直接运行 `./examples/demo-project/scan.sh`。手工等价步骤：

```bash
export CRYPTALOOM_DATA_DIR="$PWD/build/demo-data"
.venv/bin/cryptaloom doctor
.venv/bin/cryptaloom project add ./examples/demo-project --name cryptaloom-demo
# 复制输出中的 prj_...
.venv/bin/cryptaloom scan prj_...
# 复制输出中的 scn_...
.venv/bin/cryptaloom report scn_... --format html --output build/demo-report/demo.html
```

Linux 与 Windows 的检测语义相同：算法、用途、操作、finding status 一致；差异只有绝对路径、项目/扫描 ID 和报告文件位置。

### 可选：C/C++ 跨翻译单元调用图

C/C++ 跨 TU 连边需要可选 libclang 和项目的 `compile_commands.json`。源码环境下可额外安装：

```powershell
.\.venv\Scripts\python.exe -m pip install ".[clang]"
```

```bash
.venv/bin/python -m pip install '.[clang]'
```

安装后把 `compile_commands.json` 放在扫描根或项目 `build/` 下；缺少数据库或 libclang 时，跨 TU 调用保持 unresolved，不会退回同名匹配。桌面自包含后端默认不含 libclang，需要另行打包可选库，或用 `CRYPTALOOM_BIN` 指向已安装该 extra 的外部 CLI。

### doctor 应该看到什么

正常输出包含：

- Python 版本与解释器路径；
- 数据目录是否可写、SQLite 路径与 schema 版本；
- Web UI bundle 是否存在；
- `optional tools`：Node、Java、OpenSSL 仅作提示，缺失不阻塞源码扫描；
- 规则包数量、规则数和符号数；
- `no blocking problems detected` 与下一步命令提示。

需要逐包版本时运行 `cryptaloom doctor --verbose`。

### 常见问题与处理

| 现象 | 处理 |
|---|---|
| `cryptaloom` 找不到 | 使用 `.\.venv\Scripts\cryptaloom.exe`（Windows）或 `.venv/bin/cryptaloom`（Linux），或把安装目录加入 `PATH` |
| `data dir ... NOT writable` | 设置 `CRYPTALOOM_DATA_DIR` 到当前用户可写目录，再运行 `doctor` |
| `web ui not built` | CLI 扫描不受影响；需要 Web UI 时安装 Node.js 26，执行 `npm ci && npm run build` |
| `path does not exist` / `path is not a directory` | `project add` 只接受已存在目录；使用绝对路径并检查权限 |
| `scan ... status=partial` | 查看 `errors` 或报告的 `files_parse_failed`；语法错误文件会被跳过，其余文件仍会分析 |
| Python 版本低于 3.14 | 使用 Python 3.14 创建新的 `.venv`；项目不支持 3.11–3.13 |

### 结果怎么读

- `confirmed_static` 是静态证据成立的 API 调用，不是运行时已执行，更不是漏洞结论。
- `candidate` 是较弱证据（例如 C++ 类型声明），需要人工复核。
- `unknown` 是证据不足或算法由运行时决定；工具不会按变量名猜算法。
- `doctor` 的 optional tools 缺失不会把扫描判为失败。

更多边界见 [安全边界](../security-boundaries.md) 与 [检测边界](../detection-boundaries.md)。
