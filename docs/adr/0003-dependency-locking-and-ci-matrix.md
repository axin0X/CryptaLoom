# ADR-0003：依赖锁定与跨平台 CI 矩阵

> **部分被 [ADR-0017](0017-runtime-baseline-2026-11.md) 取代（2026-11-22）：** CI 的 Python 矩阵已从 3.11/3.13 改为 **3.14**，Node 基线改为 **26 LTS**；pip 全量锁定 + npm lockfile 的机制不变。

| 项目 | 内容 |
|---|---|
| 状态 | Accepted |
| 日期 | 2026-11-20 |
| 相关阶段 | P0 |
| 影响范围 | 环境搭建、CI、发布、供应链 |

## 背景

规划要求「固定依赖并提交 lockfile」「CI 至少包含 windows-latest 和 ubuntu-latest」「PR 与发布前都必须运行跨平台测试」「不得要求 WSL/Docker/Git Bash」。P0 必须落地一套：

1. 本机（Windows，无额外工具）可复现；
2. Linux CI 可复现；
3. 依赖升级可审计、不静默漂移。

项目所有者确认：使用 **pip + 全量锁定文件**（不使用 uv / pip-tools）。

## 备选方案

| 方案 | 优点 | 缺点 |
|---|---|---|
| A. `pyproject.toml` 范围依赖 + `requirements-dev.txt` 全量冻结 | 零额外工具；`pip` 原生；CI 与本地完全一致 | 需手工重新生成；不记录哈希 |
| B. uv + `uv.lock` | 锁文件强、安装快、可记哈希 | 需要额外安装 uv；本机未安装；团队需接受新工具 |
| C. pip-tools `pip-compile` | 生成带哈希的 requirements，成熟 | 需额外安装 pip-tools；两层输入文件（.in/.txt）增加维护点 |

## 决策

采用 **方案 A**：

- `pyproject.toml` 保留人类可读的依赖范围（`dependencies`、`optional-dependencies.dev`），供 `pip install -e ".[dev]"` 使用；
- `requirements-dev.txt` 为 CI 与 `scripts/bootstrap` 的唯一安装来源，每行 `==` 精确版本；
- 安装分两步，避免范围解析覆盖锁定版本：
  ```text
  pip install -r requirements-dev.txt
  pip install -e . --no-deps
  ```
- 前端使用 `package-lock.json` + `npm ci`；
- 重新生成流程写入文件头注释，要求保留头部说明。

**CI 矩阵**（`.github/workflows/ci.yml`）：

| Job | OS | 版本 | 内容 |
|---|---|---|---|
| `python` | ubuntu-latest, windows-latest | Python 3.11, 3.13 | ruff check / ruff format --check / mypy / pytest（含 e2e，覆盖率 ≥85%）/ 安装自检 / CLI 冒烟（add → scan → report） |
| `web` | ubuntu-latest, windows-latest | Node 22（`.nvmrc`） | eslint / prettier --check / tsc --noEmit / vitest / vite build |
| `dependencies` | ubuntu-latest | Python 3.13 + Node 22 | `pip-audit -r requirements-dev.txt`、`npm audit --audit-level=critical` |

补充决定：

- **不使用 `continue-on-error`**：任一平台失败即失败，避免「Linux 红、Windows 绿仍发布」；
- 覆盖率阈值 85%，当前实测 96.55%，阈值低于实测以便小幅重构不误伤；
- Dependabot 只提 PR，不自动合并；Python 主版本升级被忽略，必须人工评估。

### 锁定文件必须包含运行时依赖闭包

`pip install -e . --no-deps` 的代价是：**`requirements-dev.txt` 里没有的包，CI 里就没有**。
v0.1 引入 FastAPI / uvicorn 时漏掉了它们（本地 venv 恰好装着，所以本地全绿），
CI 上的表现不是「安装失败」而是：

```
src/cryptaloom/cli/main.py:286: error: Cannot find implementation or library
stub for module named "uvicorn"  [import-not-found]
src/cryptaloom/api/app.py:170: error: Untyped decorator makes function
"cancel_scan" untyped  [untyped-decorator]
```

——因为 `fastapi` 缺失，`app` 退化成未类型化的对象，错误从「导入失败」一路扩散成 20 多个
装饰器报错，指向的位置和真正原因完全无关。

因此规定：

1. `requirements-dev.txt` 是**完整闭包**，运行时依赖（`fastapi`、`uvicorn`、`httpx2` 及其
   传递依赖）同样逐条锁定，不是只锁工具链；
2. 重新生成必须在**干净 venv** 里做（先装旧锁定、再装新增项、再 `pip freeze`），
   不要在开发者那个「什么都装过」的环境里 freeze，否则会把残留包和真实依赖混在一起；
3. 判定「漏锁」的方法：`pip list --not-required` 列出无人依赖的顶层包，逐个确认是工具还是残留；
4. 修改依赖后必须在一个**只有锁定文件**的 venv 里跑一遍 ruff / mypy / pytest，
   这是唯一能复现 CI 的方式。

## 后果

### 正面

- 任何机器上 `bootstrap` 后版本一致，避免「我这能跑」；
- CI 与本地命令完全等价（`scripts/check.*` 就是 CI 的镜像）；
- 供应链检查在 CI 中持续执行，P0 实测 `pip-audit` 与 `npm audit` 均无已知漏洞。

### 负面 / 代价

- 锁定文件无哈希，供应链完整性弱于 pip-tools/uv；缓解措施是 CI 审计 + 依赖范围上限；
- 重新生成需手工执行并保留注释头，存在操作失误风险；
- Windows 与 Linux 各跑一遍前端会消耗 CI 分钟数（P0 规模下可接受）。

### 需要后续处理

- [ ] v1.0 前评估是否切换到带哈希的锁定方案（uv 或 pip-tools），届时新立 ADR
- [ ] v1.0 发布流程加入 `pip download --require-hashes` 或等效校验
- [ ] 引入 Playwright 后评估 E2E 只在一个平台运行的成本取舍

## 验证方式

- Windows 本机：`.\scripts\check.ps1` 全绿（见 v1.0 验收报告）；
- `pip install -r requirements-dev.txt` 在 Python 3.11 与 3.13 上均可解析（CI 矩阵验证）；
- `npm ci` 与 `package-lock.json` 同步（CI 验证）；
- 审计作业：`pip_audit` 输出 "No known vulnerabilities found"，`npm audit` 输出 "found 0 vulnerabilities"。

## 参考

- `docs/archive/PROJECT_PLAN_V1.md` §10.3、§10.4、§11.3
- [`../../requirements-dev.txt`](../../requirements-dev.txt)
- [`.github/workflows/ci.yml`](../../.github/workflows/ci.yml)
