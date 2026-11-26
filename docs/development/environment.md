# 开发环境指南（Windows / Linux）

> 本文只负责“怎么把本机环境搭起来、怎么排错、本机实测是什么”；正式支持/不支持组合与升级规则以 [兼容矩阵](../compatibility.md) 为准，当前进度与质量证据以 [开发指南](README.md) 为准。表内版本是本项目实测记录，不另立支持口径。

| 项目 | 内容 |
|---|---|
| 适用版本 | v1.2.0 开发线 + 2026-11-24 检测校准 + v1.4 Java 支持 + v1.5 开发者体验（v1.1.0 为最新 Release；v1.3.1–v1.3.4 因 CI 额度跳过；v1.4 与 v1.5 已完成） |
| Windows 基线 | Windows 11 x64 + PowerShell 7.6.4（Windows PowerShell 5.1 亦兼容） |
| Linux 基线 | Ubuntu LTS x64 |
| 相关脚本 | `scripts/{bootstrap,dev,check,lint,test,clean}.{ps1,sh}` |

---

## 1. 前置要求

| 组件 | 版本要求 | 验证命令 | 本项目实测 |
|---|---|---|---|
| Python | **≥ 3.14**（支持矩阵为 3.14；托管 CI 暂停） | `py --version` / `python3 --version` | 3.14.10 |
| Node.js | **26 LTS**（`.nvmrc` 固定） | `node --version` | v26.13.1 |
| npm | 随 Node 提供 | `npm --version` | 11.20.0 |
| Git | 任意近期版本 | `git --version` | 2.55.0 |

**不需要**：WSL2、Docker、Git Bash、管理员权限、conda、poetry、uv。

> Python 3.14 是本项目声明的最低版本（`requires-python = ">=3.14"`），也是当前唯一纳入支持矩阵的版本；托管 CI 暂停，本地以 Windows/Linux 实测替代。本机已有 3.14 时用 `py -3.14 -m venv .venv`。3.11–3.13 不再支持。3.15 虽已发布，但 `tree-sitter==0.26.1` 没有 cp315 wheel，安装会回退到源码编译并要求 MSVC/gcc，因此暂不纳入支持矩阵。

---

## 2. Windows 快速开始（PowerShell）

```powershell
Set-Location <仓库根目录>

# 环境自检
$PSVersionTable.PSVersion
py --version
node --version
npm --version

# 一条命令完成：venv + 锁定依赖 + 可编辑安装 + npm ci
.\scripts\bootstrap.ps1

# 全部质量闸门
.\scripts\check.ps1
```

脚本不做激活虚拟环境的动作，所有调用显式使用 `.\.venv\Scripts\python.exe`，避免执行策略与激活状态带来的不确定性。

### 2.1 执行策略

若 `.\scripts\check.ps1` 被拒绝执行，**不要**降低整机策略。使用进程级绕过：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\check.ps1
```

或完全不使用脚本，逐条执行等价命令（见 §4）。

### 2.2 不使用脚本时的等价命令

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r .\requirements-dev.txt
.\.venv\Scripts\python.exe -m pip install -e . --no-deps
npm ci

.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff format --check .
.\.venv\Scripts\python.exe -m mypy
.\.venv\Scripts\python.exe -m pytest --cov --cov-fail-under=85

npm run lint
npm run format:check
npm run typecheck
npm run test
npm run build
npm run test:e2e
```

`npm run test:e2e` 使用真实 Python 子进程、真实 SQLite 与 Chromium；首次需 `npm run test:e2e:install`。
性能基准运行 `.\.venv\Scripts\python.exe scripts\benchmark_scan.py`（600 文件合成项目、真实 CLI 扫描、峰值内存采样、JSON 报告）；v1.0 基线与 v1.1.6 前后对比见 [`../reports/performance-baseline-v1.0.md`](../reports/performance-baseline-v1.0.md) 与 [`../reports/v1.1.6-scan-performance.md`](../reports/v1.1.6-scan-performance.md)。

## 3. Linux 快速开始（Bash）

```bash
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m pip install -e . --no-deps
npm ci

bash scripts/check.sh
```

Ubuntu 若缺少 `python3-venv`：

```bash
sudo apt-get update && sudo apt-get install -y python3-venv
```

> Linux 上脚本以 `bash scripts/xxx.sh` 方式调用，不依赖文件的执行位，因此从 Windows 检出后同样可用。

---

## 4. 脚本一览

| 目的 | PowerShell | Bash | 主要开关 |
|---|---|---|---|
| 建立环境 | `.\scripts\bootstrap.ps1` | `bash scripts/bootstrap.sh` | `-SkipWeb` / `--skip-web`，`-Recreate` / `--recreate` |
| 开发服务器 | `.\scripts\dev.ps1` | `bash scripts/dev.sh` | `-ApiOnly` / `--api-only`，`-WebOnly` / `--web-only`，`-DataDir` / `--data-dir` |
| 静态检查 | `.\scripts\lint.ps1` | `bash scripts/lint.sh` | `-SkipWeb` / `--skip-web` |
| 测试 | `.\scripts\test.ps1` | `bash scripts/test.sh` | `-CoverageThreshold 85` / `--coverage-threshold 85` |
| 全部闸门 | `.\scripts\check.ps1` | `bash scripts/check.sh` | `-SkipWeb` / `--skip-web` |
| 清理产物 | `.\scripts\clean.ps1` | `bash scripts/clean.sh` | `-All` / `--all`（含 `.venv`、`node_modules`） |

`dev` 脚本同时起 API（`127.0.0.1:8765`）与 Vite（`127.0.0.1:5173`，`/api` 代理到 API），
退出时清理后台进程。端口 8765 与 `apps/web/vite.config.ts` 的代理目标绑定，改一个必须改另一个。

脚本约定：

- 失败即退出非零，不吞错误；
- 不修改机器级配置（执行策略、PATH、注册表）；
- 不下载并执行仓库外的脚本；
- 所有路径使用仓库根相对定位，可在任意当前目录调用。

---

## 5. 依赖管理

### 5.1 Python

| 文件 | 作用 |
|---|---|
| `pyproject.toml` | 元数据、运行时依赖（Pydantic）、可选 `dev` 依赖范围、ruff/mypy/pytest 配置 |
| `requirements-dev.txt` | **全量锁定**的开发工具链；bootstrap、本机验证与恢复后的托管 CI 均从此文件安装 |

安装分两步，确保项目以可编辑方式装上且不重复解析依赖：

```powershell
.\.venv\Scripts\python.exe -m pip install -r .\requirements-dev.txt
.\.venv\Scripts\python.exe -m pip install -e . --no-deps
```

更新流程：

1. 修改 `pyproject.toml` 中的依赖范围；
2. 重新安装并验证测试；
3. 用 `python -m pip freeze --exclude-editable` 重新生成锁定段，保留文件头注释；
4. 在 `CHANGELOG.md` 记录原因。

### 5.2 Node

- `package.json` 使用 `workspaces: ["apps/web", "apps/desktop"]`，Web 与桌面依赖分别装在 `apps/web/package.json` 与 `apps/desktop/package.json`；
- `package-lock.json` 必须提交，本机与恢复后的托管 CI 均使用 `npm ci`；
- Node 主版本由 `.nvmrc` 固定（26 LTS，当前 26.13.1）。

---

## 6. 常见问题

| 现象 | 原因 | 处理 |
|---|---|---|
| `py -3.14 : 找不到` | 本机没有 3.14 | `winget install Python.Python.3.14`，或从 python.org 安装 3.14 x64 |
| `无法加载文件 ... 未对文件进行数字签名` | PowerShell 执行策略 | 用 `-ExecutionPolicy Bypass -File` 进程级运行，勿改整机策略 |
| `npm ci` 报 lockfile 不同步 | `package.json` 与 lock 不一致 | 本地执行 `npm install` 后提交新的 lockfile |
| `pytest` 报缺少模块 | 未安装可编辑包 | `pip install -e . --no-deps` |
| 中文路径导致异常 | 终端编码不是 UTF-8 | PowerShell 执行 `[Console]::OutputEncoding = [Text.UTF8Encoding]::new()` |
| 符号链接相关测试 skipped（`WinError 1314`） | Windows 未开启开发者模式，账户缺少 `SeCreateSymbolicLinkPrivilege` | 管理员 PowerShell 执行一次：`reg add "HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\AppModelUnlock" /t REG_DWORD /f /v AllowDevelopmentWithoutDevLicense /d 1`，重开终端即可（无需长期以管理员运行） |
| `test_posix_paths_are_case_sensitive` skipped | Windows 文件系统大小写不敏感 | 属平台语义，非权限问题；由 Linux 云主机完整测试覆盖，也可用 WSL 复核 |
| 长路径报错（Windows） | 260 字符限制 | 启用系统长路径支持，或将仓库放在更短路径下 |
| `pip install -r` 很慢 | 无本地缓存 | 属正常；托管 CI 恢复后会使用 pip 缓存 |
| `pytest` 结束时打印 `ResourceWarning: unclosed scandir iterator` | pytest 清理 `tmp_path` 时被安全软件/沙箱中断，不是本项目的句柄泄漏 | 用 `--basetemp=build/pytest-tmp` 把临时目录放在仓库内 |
| `tests/e2e` 很慢（约 40 秒） | 每例都要启动真实 Python 子进程与服务 | 开发时用 `pytest -m "not e2e"` 快速循环；提交前跑全量，托管 CI 恢复后也跑全量 |
| `serve` 报端口占用 | 8765 已被占用 | `--port` 换端口；但 Vite 代理固定指向 8765，开发时请保持默认 |

---

## 7. 跨平台约定（开发时需遵守）

1. 路径一律用 `pathlib`，禁止字符串拼接与硬编码 `/`；
2. 外部命令用参数数组调用（`subprocess.run([...], shell=False)`），禁止 shell 字符串拼接；
3. 读写文本显式指定 `encoding="utf-8"`，写入时指定 `newline="\n"` 以避免平台默认换行；
4. 报告与 UI 展示统一正斜杠相对路径；
5. 不假定 `grep`、`sed`、`chmod`、`openssl`、`gmssl` 存在，使用前检测并降级；
6. 不把 `Activate.ps1` 成功作为流程前置条件。

---

## 8. 可选工具（非必需）

| 工具 | 用途 | 说明 |
|---|---|---|
| WSL2 | 在 Windows 上验证 Linux 行为 | 可选；托管 CI 暂停，Linux 云主机已做源码完整测试 |
| Docker | 隔离环境复现 | 可选；不得成为运行前提 |
| PowerShell 7 | 更现代的 shell | 可选；脚本兼容 5.1 |
| VS Code | 编辑体验 | 可选；无项目强绑定配置 |

---

## 9. 实测环境记录

### 9.1 当前工作区（2026-11-26，基于 v1.2.0 开发线）

| 项 | 值 |
|---|---|
| OS | Windows 11 x64 build 26200 |
| CPU / RAM | AMD Ryzen 9 8945HX（16C/32T）/ 31.8 GB |
| Shell | PowerShell 7.6.4 |
| Python | **3.14.10**（`.venv`，满足 `>=3.14`；3.15 未纳入支持矩阵） |
| Node | **v26.13.1**（`.nvmrc` 为 26 LTS） |
| npm | 11.20.0 |
| 测试 | Windows **4,505 passed / 2 skipped**，覆盖率 **85.86%**；Linux 源码复跑 **4,502 passed / 5 skipped**，覆盖率 **85.84%**（Ubuntu 22.04.5 LTS x86_64） |
| Python 3.15 评估 | 3.15.2 隔离 venv 安装 `requirements-dev.txt` 失败：`tree-sitter==0.26.1` 无 cp315 wheel，回退源码编译需 MSVC；3.15 暂不纳入支持矩阵 |
| 前端 | Vitest **38 passed**；ESLint、Prettier、tsc、Vite build 通过 |
| 静态检查 | `ruff check` / `ruff format --check` 287 files 通过；mypy 90 source files 通过 |
| Electron | **45.5.0**；Windows 真实 E2E 1 passed；Linux 在 Xvfb 下补充启动/设置页/退出冒烟通过 |
| 规则 | 规则数量、包版本与夹具状态以 [`../rules-coverage.md`](../rules-coverage.md) 为准 |
| 性能 | 沿用 v1.1.6 基线：600 文件 auto 4.63 s / 91.8 MB，见 [`../reports/v1.1.6-scan-performance.md`](../reports/v1.1.6-scan-performance.md) |

当前检测能力、规则计数与发布状态不在本文复制：检测结果见 [`../reports/algorithm-benchmark-2026-11-24.md`](../reports/algorithm-benchmark-2026-11-24.md)，规则见 [`../rules-coverage.md`](../rules-coverage.md)，阶段与发布见 [`README.md`](README.md)。

### 9.2 v1.1.7（历史记录）

| 项 | 值 |
|---|---|
| OS | Windows 11 x64 build 26200 |
| Python | 3.13.4（`.venv`） |
| Node | v22.23.2（`.nvmrc` 为 22 LTS） |
| 测试 | 1,991 passed / 2 skipped；分支覆盖率 86%（11,276 stmts / 1,158 miss） |
| 前端 | Vitest 27 passed；ESLint、Prettier、tsc、Vite build 通过 |
| 静态检查 | ruff check/format 通过（246 files）；mypy 82 source files |
| 规则 | 10 包 / 143 条 / 262 个检测符号 |
| 性能 | 600 文件 auto：4.63 s / 91.8 MB（串行 4.24 s / 91.1 MB） |
