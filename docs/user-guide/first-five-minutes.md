# 首次五分钟（First 5 Minutes）

目标：在一台没有 CryptaLoom 全局安装的 Windows 或 Linux 机器上完成 **安装 → doctor → 添加项目 → 扫描 → 查看报告**。本文只使用仓库内文件和本机 Python 虚拟环境，不要求预先安装开发者全局包，也不要求 Java、OpenSSL 或 Node 才能扫描源码。

> v1.5 已完成但尚未发布 Release；已发布的 v1.1.0 不包含本文演示的 Java/CBOM/v1.5 改进。请使用当前源码 checkout，或在项目所有者发布新版本后改用 wheel。

## Windows 10/11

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

### 用官方 Demo 完成第一次扫描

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

### 扫描自己的项目

```powershell
.\.venv\Scripts\cryptaloom.exe project add C:\path\to\your-repo --name my-service
# 复制输出中的 prj_...
.\.venv\Scripts\cryptaloom.exe scan prj_...
# 复制输出中的 scn_...
.\.venv\Scripts\cryptaloom.exe report scn_... --format html --output .\report.html
```

`project add` 只登记路径，不读取或上传源码；`scan` 在本地遍历和静态解析，不执行被扫描项目的构建或脚本。

## Linux x64（Ubuntu 22.04+ / Debian 12+）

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

## doctor 应该看到什么

正常输出包含：

- Python 版本与解释器路径；
- 数据目录是否可写、SQLite 路径与 schema 版本；
- Web UI bundle 是否存在；
- `optional tools`：Node、Java、OpenSSL 仅作提示，缺失不阻塞源码扫描；
- 规则包数量、规则数和符号数；
- `no blocking problems detected` 与下一步命令提示。

需要逐包版本时运行 `cryptaloom doctor --verbose`。

## 常见问题与处理

| 现象 | 处理 |
|---|---|
| `cryptaloom` 找不到 | 使用 `.\.venv\Scripts\cryptaloom.exe`（Windows）或 `.venv/bin/cryptaloom`（Linux），或把安装目录加入 `PATH` |
| `data dir ... NOT writable` | 设置 `CRYPTALOOM_DATA_DIR` 到当前用户可写目录，再运行 `doctor` |
| `web ui not built` | CLI 扫描不受影响；需要 Web UI 时安装 Node.js 26，执行 `npm ci && npm run build` |
| `path does not exist` / `path is not a directory` | `project add` 只接受已存在目录；使用绝对路径并检查权限 |
| `scan ... status=partial` | 查看 `errors` 或报告的 `files_parse_failed`；语法错误文件会被跳过，其余文件仍会分析 |
| Python 版本低于 3.14 | 使用 Python 3.14 创建新的 `.venv`；项目不支持 3.11–3.13 |

## 结果怎么读

- `confirmed_static` 是静态证据成立的 API 调用，不是运行时已执行，更不是漏洞结论。
- `candidate` 是较弱证据（例如 C++ 类型声明），需要人工复核。
- `unknown` 是证据不足或算法由运行时决定；工具不会按变量名猜算法。
- `doctor` 的 optional tools 缺失不会把扫描判为失败。

更多边界见 [安全边界](../security-boundaries.md) 与 [检测边界](../detection-boundaries.md)。
