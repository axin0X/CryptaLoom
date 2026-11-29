# 开发

面向改代码的人：装环境、跑门禁、避开跨平台坑。用法见根目录 [README](../../README.md)，规则写法见[规则开发指南](../rules-authoring.md)。

## 1. 仓库结构

```text
src/cryptaloom/
  cli/            # 命令行入口与子命令
  api/            # FastAPI 应用与路由
  services/       # 扫描、评估、报告编排
  storage/        # SQLite、迁移、备份
  traversal/      # 文件遍历、忽略规则、资源上限
  detection/      # Python / C / C++ / Java 检测器
  semantic/       # 用途、参数与置信度求值
  inventory/      # 依赖清单与 JAR 读取
  graph/          # 资产图与去重资产
  policies/       # PQC / Guomi 策略与规则包
  migration/      # 双目标比较与计划
  validation/     # 验证任务与扫描差异
  report/         # JSON / HTML / SARIF
  cbom/           # CycloneDX 映射与 Schema
  rules/          # 规则模型、加载器、内置规则包
apps/web/         # React + Vite 工作台
apps/desktop/     # Electron 桌面端与自包含安装包配置
rules/            # 内置规则包与最小模板
tests/            # 单元、集成、端到端
benchmarks/       # 人工标注基准集
```

## 2. 环境

<a id="env"></a>

要求 **Python 3.14**、**Node.js 26 LTS**（只在构建 Web / 桌面时需要）。Windows 10/11 x64 或 Ubuntu 22.04+ / Debian 12+。不需要 JDK，也不需要 WSL、Docker 或管理员权限。

### Windows

```powershell
.\scripts\bootstrap.ps1     # venv + 锁定依赖 + 可编辑安装 + npm ci
.\scripts\check.ps1         # 全部门禁
```

手工步骤：

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pip install -e .
npm ci
.\scripts\sync-web.ps1      # 构建 Web 并同步到 src/cryptaloom/web
```

### Linux

```bash
bash scripts/bootstrap.sh
bash scripts/check.sh
```

手工步骤把 `py -3.14` 换成 `python3.14`，其余同上；Web 资源用 `bash scripts/sync-web.sh`。

### 脚本

| 脚本 | 用途 |
|---|---|
| `bootstrap.ps1` / `bootstrap.sh` | 建 venv、装依赖、可编辑安装、`npm ci` |
| `check.ps1` / `check.sh` | ruff、mypy、pytest、ESLint、tsc、Vitest、Vite build |
| `sync-web.ps1` / `sync-web.sh` | 构建 Web 并同步进包内静态目录 |
| `package.py` | 本地产出 wheel、sdist 与安装脚本压缩包 |
| `benchmark_scan.py` | 600 文件合成项目的扫描性能与内存采样 |
| `check_docs_links.py` | 校验文档相对链接与锚点，`--anchors` 一并检查锚点 |

### 依赖

运行时依赖写在 `pyproject.toml`，开发与测试的精确版本锁在 `requirements-dev.txt`。改依赖时两边同步，并跑一次全量测试。3.15 目前装不上：`tree-sitter` 没有 cp315 wheel。

### 常见问题

- **`doctor` 报 Web 资源缺失**：先 `npm ci && npm run build`，再 `sync-web`。
- **pytest 报 `PermissionError` 建不了符号链接**：Windows 需开启开发者模式，或以管理员运行一次；相关用例在无权限时会跳过。
- **mypy 报第三方库无 stub**：在 `pyproject.toml` 的 `[[tool.mypy.overrides]]` 里加模块名，不要放宽全局 strict。
- **Electron 起不来**：先确认 `.venv` 里的 `cryptaloom` 可用，或设 `CRYPTALOOM_BIN` 指向它。

## 3. 本地门禁

```powershell
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff format --check .
.\.venv\Scripts\python.exe -m mypy src
.\.venv\Scripts\python.exe -m pytest --cov=cryptaloom --cov-fail-under=85
npm run lint; npm run typecheck; npm run test; npm run build
```

pytest 全量约 11–12 分钟（4,600 余项），覆盖率下限 85%。改检测器或规则时至少加跑 `tests/unit/test_rule_plugins.py` 与 `tests/integration/test_rule_coverage.py`；改规则包还要跑 `cryptaloom rules validate --fixtures-root .`。

## 4. 跨平台约定

- 路径一律 `pathlib`，不拼字符串分隔符；
- 外部命令用参数数组、`shell=False`，不经过 shell；
- 文本 I/O 显式 `encoding="utf-8"`，写文件用 `newline="\n"`；
- 新增行为要同时能在 Windows 与 Linux 跑，测试里不要假设 POSIX 权限或路径语义；
- 不新增对 WSL、Docker、Git Bash 或管理员权限的硬依赖。

## 5. 质量证据

测试数字随版本变化，本文不复制。当前基线写在 `CHANGELOG.md` 的 `Verification` 段；基准集的标注与分区见 [benchmarks/README](../../benchmarks/README.md)。

## 6. 调用图与传播调试（v1.3）

符号、调用解析和传播的语料多数直接写在测试里，便于同时断言正例、反例和限制原因：

- `tests/unit/test_symbol_extraction.py`：四语言声明、签名、限定名和调用点采集；
- `tests/unit/test_propagation.py`：最多 3 层、固定点、纯透传不建边、冲突降级；
- `tests/unit/test_clang_cross_tu.py`：C/C++ 跨 TU USR、确定性、未证明同名不连边，以及串行/多进程索引一致性；
- `tests/integration/test_graph_build.py`：函数节点属性、调用/传播/资产边、递归和增量重扫；
- `tests/integration/test_api.py::TestGraph`：图查询、方向性影响和错误响应；
- `tests/e2e/core-regressions.spec.ts`：浏览器里点开函数详情、影响链和资产深链。

常用定向命令：

```powershell
.\.venv\Scripts\python.exe -m pytest tests/unit/test_symbol_extraction.py tests/unit/test_propagation.py tests/unit/test_clang_cross_tu.py
.\.venv\Scripts\python.exe -m pytest tests/integration/test_graph_build.py tests/integration/test_api.py -k "graph or impact"
npm run test:e2e -- core-regressions.spec.ts
```

排查影响查询时，先用 CLI 看同一服务层结果，再对照 Web：

```powershell
.\.venv\Scripts\cryptaloom.exe graph impact <function-node-key> --direction both --depth 3
```

`tests/e2e/serve_demo_fixture.py` 会生成 `chain_01 -> chain_00 -> digest_00` 的调用链，供真实 UI 验证函数详情、调用边和关联资产；`serve_ui_smoke.py` 是独立的页面冒烟语料，两者不要混用。