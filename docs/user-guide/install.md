# 安装、升级与卸载（v1.1.0 Release；v1.2.0 开发线未发布；桌面壳已恢复本地运行与本地打包）

本页面向第一次使用 CryptaLoom 的外部用户。v1.1.0 Release 提供 wheel、Windows/Linux 安装脚本与 `SHA256SUMS`；也可用 `scripts/package.py` 本地构建。当前版本、运行时与桌面状态见下方状态说明。发布目录至少包含：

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

> **版本、运行时与桌面状态。** v1.1.1–v1.1.7 已收口为 **v1.1.0 Release**，最新已发布 tag/Release 仍为 `v1.1.0`；当前 `main` 是 `1.2.0` 开发线，尚未发布。`v1.3.1–v1.3.4` 因托管 CI 额度耗尽**暂时跳过**；v1.4 Java 支持与 v1.5 开发者体验已完成，但**不创建 v1.4/v1.5 tag 或 Release**。从源码安装/开发要求 **Python 3.14**（支持矩阵为 3.14，托管 CI 暂停；3.15 因 `tree-sitter` 尚无 cp315 wheel，暂不纳入支持矩阵）与 **Node.js 26 LTS**；不再支持 Python 3.11–3.13、Node 22 与 Windows 7/8/8.1。下文 1.1.0 wheel 是已发布产物，仍可在 Python 3.14 上安装。
>
> 桌面壳运行在受支持的 **Electron 45.5.0**（Chromium 156 / Node 24，上游支持至 2027-04-27）上；本地运行与本地打包已于 2026-11-24 恢复（[ADR-0019](../decisions.md#adr-0019)），但托管 CI/Release 打包发布仍暂停：`release.yml` 的 desktop job 保持关闭，**不发布桌面包、不提交新 Release**。本地构建产物为 **unsigned**，Windows SmartScreen 可能提示未知发布者，校验和只证明完整性。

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

要求：x86-64 Linux；Ubuntu 22.04+ / Debian 12+；Python 3.14（3.15 暂不纳入支持矩阵）；`python3-venv`。托管 CI 已暂停；2026-11-26 已在 Ubuntu 22.04.5 LTS x86_64 完成源码 editable 安装与完整测试（**4,502 passed / 5 skipped**、覆盖率 **85.84%**），Linux 安装脚本仍**未**完成升级/卸载矩阵与安装包签名验证。更老的 glibc 发行版不再支持。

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

---

<a id="first-five"></a>

## 首次五分钟（快速体验）

目标：在一台没有 CryptaLoom 全局安装的 Windows 或 Linux 机器上完成 **安装 → doctor → 添加项目 → 扫描 → 查看报告**。本节只使用仓库内文件和本机 Python 虚拟环境，不要求预先安装开发者全局包，也不要求 Java、OpenSSL 或 Node 才能扫描源码。

> v1.5 已完成但尚未发布 Release；已发布的 v1.1.0 不包含本节演示的 Java/CBOM/v1.5 改进。请使用当前源码 checkout，或在项目所有者发布新版本后改用 wheel。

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
