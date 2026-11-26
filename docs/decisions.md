# CryptaLoom 技术决策记录（ADR-0001—ADR-0022）

> **合并说明（2026-11-27）：** 原 `docs/adr/` 下的 22 条决策与模板全文合并到本文件。每项决策保留原时点、状态、理由与后果；新增决策在模板之前追加一节，并继续使用 `ADR-XXXX` 编号与锚点。历史报告与归档不回填最新数字。
>
> 索引中的链接指向本文件锚点；旧路径 `docs/adr/0019-...md` 等已在 [文档索引](README.md) §8 登记合并去向。

## 决策索引

| ADR | 决策 | 状态 |
|---|---|---|
| [ADR-0001](#adr-0001) | ADR-0001：语言与工具链基线 | Accepted（部分被 ADR-0017 取代） |
| [ADR-0002](#adr-0002) | ADR-0002：单一发行包 + src 布局 | Accepted |
| [ADR-0003](#adr-0003) | ADR-0003：依赖锁定与跨平台 CI 矩阵 | Accepted（部分被 ADR-0017 取代） |
| [ADR-0004](#adr-0004) | ADR-0004：用 SQLite 做本地持久化 | Accepted |
| [ADR-0005](#adr-0005) | ADR-0005：本地回环 API + 同构 CLI | Accepted |
| [ADR-0006](#adr-0006) | ADR-0006：规则匹配契约（符号精确匹配 + 证据强度决定状态） | Accepted |
| [ADR-0007](#adr-0007) | ADR-0007：语义判定与受限 C3 数据流 | Accepted |
| [ADR-0008](#adr-0008) | ADR-0008：Crypto Asset Graph 的关系类型与证据边 | Accepted |
| [ADR-0009](#adr-0009) | ADR-0009：独立 PQC 策略层与用途驱动评估 | Accepted |
| [ADR-0010](#adr-0010) | ADR-0010：独立 Guomi 评估、静态证据边界与显式工具探测 | Accepted |
| [ADR-0011](#adr-0011) | ADR-0011：双目标比较与迁移计划作为独立编排层 | Accepted |
| [ADR-0012](#adr-0012) | ADR-0012：验证结果与迁移证据分层 | Accepted |
| [ADR-0013](#adr-0013) | ADR-0013：以 Electron 22 薄壳替代 Tauri 桌面端 | Accepted（部分被 ADR-0015/0017/0022 更新） |
| [ADR-0014](#adr-0014) | ADR-0014：wheel 内嵌 Web、per-user 安装脚本与独立桌面安装包 | Accepted |
| [ADR-0015](#adr-0015) | ADR-0015：Electron 运行时已 EOL 的处置（升级 / 保持可选 / 移除桌面壳） | **Accepted（部分）**（2026-11-22 用户批准“暂停新桌面包发布 + 取消 CI 版本硬断言”；同日按 ADR-0017 升级到 Electron 45.4.1，打包仍暂停） |
| [ADR-0016](#adr-0016) | ADR-0016：v1.0 发布溯源——tag/Release 缺失的处理与分发物绑定 | **Proposed**（草案，等待用户批准；未实施） |
| [ADR-0017](#adr-0017) | ADR-0017：2026-11 运行时基线（Python 3.14 / Node 26 / Electron 45） | Accepted（Electron 补丁基线由 ADR-0022 更新） |
| [ADR-0018](#adr-0018) | ADR-0018：CBOM 目标规范版本与只读映射策略 | Accepted |
| [ADR-0019](#adr-0019) | ADR-0019：恢复 Electron 桌面壳的本地构建与运行（托管打包发布维持暂停） | Accepted（2026-11-24 用户指示恢复桌面壳；同日明确托管 CI/Release 打包发布继续暂停） |
| [ADR-0020](#adr-0020) | ADR-0020：本地 API 请求守卫、备份与桌面生命周期 | Accepted |
| [ADR-0021](#adr-0021) | ADR-0021：Java 字节码解析依赖与无 JVM 的 JAR 读取边界 | Accepted（2026-11-25，v1.4.5） |
| [ADR-0022](#adr-0022) | ADR-0022：v1.5 的 Electron 支持复核与 45.5.0 升级 | Accepted |

## 何时新增 ADR

- 更换核心语言、框架、数据库或解析器；
- 引入新的分发形态（容器、桌面壳、插件市场）；
- 破坏性修改数据模型或数据库 schema；
- 变更隐私/安全默认值（例如默认绑定地址、遥测开关）；
- 变更规则来源策略或合规表述边界。

日常实现细节不写 ADR，写进代码注释或对应文档；ADR 只记录**不可轻易回退**的技术决策。

## 新增流程

1. 在本文件末尾、模板之前追加 `<a id="adr-NNNN"></a>` 与 `## ADR-NNNN：<一句话决策>`，编号递增，不复用或改名；不再新建独立 ADR 文件。
2. 状态先写 `Proposed`，在 PR 中讨论；接受后改 `Accepted`，并同步更新受影响的文档与代码。
3. 在“决策索引”增加一行，链接到 `#adr-NNNN`，状态与正文一致。
4. 若被取代，在原 ADR 顶部标注 `Superseded by ADR-XXXX`，保留原结论与日期，不删除史实。
5. 在 `CHANGELOG.md` 记录影响到用户的决策。

---

<a id="adr-0001"></a>

## ADR-0001：语言与工具链基线

> **部分被 [ADR-0017](#adr-0017) 取代（2026-11-22）：** Python 最低基线改为 **3.14**，当前 CI/支持矩阵只覆盖 **3.14**（3.15 待依赖 wheel 就绪）；Node 26 LTS 与 Electron 45.4.1 见 ADR-0017。本 ADR 的语言选型、Pydantic/FastAPI/TypeScript 等其余决策仍然有效。

| 项目 | 内容 |
|---|---|
| 状态 | Accepted |
| 日期 | 2026-11-20 |
| 相关阶段 | P0 |
| 影响范围 | 全部模块、CI、贡献者环境 |

### 背景

`PROJECT_PLAN_V1.md` §6.1 建议 Python 3.11+（后端/扫描引擎）、FastAPI、Pydantic、SQLite、TypeScript + React + Vite、Tree-sitter、YAML/JSON 规则、pytest/Playwright、GitHub Actions。P0 需要把这些建议固化为**可执行的版本基线**，并核实本机实际可用版本，而不是把某个旧版本号写死。

实测开发环境：Windows 11 x64、Windows PowerShell 5.1、Python 3.13.14、Node v22.22.2、npm 10.9.7、Git 2.55.0（无 Docker / uv / pwsh7）。

### 备选方案

| 方案 | 优点 | 缺点 |
|---|---|---|
| A. Python + TypeScript（规划建议） | 与规划一致；静态分析生态成熟；Windows 安装简单 | 扫描性能不及 Rust |
| B. Rust 核心 + Python 绑定 | 性能与内存安全 | 跨平台编译与分发成本高，P0 无法在纯 Windows 无管理员环境稳定构建 |
| C. Go 单语言后端 + 前端 | 单文件分发 | 规则/策略表达与迭代效率低；偏离规划 |

### 决策

采用 **方案 A**，并锁定以下基线：

| 层 | 选型 | 版本策略 |
|---|---|---|
| 后端语言 | Python | `requires-python = ">=3.11"`；CI 覆盖 3.11 与 3.13 |
| 数据契约 | Pydantic v2 | 运行时唯一依赖，`>=2.9,<3` |
| 打包 | hatchling | 动态版本读取 `src/cryptaloom/__init__.py` |
| 前端语言 | TypeScript | strict + `noUncheckedIndexedAccess` + `exactOptionalPropertyTypes` |
| 前端框架 | React 19 + Vite | lockfile 固定，随 Dependabot 单独评审升级 |
| API | FastAPI | **v0.1 才引入**，P0 不装依赖、不建路由 |
| 数据库 | SQLite | v0.1 引入；P0 无存储 |
| 解析 | Tree-sitter | v0.2 引入，先验证 Windows 预编译轮子可用性（另立 ADR） |
| 测试 | pytest + Vitest + Playwright（v0.5） | P0 只启用前两者 |

明确不引入第二套后端语言（Rust/Go/Java）直到 v1.0 之后重新评估；被扫描目标支持多语言与本项目实现语言无关。

### 后果

#### 正面

- 开发环境零额外系统依赖，`bootstrap` 即可跑通；
- Pydantic 在构造期强制数据不变量，降低「假报告」风险；
- 前端与后端通过 JSON 契约解耦，v0.1 加 API 不需要改数据模型。

#### 负面 / 代价

- Python 大规模扫描性能有限，需要在 v0.1 引入文件数/大小/深度上限；
- 前端依赖主版本更新较快（当前 Vite 8、TypeScript 6），需定期评审升级。

#### 需要后续处理

- [ ] v0.1：引入 FastAPI 与 SQLite 时补 ADR（含迁移框架选择）
- [ ] v0.2：Tree-sitter 语言包在 Windows 的安装验证与降级策略
- [ ] 每次主版本升级在 `CHANGELOG.md` 记录

### 验证方式

`scripts/check.ps1` 在 Windows 本机通过；`.github/workflows/ci.yml` 在 `ubuntu-latest` 与 `windows-latest` 的 Python 3.11/3.13 矩阵通过。

### 参考

- `docs/archive/PROJECT_PLAN_V1.md` §3.1、§6.1、§10
- [开发环境](development/README.md#env)

---

<a id="adr-0002"></a>

## ADR-0002：单一发行包 + src 布局

| 项目 | 内容 |
|---|---|
| 状态 | Accepted |
| 日期 | 2026-11-20 |
| 相关阶段 | P0 |
| 影响范围 | 仓库结构、打包、导入路径、CI |

### 背景

`PROJECT_PLAN_V1.md` §6.3 给出的目录示意是 `apps/cli`、`apps/api`、`packages/core`、`packages/discovery` 等并列结构。该示意对**逻辑分层**是正确的，但若逐个目录都做成独立可安装的 Python 分发包（九个 distribution），在 P0 会带来具体成本：

- 每个包都要有自己的 `pyproject.toml`、版本号与依赖声明；
- 可编辑安装在 Windows 上需要多次 `pip install -e ./packages/xxx`，路径与依赖顺序易错；
- CI 需要矩阵化安装，调试成本高；
- 跨包类型检查需要配置 `mypy_path` 与 `PYTHONPATH`，否则 IDE 与 CI 行为不一致；
- 版本发布时要同步九个包的版本号。

同时，规划 §6.3 明确允许「Agent 可以根据工具链调整细节，但必须保持清晰的模块边界」。

### 备选方案

| 方案 | 优点 | 缺点 |
|---|---|---|
| A. 单一 distribution + `src/cryptaloom/<layer>` | 一次安装；边界由分包与 review 保证；IDE/mypy 开箱可用 | 所有层共享一个版本号；需要人工守住边界纪律 |
| B. 九个独立 distribution（真正的 monorepo 包） | 物理隔离强，可独立发布 | 安装/CI/类型检查复杂度显著上升，P0 收益不足 |
| C. 平铺单文件 `main.py` | 最简单 | 直接违反「禁止所有逻辑堆进单个 main.py」 |

### 决策

采用 **方案 A**：

```text
src/cryptaloom/
├── core/        # 已实现（P0）
├── discovery/   # 空包边界
├── semantic/
├── inventory/
├── policies/
├── migration/
├── validation/
├── adapters/
├── api/
└── cli/
```

约定：

1. **一个** `pyproject.toml`、**一个**版本号（`src/cryptaloom/__init__.py`）、**一个** `py.typed`；
2. 子包名与规划中的逻辑层一一对应，禁止在子包内反向 import 上层（`core` 永不 import `discovery`）；
3. 跨层交互通过 `core` 中的数据契约或显式接口传递，不直接调用对方内部实现；
4. 前端仍为独立 workspace（`apps/web`），因为它使用完全不同的工具链；
5. 若未来某一层需要独立发布（例如规则 SDK），届时新立 ADR 拆包。

### 后果

#### 正面

- `pip install -e .` 一次完成，Windows 与 Linux 行为一致；
- mypy strict 与 ruff 的 import 规则可以覆盖全部子包；
- CI 简单，矩阵只需覆盖 Python 版本与 OS。

#### 负面 / 代价

- 无法按层独立发版或独立锁定依赖；
- 层间边界依赖代码评审与 import 规则（当前 ruff 未启用 `flake8-tidy-imports` 的禁止规则，后续可加）；
- 打包体积随层增加一起增长（对本地工具影响可忽略）。

#### 需要后续处理

- [ ] v0.4 若引入 SQLite 迁移，评估 `inventory` 是否需要独立依赖（如 Alembic）
- [ ] 评估启用 `flake8-tidy-imports` 或自定义 CI 脚本检查跨层 import 方向
- [ ] 若规则 SDK 对外开放，重新评估拆包

### 验证方式

- `python -c "import cryptaloom.discovery"` 成功且 `LAYER_STATUS == "p0-placeholder"`（见 `tests/unit/test_package.py`）；
- `pip install -e . --no-deps` 在 Windows 与 Linux CI 均成功；
- `python -m cryptaloom --version` 输出与包版本一致。

### 参考

- `docs/archive/PROJECT_PLAN_V1.md` §6.2、§6.3
- [`../architecture/overview.md`](architecture/overview.md) §4

---

<a id="adr-0003"></a>

## ADR-0003：依赖锁定与跨平台 CI 矩阵

> **部分被 [ADR-0017](#adr-0017) 取代（2026-11-22）：** CI 的 Python 矩阵已从 3.11/3.13 改为 **3.14**，Node 基线改为 **26 LTS**；pip 全量锁定 + npm lockfile 的机制不变。

| 项目 | 内容 |
|---|---|
| 状态 | Accepted |
| 日期 | 2026-11-20 |
| 相关阶段 | P0 |
| 影响范围 | 环境搭建、CI、发布、供应链 |

### 背景

规划要求「固定依赖并提交 lockfile」「CI 至少包含 windows-latest 和 ubuntu-latest」「PR 与发布前都必须运行跨平台测试」「不得要求 WSL/Docker/Git Bash」。P0 必须落地一套：

1. 本机（Windows，无额外工具）可复现；
2. Linux CI 可复现；
3. 依赖升级可审计、不静默漂移。

项目所有者确认：使用 **pip + 全量锁定文件**（不使用 uv / pip-tools）。

### 备选方案

| 方案 | 优点 | 缺点 |
|---|---|---|
| A. `pyproject.toml` 范围依赖 + `requirements-dev.txt` 全量冻结 | 零额外工具；`pip` 原生；CI 与本地完全一致 | 需手工重新生成；不记录哈希 |
| B. uv + `uv.lock` | 锁文件强、安装快、可记哈希 | 需要额外安装 uv；本机未安装；团队需接受新工具 |
| C. pip-tools `pip-compile` | 生成带哈希的 requirements，成熟 | 需额外安装 pip-tools；两层输入文件（.in/.txt）增加维护点 |

### 决策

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

#### 锁定文件必须包含运行时依赖闭包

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

### 后果

#### 正面

- 任何机器上 `bootstrap` 后版本一致，避免「我这能跑」；
- CI 与本地命令完全等价（`scripts/check.*` 就是 CI 的镜像）；
- 供应链检查在 CI 中持续执行，P0 实测 `pip-audit` 与 `npm audit` 均无已知漏洞。

#### 负面 / 代价

- 锁定文件无哈希，供应链完整性弱于 pip-tools/uv；缓解措施是 CI 审计 + 依赖范围上限；
- 重新生成需手工执行并保留注释头，存在操作失误风险；
- Windows 与 Linux 各跑一遍前端会消耗 CI 分钟数（P0 规模下可接受）。

#### 需要后续处理

- [ ] v1.0 前评估是否切换到带哈希的锁定方案（uv 或 pip-tools），届时新立 ADR
- [ ] v1.0 发布流程加入 `pip download --require-hashes` 或等效校验
- [ ] 引入 Playwright 后评估 E2E 只在一个平台运行的成本取舍

### 验证方式

- Windows 本机：`.\scripts\check.ps1` 全绿（见 v1.0 验收报告）；
- `pip install -r requirements-dev.txt` 在 Python 3.11 与 3.13 上均可解析（CI 矩阵验证）；
- `npm ci` 与 `package-lock.json` 同步（CI 验证）；
- 审计作业：`pip_audit` 输出 "No known vulnerabilities found"，`npm audit` 输出 "found 0 vulnerabilities"。

### 参考

- `docs/archive/PROJECT_PLAN_V1.md` §10.3、§10.4、§11.3
- [`../../requirements-dev.txt`](../requirements-dev.txt)
- [`.github/workflows/ci.yml`](../.github/workflows/ci.yml)

---

<a id="adr-0004"></a>

## ADR-0004：用 SQLite 做本地持久化

- 状态：Accepted
- 日期：2026-11-20
- 相关：PROJECT_PLAN §7、§10.1、§11.1；ADR-0005

### 背景

v0.1 需要保存项目、扫描运行记录和扫描条目（文件清单），并且必须满足：

1. **零外部依赖**：用户装完 `cryptaloom` 就能用，不需要另起数据库服务；
2. **单机单用户**：数据是本机的审计资产，不是多人共享的协作数据；
3. **可移植**：备份 = 拷一个文件，卸载 = 删一个文件；
4. **不能锁住用户的项目**：被审计的代码库是不可信输入，工具不得往里写文件（§10.1）；
5. **Windows 与 Linux 行为一致**（§10.4）。

候选方案：SQLite、内嵌键值库（如 `shelve`/LMDB）、JSON 文件、PostgreSQL。

### 决策

用 **SQLite**（Python 标准库 `sqlite3`，不引入 SQLAlchemy 或 Alembic），数据库文件位于用户数据目录：

| 平台 | 路径 |
|---|---|
| Windows | `%LOCALAPPDATA%\CryptaLoom\cryptaloom.sqlite3` |
| Linux | `$XDG_DATA_HOME/cryptaloom/` 或 `~/.local/share/cryptaloom/` |
| macOS | `~/Library/Application Support/CryptaLoom/` |

可用 `CRYPTALOOM_DATA_DIR` 或 `--data-dir` 覆盖。

具体约束：

#### 1. 短连接，而不是长连接

每次工作单元开一个新连接，用完即关（`Database.connect()`），所有写操作走 `Database.transaction()`。

原因很具体：Windows 上只要还持有连接，文件就带锁，`cryptaloom data clear --purge-file` 会失败；而"删不掉自己的数据库"是最难解释给用户的一类 bug。代价是每次操作多一点开销，在本地单用户场景下无法感知（本项目实测 275 个测试 55 秒完成，含 20 个真实子进程 E2E）。

#### 2. WAL + `busy_timeout` + `foreign_keys=ON`

```python
conn.execute("PRAGMA foreign_keys = ON")
conn.execute("PRAGMA busy_timeout = 5000")
conn.execute("PRAGMA journal_mode = WAL")
```

WAL 让正在写的扫描不阻塞 UI 读取（§12 v0.1「扫描过程不应让界面假死」）；`busy_timeout` 把"database is locked"从随机异常变成最多 5 秒的等待；`foreign_keys=ON` 保证删除项目时扫描记录级联删除，而不是留孤儿行。

#### 3. 迁移写在 Python 里，不是 `.sql` 文件

`src/cryptaloom/storage/migrations.py` 用 `Migration(version, name, statements)` 元组列表描述 schema，由 `Database.migrate()` 在 `schema_migrations` 表上按版本号顺序应用。

放弃 `.sql` 文件的理由：wheel 安装时数据文件要在 `pyproject.toml` 里声明 package data，路径解析在 zipimport/可编辑安装/frozen 三种形态下各不相同——这是"能跑通开发机、装到用户机器上报 `FileNotFoundError`"的经典来源。把 DDL 放进 Python 模块，迁移随代码走，不存在找不到文件的情况。

规则：
- **只向前**，版本号连续，不复用；
- 每个迁移在一个事务里执行，失败整体回滚，不留半成品 schema；
- 数据库版本 **高于** 本构建支持的上限时直接报错并要求升级工具，而不是继续用（新版 schema 上跑旧代码会静默写坏数据）。

#### 4. 只删行，不依赖删文件

`data clear` 用 `DELETE FROM ...` 清空四张表后 `VACUUM`，而不是删库重建：别的进程可能还开着连接，删文件会让它"复活"一个半删状态的库。`VACUUM` 必须在事务**外**执行（SQLite 不允许），因此实现里刻意分成两步。

### 后果

**得到的好处**

- 安装即用，无服务、无端口、无凭据；
- 事务语义让"扫描失败"不会留下写了一半的记录；
- 备份与迁移就是拷一个文件；
- 查询能力足够支撑 v0.2 之后的证据检索和聚合（`scan_entries` 已按 `scan_id` + `entry_type` 建索引）。

**承担的成本**

- 写入串行化：并发扫描靠应用层排队（v0.1 每个项目一次一个扫描），不是数据库解决；
- 无跨进程通知：UI 靠轮询 `GET /api/scans/{id}`，后续若要实时刷新再加 SSE，不动存储层；
- 需要自己写迁移执行器并维护版本连续性（见 `LATEST_VERSION` 与迁移单测）。

**明确不做的事**

- 不引入 ORM：schema 只有四张表，SQL 集中在一个文件里比一层映射更好读、更好解释；
- 不做自动降级：schema 版本超前时立刻失败并提示升级；
- 不在项目目录里放任何文件：被扫描的代码库可能只读，也可能是别人的仓库。

### 相关实现

- `src/cryptaloom/core/config.py`：数据目录解析（含 `CRYPTALOOM_DATA_DIR`）
- `src/cryptaloom/storage/migrations.py`：迁移定义与 `LATEST_VERSION`
- `src/cryptaloom/storage/db.py`：连接、事务、迁移执行、清库
- `src/cryptaloom/storage/repositories.py`：唯一写 SQL 的地方
- `tests/unit/test_migrations.py`、`tests/integration/test_repositories.py`

---

<a id="adr-0005"></a>

## ADR-0005：本地回环 API + 同构 CLI

> **2026-11-25 补充：** [ADR-0020](#adr-0020) 在本文“回环默认值 + 无认证”的基础上增加 Host/Origin 请求守卫：非回环 Host 与跨站不安全方法返回 403，健康检查带 `service=cryptaloom`，并补齐数据库备份与活动扫描删除保护。本文关于“无 CORS 头等于任意网页不能读取”的简化表述以 ADR-0020 为准；CORS 只限制读取，不阻止跨站写请求。
>
> **打包补充（v1.1.7 起）：** wheel 已通过 `hatch_build.py` 包含 `cryptaloom/web`，不再只提供 API；源码树仍优先使用 `apps/web/dist`。§5 的历史描述保留为 v0.1 决策背景。

- 状态：Accepted（由 ADR-0020 补充）
- 日期：2026-11-20
- 相关：PROJECT_PLAN §9、§11.1；ADR-0004

### 背景

v0.1 要同时提供命令行和网页界面。两者看到的数据必须一致，且都必须满足 §11.1 的隐私边界：

- 工具默认不联网，不上传任何代码或元数据；
- 没有账号体系，也没有"远端服务"这个概念；
- 被扫描的代码可能包含未公开的算法实现，泄漏后果由用户承担。

一种常见做法是让 Web UI 直接读写数据库（同进程桌面壳）。另一种是做一个真正的服务端 + 客户端分离。

### 决策

**FastAPI 应用 + 只绑定回环地址的本地 HTTP 服务**，CLI 与 Web UI 共用同一套 service 层。

#### 1. 只有一个能力实现，两个入口

`services/` 层（`ProjectService`、`ScanService`、`build_summary`）是唯一实现。`cli/main.py` 和 `api/app.py` 都只是薄适配器：

| 能力 | CLI | HTTP |
|---|---|---|
| 注册项目 | `cryptaloom project add <path>` | `POST /api/projects` |
| 扫描 | `cryptaloom scan <project_id>` | `POST /api/projects/{id}/scans` |
| 报告 | `cryptaloom report <scan_id>` | `GET /api/scans/{id}` |
| 清库 | `cryptaloom data clear --yes` | `POST /api/admin/clear-data` |

**API 不能比 CLI 多做事**。这条约束是可验证的：`tests/integration/test_api.py` 与 `tests/integration/test_cli.py` 覆盖同一组操作，任何一侧新增能力都会让另一侧显得不完整，从而在评审中被发现。

#### 2. 默认绑定 `127.0.0.1`，公开绑定必须显式且告警

`serve` 的 `--host` 默认 `127.0.0.1`。用户改成 `0.0.0.0` 时，CLI 在启动前打印：

```
WARNING: binding to 0.0.0.0 exposes project metadata and scan results to the network.
CryptaLoom has no authentication. Use 127.0.0.1 unless you understand the risk.
```

不阻止，但必须说出来。`is_loopback()` 显式识别 `localhost`、`::1`、`[::1]`、`127.*` 与 `0:0:0:0:0:0:0:1`——不靠"字符串里有没有 127"这种巧合。

放弃的做法：加一个 token 认证。在没有账号体系、没有 TLS、没有用户模型的前提下，token 只会让"其实没有防线"这件事看起来像有防线。诚实的做法是默认不可达 + 明确告警。

#### 3. 域异常 → HTTP 状态码的单一映射

`api/app.py` 用一组 `exception_handler` 把域异常翻译成状态码，路由里不写 `try/except`：

| 异常 | 状态码 | 含义 |
|---|---|---|
| `NotFoundError` | 404 | 项目 / 扫描不存在 |
| `ConflictError` | 409 | 路径已注册、扫描已终结、未知设置键 |
| `ConfigurationError` | 400 | 路径不存在、不是目录、设置值形状非法 |
| 其他 `CryptaLoomError` | 400 | 其余可预期的域错误 |
| `StorageError` | 500 | 数据库不可用 |

好处是 CLI 与 API 对同一个失败给出同一个**语义**（CLI 映射到 0/1/2/3/4 退出码），且新增路由不会忘记处理错误。

#### 4. 崩溃恢复在启动时完成

`create_app()` 一建立就调用 `scan_service.recover_interrupted()`：上一次进程被杀掉留下的 `queued`/`running` 行被标记为 `failed` 并写明原因。UI 因此永远不会显示一个"永远跑不完的扫描"。

#### 5. 静态资源：找到就挂，找不到就说清楚

`default_static_dir()` 在源码检出里找 `apps/web/dist`；wheel 安装没有这个目录，此时 API 单独运行，CLI 打印如何构建前端。不把前端构建产物塞进 Python wheel——那会让 Python 版本与前端版本互相绑死，且体积翻倍。

### 后果

**得到的好处**

- 一套逻辑，两个入口，不会漂移；
- 开发时 UI 通过 Vite 代理 `/api` 打到真实服务（`scripts/dev.sh` / `dev.ps1`），不是 mock；
- 生产/日常使用时 `cryptaloom serve` 同时提供 API 和已构建的 UI，单进程单端口；
- 服务可以被 curl 直接驱动，脚本化不需要额外工具。

**承担的成本**

- 需要处理端口占用（用户可 `--port`）；
- 无认证，因此必须坚持回环默认值——这是一条**不能靠代码自动保证**的纪律，只能靠告警 + 文档 + 评审；
- 前后端各有一套类型定义（`core/models.py` 与 `apps/web/src/types.ts`），需要人工同步；v0.2 若接口继续变复杂，再考虑从 OpenAPI 生成。

**明确不做的事**

- 不做多用户/多租户；
- 不做远程扫描（"扫一下这台机器上的代码"是把工具变成服务的分界线，不在本项目范围内）；
- 不引入前端状态管理库：四个页面 + `useAsync` 已经够用。

### 相关实现

- `src/cryptaloom/api/app.py`、`api/schemas.py`
- `src/cryptaloom/cli/main.py`（退出码约定见模块 docstring）
- `apps/web/vite.config.ts`（`/api` 代理）
- `tests/integration/test_api.py`、`tests/integration/test_cli.py`、`tests/e2e/test_cli_workflow.py`

---

<a id="adr-0006"></a>

## ADR-0006：规则匹配契约（符号精确匹配 + 证据强度决定状态）

### 标题

`ADR-0006：规则只做符号级精确匹配，匹配方式由语言决定，结论强度由证据决定而不是由规则声明`

| 项目 | 内容 |
|---|---|
| 状态 | Accepted |
| 日期 | 2026-11-20 |
| 决策者 | 架构 / 检测（v0.2） |
| 相关阶段 | v0.2 |
| 影响范围 | `rules/`、`detection/`、`core/enums.py`、`core/models.py`、规则包作者的工作方式、报告与 UI 措辞 |

### 背景

v0.2 第一次真正"识别密码 API"。这一步决定了整个产品后续所有结论的可信度，因此必须在写第一条规则之前定下契约，否则后面每加一条规则都在重新定义"什么算发现"。

四个约束同时存在：

1. **任务书要求**（`PROJECT_PLAN_V1.md` §12 v0.2）：仅字符串线索只能标为 candidate，不能算作已确认调用；不得为了扩大命中数量而写宽泛正则。
2. **Python 与 C/C++ 的语法差异极大**：Python 有 import 绑定与别名（`import hashlib as h`、`from hmac import new as m`），C/C++ 只有 `#include` 与裸函数名。
3. **命中量的诱惑**：裸名匹配（`sign`、`md5`）在任何真实项目里都会产生海量命中，看起来"覆盖很好"，实际是噪声。
4. **跨平台**：Windows 与 Linux 必须给出一致结果，不能依赖某个平台的解析器特性。

### 备选方案

| 方案 | 优点 | 缺点 | Windows/Linux 影响 |
|---|---|---|---|
| A. 正则/字符串搜索 | 实现最快，无解析器依赖，跨语言统一 | 注释、字符串、变量名全命中；无法区分同名局部函数；命中量与"覆盖度"完全脱钩 | 无差异（也意味着无意义） |
| B. 符号级精确匹配 + 按语言分别实现 | 有语法结构支撑；别名可解析；可解释（每条命中都有 AST 节点） | 需要两套检测器与两个解析器；有已知漏报（宏、函数指针） | Tree-sitter 在两平台行为一致，需锁定版本 |
| C. 全量语义分析（类型推断 + 调用图） | 能判断用途与参数，接近 C3 | v0.2 工作量不现实，且会在没有测试的情况下产出强结论 | 无平台差异，但风险最高 |
| D. 引入现成 SAST 引擎（Semgrep 等） | 规则生态成熟 | 引入外部规则语言与运行时依赖；规则来源与合规表述不可控 | 依赖外部二进制/解释器 |

### 决策

选择 **B**，并把约束写进类型系统而不是文档里：

1. **`symbols` 是精确符号，不是模式**。Python 用完整限定名（`hashlib.md5`、`Crypto.Cipher.AES.new`），C/C++ 用裸函数名（`EVP_DigestSignInit`）。禁止 `*`、`|`、正则字段——`test_rules_never_declare_a_pattern_or_regex` 会拒绝。
2. **新增枚举 `MatchKind`** 把匹配方式显式化：
   - `qualified_call`（仅 Python）：解析 import 别名表后与限定名比较；
   - `call`（仅 C/C++）：与 `call_expression` 的函数名比较。
   跨语言误用在 `RuleDefinition._check_match_kind` 里直接抛错，规则包加载即失败。
3. **结论强度由证据决定，不由规则声明**（`detection/engine.py` 的置信度策略表）：
   - 解析成功 + 规则封顶 ≥C2 → `confirmed_static`/C2/`AST_CALL`
   - 规则封顶为 C1，或文件带语法错误 → `candidate`/C1/`AST_CALL`
   - 文件完全未解析（仅记号匹配）→ `candidate`/C0/`SOURCE_TEXT`
   `Finding` 模型拒绝 `degraded=True` 与其他任何组合；引擎的 `_MAX_STATIC_CONFIDENCE_RANK = 2` 使本版不可能产出 C3/C4。
4. **未导入的名字保持原样**。`padding.PSS()` 在 `padding` 未导入时不算命中——"看起来像某个库的类"不是证据。

不选 A 的理由：它无法满足约束 1，且会把"命中数量"变成优化目标，而这恰恰是任务书禁止的。
不选 C 的理由：v0.2 没有测试集支撑 C3，产出强结论比产出弱结论更危险。
不选 D 的理由：外部规则语言会把"规则来源可核查"这条底线交给第三方，且离线/隐私默认值要重新论证。

### 后果

#### 正面

- 每条命中都可追溯到「文件 + 行 + 符号 + 规则」，报告里的每一行都能被人肉复核。
- 命中的**语义分歧被显式表达**：`confirmed_static` 与 `candidate` 在数据库、API、CLI、UI 四处语义一致。
- 规则作者无法通过改匹配方式"提高命中率"——这条路在模型层就封死了。
- 已知漏报（宏、函数指针、接收者方法）是可枚举、可测试、可写进文档的，而不是"未知的准确率问题"。

#### 负面 / 代价

- 两套检测器要各自维护；Python 的 import 别名表需要处理函数内 import、相对导入、冲突别名（记为 ambiguous 并放弃解析）。
- 相比字符串搜索，命中量会明显偏低。这是**有意的**：宁可少报，不可错报。
- C/C++ 侧必须接受三类固有漏报（宏别名、函数指针、`#include` 来源不可知）与一类固有误报（同名自研函数）。**v1.2 更新（2026-11-23）**：宏别名与函数指针中的可证明子集（同文件函数式单层宏、局部已知符号赋值指针）已收窄为命中，剩余不可证明子集仍按本 ADR 保守静默；`#include` 来源不可知不变。

#### 需要后续处理

- 参数流与调用图解锁 C3 时，必须新增 ADR 说明"什么证据才够 C3"，不得直接放宽 `_MAX_STATIC_CONFIDENCE_RANK`。v0.3 的受限局部绑定方案已由 [ADR-0007](#adr-0007) 定义。
- 宏展开（若引入预处理器）会改变漏报边界，需同步更新 `docs/detection-boundaries.md` §10 与夹具登记值。**v1.2 已引入受限展开通道**（非通用预处理器），边界与夹具登记值已同步更新。
- 每新增一种语言，必须回答"该语言的 `MatchKind` 是什么"，不允许复用另一种语言的直觉。

---

<a id="adr-0007"></a>

## ADR-0007：语义判定与受限 C3 数据流

### 标题

`ADR-0007：语义结论由按 rule_id 精确匹配的求值器产生；C3 只由同一作用域内可证明的局部绑定解锁`

| 项目 | 内容 |
|---|---|
| 状态 | Accepted |
| 日期 | 2026-11-20 |
| 决策者 | 架构 / 检测 / 语义（v0.3） |
| 相关阶段 | v0.3 |
| 影响范围 | `core/enums.py`、`core/models.py`、`detection/`、`semantic/`、`storage/`、API、Web UI、规则包 |
| 前置决策 | [ADR-0006](#adr-0006) |

### 背景

ADR-0006 固定了 v0.2 的匹配契约：符号级精确匹配，证据强度决定状态，静态扫描最高 C2。它同时留下一个条件：v0.3 解锁 C3 前必须新增 ADR 说明什么证据才够。

v0.3 的任务是在不退回文本匹配的前提下回答「这个调用在做什么」：RSA 签名与加密、ECDSA 与 ECDH、SM2 签名/加密/密钥交换必须分开；无法判断时必须 `unknown` 并记录限制。直接放宽匹配（例如给裸 `sign` 建规则）或用变量名猜用途都会破坏 ADR-0006 建立的信噪比。

### 备选方案

| 方案 | 优点 | 缺点 | 结论 |
|---|---|---|---|
| A. 保留 C2 上限，只给 API 加用途标签 | 最安全，改动小 | `private_key.sign()` 与 `public_key.verify()` 无法区分；任务书关键用途区分做不到 | 否决 |
| B. 按裸方法名建规则（`sign`、`verify`） | 覆盖看起来最高 | 任何对象的同名方法都会命中，正好违反 ADR-0006 | 否决 |
| C. 全程序类型推断 + 调用图 | 理论上最完整 | 跨平台成本高；缺少测试证据就会产出不可靠的强结论；v0.3 范围外 | 暂缓 |
| D. 受限局部数据流 + 内部伪符号 | 能区分关键用途；每条 C3 都能给出工厂调用依据；边界可枚举 | 只覆盖同一作用域内的已知工厂绑定，其他接收者仍漏报 | 采用 |

### 决策

1. **语义求值按 `rule_id` 精确匹配。** `semantic/evaluator.py` 不搜索源码文本，只读取检测器提供的 `Hit.arguments`、`Hit.receiver`、`Hit.context`，并把依据写入 `semantic_basis`。
2. **用途与操作分两根受控轴。** `UsageType` 保留细粒度库存词表；新增 `OperationType` 作为客户端统一分组轴。`unknown` 是一等答案，不由名字推导。
3. **参数必须保留来源。** `ArgumentKind` 区分字面量、嵌套调用、常量、变量、表达式、省略与未知；变量和表达式只能产出 `unknown_reason`，不能变成看似确定的值。敏感参数不保留源表达式。
4. **C3 的准入条件非常窄。** 只有同时满足以下条件才产生 C3：
   - 规则声明 `confidence_requirement: C3` 且 `evidence_requirements` 包含 `DATA_FLOW`；
   - 文件解析成功；
   - 检测器证明接收者在**同一作用域**内由已知 RSA/EC 私钥工厂赋值，或由该私钥的 `.public_key()` 派生；
   - 重复赋值导致目标不唯一时不猜。
   否则即使规则封顶 C3，也降为 C2/`AST_CALL`。
5. **内部伪符号不是公开正则。** 例如 `crypto.rsa.private_key.sign` 只在局部绑定被证明后由检测器发出；用户不能通过规则文件声明它来扩大命中面。
6. **三轴分离。** `confidence_level`、`finding_status`、`review_status` 独立语义字段。未知语义字段触发 `needs_review`，但不把已确认调用降级。
7. **静态扫描不产生 C4。** C4 保留给 `RUNTIME_TRACE` 或 `TEST_RESULT`；固定限制句写入每条 finding。
8. **持久化前向兼容。** 迁移 v3 增加 `operation`、`parameters`、`semantic_basis`、`unknown_fields`、`evidence_types` 与两个索引，不改写历史 finding 的其它字段。

### 后果

#### 正面

- RSA sign/verify/encrypt/decrypt、ECDSA/ECDH、SM2 五种用途都有可测试、可解释的互斥判定。
- C3 增长的每一步都有明确依据：哪条工厂调用产生接收者、哪个实参产生参数。
- 参数变量不会伪装成字面量；摘要算法不会冒充签名算法。
- 每条语义结论都带依据和限制，UI 可以直接展示，复核者无需反推规则实现。

#### 负面 / 代价

- 规则数量从 70 增至 81，其中 7 条是仅在局部绑定成立时触发的伪符号规则；规则作者必须理解绑定边界。
- 跨函数、全局、属性链上的调用仍漏报；这些漏报是有意的，并写入 `docs/detection-boundaries.md`（§11 与附录 A）。
- 语义求值器按 `rule_id` 分支，新增调用形态时需要同步增加针对性测试，不能靠通用正则扩展。
- 数据库 schema 升到 v3；旧版本引擎无法读取新字段，由版本闸门拒绝。

#### 需要后续处理

- 若要追踪跨函数封装链、类字段或返回值传播，必须新增 ADR 定义完整数据流边界，并扩展测试矩阵；不得直接放宽局部绑定条件。
- 运行时证据接入时才讨论 C4 的采集与审计格式。
- 去重资产模型与依赖图属于 v0.4+，本决策不改变 `findings` 仍是命中条目的事实。

### 增补（2026-11-21，v0.3 加固）

本决策的三轴模型不变，补充两个已判定值：

1. **`not_applicable`**：该 API 不选择具体算法（熵源、TLS 上下文），与 `unknown` 不同；它不进入 `unknown_fields`，也不强制 `needs_review`。
2. **`OperationType.CONFIGURATION`**：构造参数对象的调用（PSS/OAEP/PKCS1v15/ECDSA/`Cipher`/`AES.new`）不冒充 sign/encrypt；方向与执行仍由后续调用证明。

这两项不改变 schema，也不引入 v0.4 的资产图或评估逻辑；规则总数在该次加固后为 98（69 检测 / 21 算法 / 8 库）。

---

<a id="adr-0008"></a>

## ADR-0008：Crypto Asset Graph 的关系类型与证据边

### 标题

`ADR-0008：项目级资产图使用稳定节点/边 ID；依赖声明、链接线索与已确认调用是不同关系，不得相互升级`

| 项目 | 内容 |
|---|---|
| 状态 | Accepted |
| 日期 | 2026-11-21 |
| 决策者 | 架构 / 检测 / 存储（v0.4） |
| 相关阶段 | v0.4 |
| 影响范围 | `core/enums.py`、`core/models.py`、`inventory/`、`storage/migrations.py`、`services/`、CLI、API |
| 前置决策 | [ADR-0006](#adr-0006)、[ADR-0007](#adr-0007) |

### 背景

v0.3 能回答「这个 API 调用在做什么」，但仍把每次扫描的命中当作独立条目。v0.4 的任务是建立
软件包依赖、代码模块、密码库与 API 之间的关系，并支持从算法追到源码位置。最容易犯的错误是
把「`cryptography` 出现在 requirements.txt」当成「项目使用 cryptography 的 RSA 签名」：前者
只是可安装依赖，后者需要确认调用点。图模型必须在类型层面阻止这种升级。

同时，清单格式差异很大：Python/Node 的锁文件与 C/C++ 的 CMake/Makefile 产生不同强度的线索；
`setup.py` / `conanfile.py` 如果执行会违反「不运行被扫描代码」的硬约束。

### 备选方案

| 方案 | 优点 | 缺点 | 结论 |
|---|---|---|---|
| A. 单一 `DEPENDS_ON` 边，依赖即使用 | 实现最简单，图很小 | 把「声明」误报成「使用」，直接违反任务书负向断言 | 否决 |
| B. 只记录已确认 API 调用，不解析清单 | 无误报 | 无法回答包/库/模块关系，也看不到未调用依赖 | 否决 |
| C. 关系分型 + 每条边带证据 + 确认调用才建算法节点 | 语义可审计；依赖/链接/调用各自可查；负向测试可写 | 图比单一关系大；需要清单解析器和完整性校验 | 采用 |
| D. 全量调用图 / 包依赖传递闭包 | 理论上更完整 | 跨文件解析成本高，锁文件常不提供父依赖，强推会造假边 | 暂缓 |

### 决策

1. **节点类型固定为七类**：`project`、`module`、`source_file`、`package`、`library`、`api`、
   `algorithm`。`module` 由扫描路径的父目录推导，不冒充构建系统模块；`CryptoAsset` 不在 v0.4
   落库，避免把图节点直接叫作去重资产。
2. **关系必须分型**：`contains`、`depends_on`、`link_hint`、`provides_library`、`calls_api`、
   `uses_library`、`implements_algorithm`。名称分别回答「归属/声明/链接线索/包名关联/调用/库归属/算法语义」。
3. **确认调用是算法节点的唯一入口**：只有 `Finding.is_confirmed` 才能产生 `calls_api`、
   `uses_library`、`implements_algorithm`。`depends_on` 与 `link_hint` 不得产生 `algorithm` 节点，
   也不得生成 `rule_id`。模型构造器拒绝没有 `rule_id` 的 API 边。
4. **每条边自带证据**：`evidence_type` + `source_uri` + 可选 `location` + `limitations`。
   依赖边使用 `DEPENDENCY_MANIFEST`，源码边使用 `AST_CALL`，路径归属使用 `SOURCE_TEXT`。
5. **项目级增量图**：`node_id = stable_id("nod", project_id, kind, key)`；
   `edge_id = stable_id("edg", project_id, relation, source, target, source_uri, path, line, rule_id)`。
   每次扫描 upsert 稳定 ID，保留 `first_seen_scan_id`，删除本次未出现的旧边/旧节点，避免重复边。
6. **完整性前置**：`validate_graph` 去重、丢弃悬空端点、DFS 检测环并丢弃闭环边、执行
   `max_nodes=4000` / `max_edges=8000` 限额。任何丢弃/截断都写入 warnings，不静默。
7. **清单解析只读数据**：支持 Python pyproject/requirements/poetry.lock/Pipfile/Pipfile.lock/setup.cfg，
   Node package.json/package-lock/npm-shrinkwrap/pnpm-lock/Yarn classic 与 Berry yarn.lock，C/C++ CMake/conanfile.txt/vcpkg/meson/Makefile。
   `setup.py`、`conanfile.py` 明确不执行并记录 warning；未知格式同样记录 warning。
8. **直接/传递/链接线索分开**：`DependencyKind` 的 `direct` / `transitive` / `static_link`
   分别落到 `depends_on` 属性与 `link_hint`；锁文件只证明「解析器看到该条目」，不证明依赖父关系。
9. **持久化前向兼容**：迁移 v4 新增 `graph_nodes` / `graph_edges` / `graph_builds`；
   图是项目级最新状态，`graph_builds` 保留本次构建计数与 warnings/errors。
10. **端点类型固定**：`contains` 只能是 project/module→module/file，`depends_on` 是 project→package，
    `link_hint` 是 project→library，`provides_library` 是 package→library，`calls_api`/`uses_library`
    是 source_file→api/library，`implements_algorithm` 是 api→algorithm。校验器丢弃并报告任何错配。
11. **邻域查询是诱导子图**：`graph trace` / `focus` 从起点双向 BFS 到指定深度，只返回两端都在
    结果集中的边。方向不能反着走完全程（`api→algorithm` 的反向边不存在），所以追踪必须双向。旧版引擎由版本闸门拒绝。

### 后果

#### 正面

- 可以用 `graph show --relation calls_api` 只看已确认调用，用 `depends_on` 只看声明；
- `graph trace <node> --depth 3` 可从算法节点追到 API、源码文件与依赖库，且不会返回悬空边；
- 算法节点可从 `implements_algorithm` 反向追到 API、源码文件和模块；
- 依赖包没有调用时不会伪造算法资产；
- 同一项目反复扫描不会累积重复边，旧包/旧调用会被删除；
- 清单解析失败、未知格式、图截断都在扫描 warnings/errors 中可见。

#### 负面 / 代价

- 图可能包含大量普通依赖包；用 4000/8000 限额换取可渲染性，超限会截断并告警；
- 锁文件通常不包含父依赖，无法构建真实包到包的传递树；因此只记录项目到包的传递条目，不伪造包间边；
- `setup.py` / `conanfile.py` 的项目仍缺少依赖，需用户改到数据型清单；
- v0.4 只有 CLI/API 查询，没有图页面；可视化留给 v0.5。

#### 需要后续处理

- v0.5 图 UI 必须消费本 ADR 的边类型，不得把 `depends_on` 画成「已使用」；
- 若要做包到包的完整依赖树，需要引入锁文件父关系解析并新增 ADR 说明证据强度；
- 去重资产模型（`CryptoAsset`）仍需单独的聚合 ADR，不得把图节点直接重命名为资产；
- 新增清单格式时先补 fixture 和负向测试，再扩解析器。

### 验证

- `tests/unit/test_manifest_parsers.py`：直接/传递/链接线索、生态特定库映射、不执行脚本清单；
- `tests/integration/test_graph_build.py`：真实扫描生成七类边、依赖不产生算法节点、增量更新、悬空边拒绝、去重/环/限额；
- `tests/integration/test_api.py::TestGraph`、`tests/integration/test_cli.py::TestGraphCommand`：查询、过滤与 `focus`/`trace` 邻域；
- `tests/unit/test_migrations.py`：v4 图表落地。

---

<a id="adr-0009"></a>

## ADR-0009：独立 PQC 策略层与用途驱动评估

| 项目 | 内容 |
|---|---|
| 状态 | Accepted |
| 日期 | 2026-11-21 |
| 决策者 | 架构 / 策略 / 检测（v0.6） |
| 相关阶段 | v0.6 |
| 影响范围 | `policies/pqc/`、`services/pqc.py`、API、CLI、报告、Web UI |
| 前置决策 | [ADR-0006](#adr-0006)、[ADR-0007](#adr-0007)、[ADR-0008](#adr-0008) |

### 背景

v0.5 已有按用途去重的 `CryptoAsset`、证据强度和项目快照，但 PQC 仍固定为 `not_evaluated`。如果直接按算法名把 RSA 映射为 ML-KEM、把 SHA-256 映射为 ML-DSA，会把签名、密钥建立、哈希和对称密码混为一谈；如果把发现传统算法写成“当前已被攻破”，则混淆了未来量子风险与当下密码分析结论。

任务要求 PQC 规则有来源、版本、理由和正/负/边界测试，并且不能提前实现 Guomi、迁移计划或验证闭环。

### 备选方案

| 方案 | 优点 | 缺点 | 结论 |
|---|---|---|---|
| A. 把 PQC 规则塞进 `rules/` 检测注册表 | 复用现有加载器 | 检测规则与迁移策略生命周期不同，容易按名称机械替换 | 否决 |
| B. 代码中硬编码 if/else 映射 | 实现快 | 无法版本化、无法追溯来源、无法逐条测试 | 否决 |
| C. 独立 YAML 规则包 + 纯函数引擎 | 规则与代码分离；用途/类别可校验；确定性可测试 | 需新增模型和加载器 | 采用 |
| D. 直接生成迁移计划和改码 | 演示完整 | 越界到 v0.8，且无协议/参数证据 | 否决 |

### 决策

1. **独立 profile 与包**：`policies/pqc` 拥有自己的 Pydantic 契约、YAML 加载器与规则包；检测注册表不承载 PQC 策略。
2. **用途驱动匹配**：只按 `algorithm_id + UsageType` 选择规则。同一 `rsa` 的签名与公钥加密/密钥传输分别匹配不同规则，`ec` 的签名与密钥交换也分开。
3. **类别不变量**：规则包加载时校验候选算法存在且候选类别与规则类别一致；签名不能映射 KEM，哈希/对称不能映射签名算法。
4. **算法登记与评估规则分离**：ML-KEM/ML-DSA/SLH-DSA 登记标准参数集、来源和前提；传统算法规则只产生迁移候选，不宣称当前可攻破。
5. **固定迁移状态**：所有评估输出 `migration_status=not_started` 与 `current_compromise_asserted=false`。迁移完成必须由后续阶段的独立证据证明。
6. **上下文是可选事实**：数据保密期限、迁移周期、协议、性能/尺寸约束缺失时进入 unknown；HNDL 只用于密钥建立/传输，不用于签名、哈希或对称。
7. **不自动选参数集**：候选携带全部标准参数集和人工决策标记；尺寸/性能约束只生成待验证检查，静态规则不声称实测通过。
8. **确定性输出**：资产排序、稳定评估 ID 和上下文摘要（规范化 JSON + SHA-256）保证同输入可复现。
9. **单一服务编排**：CLI、API、报告和 Web 共用 `PQCService` 与同一引擎；报告使用“截至所选扫描”的资产快照。
10. **规则质量闸门**：每条算法登记和规则必须携带 `references`、`rationale`、版本以及正/负/边界测试引用；CLI/API 不读取规则包以外的策略。

### 后果

#### 正面

- 同一 RSA 资产在签名与密钥传输下给出不同候选，可解释且可测试；
- SHA-2/SHA-3 与 AES 明确不会获得 PQC 替换候选；
- 缺失上下文不会被默认值掩盖，风险因素和人工复核项可追溯；
- 规则包可独立升级，旧引擎会因 `min_engine_version` 拒绝过新包；
- 报告和 UI 不会把“已评估”误写成“已迁移”。

#### 负面 / 代价

- 需要维护独立的 PQC 数据契约和 YAML 质量测试；
- 规则包目前只覆盖有明确标准的算法，未知算法必须走 fallback；
- 参数集选择、协议适配和性能仍需要人工实测，不能由静态评估替代；
- 本决策不覆盖 v0.7 Guomi、v0.8 双目标计划或 v0.9 验证闭环。

---

<a id="adr-0010"></a>

## ADR-0010：独立 Guomi 评估、静态证据边界与显式工具探测

| 项目 | 内容 |
|---|---|
| 状态 | Accepted |
| 日期 | 2026-11-21 |
| 决策者 | 架构 / 策略 / 检测（v0.7） |
| 相关阶段 | v0.7 |
| 影响范围 | `policies/guomi/`、`certificates/`、`adapters/tlcp.py`、`adapters/guomi_tools.py`、`services/guomi.py`、API、CLI、报告、Web UI |
| 前置决策 | [ADR-0009](#adr-0009)、[ADR-0007](#adr-0007)、[ADR-0008](#adr-0008) |

### 背景

v0.6 已建立独立 PQC 策略层，但 Guomi 仍固定为未评估。国密适配不能按算法名做一对一替换：

- SM2 同时承担签名、公钥加密和密钥交换，流程、参数与协议影响不同；
- SM4 的模式、填充、IV/nonce 和认证标签决定实际安全语义；
- SM9 依赖 KGC 与用户标识，不能按普通 X.509 体系替换；
- ZUC-128 与 ZUC-256 参数不可互换；
- 证书解析、TLCP 配置和外部工具版本只能提供静态证据，不能证明运行时握手或合规。

任务书还要求网络探测必须显式触发，且不得输出“已通过国密合规认证”。

### 备选方案

| 方案 | 优点 | 缺点 | 结论 |
|---|---|---|---|
| A. 复用 PQC 规则包并增加 Guomi 候选 | 改动少 | 混淆两套目标、上下文与结论；PQC 的迁移状态会污染国密输出 | 否决 |
| B. 按算法名硬编码替换表 | 实现快 | 无法区分用途/SM4 模式/KGC；不可版本化、不可追溯 | 否决 |
| C. 独立 Guomi 规则包 + 纯函数引擎 + 证据适配器 | 用途与证据边界清晰；可测试、可审计 | 需新增模型、加载器和证据层 | 采用 |
| D. 自动探测端点并执行国密握手 | 证据更强 | 未经授权网络访问；当前阶段无验证闭环与授权模型 | 否决；推迟到后续版本 |

### 决策

1. **独立 profile 与规则包**：`cryptaloom.guomi.policy` 只服务 `guomi` profile；PQC 与 Guomi 共享资产模型，但规则、候选、计数和 limitation 完全独立。
2. **用途细分**：规则匹配使用 `algorithm_id + UsageType`；SM2 的签名、公钥加密、密钥交换和证书用途通过独立规则与 `sm2_role` 区分。SM4/ZUC 的模式、填充、认证、IV 缺失时进入 unknown。
3. **候选不是指令**：每条候选固定 `requires_manual_decision=true`，携带全部登记参数集但不自动选择；所有候选必须解释接口、证书、协议、密钥管理和数据格式五类影响。
4. **固定非合规语义**：输出固定 `compliance_claimed=false`、`status=evaluated`；不提供“合规认证”“协议安全证明”或“替换完成”字段。
5. **证书只做结构与名称链**：`certificates/` 手写 DER/PEM 解析，记录指纹、字段、SM2 曲线、KU/CA、SAN 和 issuer/subject 名称链接；不验证签名、信任锚、吊销、主机名或策略。
6. **TLCP 只做静态配置**：`adapters/tlcp.py` 解析 OpenSSL/nginx/apache 风格配置并输出 findings；不建立网络连接，不把静态值当作运行时生效值。
7. **工具探测显式且最小化**：只有 `--probe-tools` 才执行本机 `--version`；不下载/安装/联网/执行密码运算。能力标记仅由名称/版本元数据推断，缺失时降级并披露。
8. **网络端点探测不在 v0.7**：CLI 不提供端点开关；未来若增加，必须显式授权目标、记录范围并独立评审。
9. **单一服务编排**：CLI、API、报告和 Web 共用 `GuomiService`；报告使用资产快照的默认上下文；证书/TLCP/工具证据只在 CLI 显式请求时读取本地文件。
10. **规则质量闸门**：规则包加载时校验唯一 fallback、算法/规则唯一性、类别与用途一致、候选存在且用途子集匹配；每个算法和规则必须携带来源、理由、版本和正/负/边界测试引用。

### 后果

#### 正面

- 同一 RSA 在签名、公钥加密和密钥交换下得到不同规则与 `sm2_role`；
- SM4/ZUC/SM9 缺失上下文不会被默认模式掩盖；
- 证书和 TLCP 结论明确标注证据范围，不会从“解析成功”跳到“合规”；
- 工具缺失时仍可给出规则/证书/配置静态结论，并明确降级；
- 规则包可独立升级，旧引擎因 `min_engine_version` 拒绝过新包。

#### 负面 / 代价

- 需要维护独立 Guomi 契约、规则包和证书/配置解析器；
- 手写 DER 解析覆盖面有限，暂不验证签名与信任；
- 静态 TLCP 配置和工具版本探测不能替代互操作/握手测试；
- 端点探测、参数集选型、KGC 治理和迁移验证仍需后续阶段实现。

---

<a id="adr-0011"></a>

## ADR-0011：双目标比较与迁移计划作为独立编排层

| 项目 | 内容 |
|---|---|
| 状态 | 已接受 |
| 日期 | 2026-11-21 |
| 阶段 | v0.8 |
| 相关 | ADR-0009（独立 PQC 策略引擎）、ADR-0010（独立 Guomi 评估） |

### 背景

v0.6 与 v0.7 已分别建立独立 PQC、Guomi 策略引擎。两者共享 `CryptoAsset`，但 verdict 词表、候选、规则包和限制都不同。v0.8 需要同一资产同时回答两个目标、比较差异、形成依赖 DAG，并记录人工决定。

直接合并两套 verdict（例如引入统一 `risk_score`）会丢失各自语义，也容易把“两个候选同时存在”误读为混合方案安全。把计划逻辑塞进任一策略引擎则会让 PQC 依赖 Guomi 或反之，破坏独立演进。

### 决策

1. 新增独立 `migration` 包，只读消费已完成的 `PQCAssessment` 与 `GuomiAssessment`，不重新执行规则、不改写 verdict。
2. `DualAssetAssessment` 原样嵌入两套评估；`pqc+guomi` 不是第三套 verdict，比较层只新增 `AssetComparison`。
3. 比较固定输出 7 个差异维度，冲突、共享前置、unknown 与混合方案都显式建模。
4. 混合方案来自 curated `cryptaloom.migration.dual_target` 规则包；输出只有 `review_required`，模型不提供 `is_safe`/`may_enable`，`automatic_activation` 与 `safe_to_enable` 固定 `false`。
5. 计划是静态 DAG 与人工决策清单，不是执行器；`MigrationPlan` 快照不可变，决定按 `(project_id, plan_version, task_id)` 单独持久化。
6. 每个任务必须通过 `TaskTrace` 回溯资产、assessment、rule id/version 和规则包；共享任务至少两条 trace。
7. 计划状态不包含“迁移完成”；接受任务只表示计划层同意，执行与验证留给 v0.9。

### 后果

- PQC/Guomi 引擎保持独立，任一规则包升级不会被迫修改另一侧；双目标层可独立测试。
- 比较结果可能比“统一评分”更啰嗦，但每条差异都能回到两侧规则，不会产生无法追溯的新结论。
- 混合方案需要人工补齐组合器、协议 profile、身份绑定、失败关闭与互操作证据；系统不会自动启用。
- SQLite 增加两张表；计划与决定分离使历史快照可审计，同时决定可更新。
- 后续若引入第三个目标，比较层需要重新设计多维关系，而不是简单增加一列。

### 备选方案

- **统一 verdict 词表**：拒绝。会丢失 PQC/Guomi 各自语义，并制造合并后的安全暗示。
- **在 `services/pqc` 内生成计划**：拒绝。破坏独立 profile，Guomi 或缺席或成为 PQC 的附属。
- **只输出比较、不落库计划**：拒绝。无法满足人工决定、计划版本与可审计要求。
- **自动把混合方案标为安全**：拒绝。标准只定义原语与迁移原则，不证明任意组合器安全。

---

<a id="adr-0012"></a>

## ADR-0012：验证结果与迁移证据分层

| 项目 | 内容 |
|---|---|
| 状态 | 已接受 |
| 日期 | 2026-11-22 |
| 阶段 | v0.9 |
| 相关 | ADR-0011（双目标迁移编排）、ADR-0004（SQLite 持久化）、ADR-0005（本地 API） |

### 背景

v0.8 的迁移计划包含任务 DAG 与人工决定，但“任务被接受”不等于代码、配置或部署已经迁移。v0.9 需要为迁移前后提供可复现的功能测试、工具能力探测、扫描差异和证据记录，同时不能把一次测试通过包装成全系统安全结论。

外部工具（OpenSSL、GmSSL、Tongsuo、liboqs）在目标机器上可能不存在、版本过旧或缺少算法参数集。如果适配器假定已安装，或工具缺失时回退为“通过”，验证层就会制造虚假证据。网络握手还必须避免任意远程探测。

### 决策

1. 验证任务从不可变迁移计划**派生**，不另建一套可随意编辑的任务清单；计划任务 ID 与派生 `validation_task_id` 都可定位同一任务。
2. 执行状态与证据状态分离。`ValidationStatus` 六态描述本次运行；证据状态由“测试通过 + 完整 after scan + 目标资产 migrated”共同决定。
3. 功能模板固定输入与 covered/not_covered，运行记录保存输入版本、摘要、环境、脱敏命令、退出码、输出摘要与 digest。模板不承诺覆盖所有路径。
4. 工具探测必须版本成功且能力可读；缺失、版本失败、算法列表不可读均产生显式 `missing`/`error` 状态与限制。`auto` 无可用工具时记录 `not_applicable`，不执行命令。
5. 外部命令使用固定 argv、`shell=False`、超时、临时目录与输出截断；临时路径和密码在持久化前替换。网络目标只能由调用方显式授权，未授权不探测。
6. 扫描差异区分 `migrated`/`remaining`/`uncovered`/`new`/`removed`。after scan 非 `completed` 或路径截断时，消失资产不得归为 migrated。
7. 协议握手即使成功，证据最高也只能 `partial`；单次握手不能证明迁移完成或目标强制某 profile。
8. 运行记录落 SQLite v8 `validation_runs`，保存完整 JSON snapshot；计划视图只汇总每个任务最新运行，历史运行不丢失。

### 后果

- 同一个测试在不同工具版本/平台上会有不同记录，不能复用旧结论；“测试通过”始终带环境和用例范围。
- 缺少真实迁移后扫描时，功能测试通过只能得到 `partial`，需要用户补齐扫描证据后才能升级。
- 工具缺失会让部分任务 `not_applicable`，但不会阻断其他可用工具的任务，也不会伪造成功。
- `validation_runs` 增加存储与索引；完整 snapshot 保留审计细节，但输出摘要与 digest 限制敏感信息。
- 网络能力被限制为单次显式授权目标，减少误用为扫描器；代价是不能自动发现或批量验证端点。
- 若未来要声称“迁移完成”，必须新增独立的证据聚合与策略，而不是修改六态或把 partial 直接提升。

### 备选方案

- **点击任务即标记迁移完成**：拒绝。没有执行、扫描或环境证据，无法复现。
- **工具缺失时回退内置“模拟通过”**：拒绝。会隐藏环境差异并制造虚假证据。
- **只保存最终 pass/fail**：拒绝。无法复现命令、退出码、输入版本与失败原因，也无法审计降级。
- **把 TLS 握手通过等同迁移通过**：拒绝。握手只覆盖单次连接与协商，不覆盖资产替换或协议 profile 要求。
- **自动扫描相邻端口/主机验证互操作**：拒绝。超出用户授权，且可能触及未授权系统。

---

<a id="adr-0013"></a>

## ADR-0013：以 Electron 22 薄壳替代 Tauri 桌面端

> **部分被 [ADR-0015](#adr-0015) 与 [ADR-0017](#adr-0017) 取代（2026-11-22）：** 本 ADR 中“固定 Electron 22.3.27 并由 CI 强制、持续构建 Windows/Linux 包”的结论已失效——CI 不再锁定 Electron 版本，运行时已升级到 **Electron 45.4.1**。薄壳的技术形态（同源加载、无 Node 渲染器、导航锁、CSP、进程所有权）仍然有效；打包发布曾于 v1.1.1 暂停，2026-11-24 由 [ADR-0019](#adr-0019) 恢复**本地运行与本地打包**，托管发布仍暂停（unsigned）。2026-11-25 的 [ADR-0020](#adr-0020) 进一步补齐 AppUserModelID 对齐、健康检查服务标识、页面标记校验与受限目录/退出 IPC。

| 项目 | 内容 |
|---|---|
| 状态 | Accepted（部分被 ADR-0015 取代） |
| 日期 | 2026-11-22 |
| 决策者 | CryptaLoom maintainers |
| 相关阶段 | v1.0 |
| 影响范围 | `apps/desktop`、`apps/web/src/api.ts`、`api/app.py`、CI/release、安装文档、安全边界 |

### 背景

任务书 v1.0 原先要求 Tauri 桌面壳，最新任务书第 918 行改为「基于 Electron 构建轻量级 Web 应用桌面外壳」，并要求兼容 Windows 7 与 Linux 老版本。项目已有可独立运行的本地 FastAPI 服务与 React Web UI；桌面端只需要一个薄壳：启动 CLI 服务、等待健康检查、加载回环页面、退出时清理自己启动的进程。

约束：

- Windows 7 需要仍能启动的桌面外壳；但官方 Python 3.11+ 运行时本身不支持 Win7。
- 不把 Python 运行时、依赖或数据库内置进安装包，避免复制一套不受控的解释器供应链。
- UI 与 API 同源，桌面壳不应引入新的跨域面。
- 安装器必须 per-user、可改目录、卸载默认保留数据。
- 仓库已有 Tauri/Rust 代码，但没有持续维护 Rust 工具链的团队能力，也没有 v1.0 必须使用 Rust 的理由。

### 备选方案

| 方案 | 优点 | 缺点 | Windows/Linux 影响 |
|---|---|---|---|
| A. 保留 Tauri | 二进制小、Rust 安全 | 需要 Rust/Cargo/WebView2 工具链；Win7 WebView2 支持有限；团队维护成本高 | Windows 构建依赖 WebView2；Linux 需要 WebKitGTK 版本匹配 |
| B. Electron 22 薄壳 | 生态成熟；Chromium 自带；Win7 可启动；Node 构建链与 Web 前端一致 | 安装包大；Electron 22 已 EOL；内存占用高 | Windows NSIS 可直接构建；Linux AppImage/deb 覆盖老发行版但 glibc 仍有下限 |
| C. 纯浏览器 + 本地服务 | 零桌面依赖、最小体积 | 没有独立窗口、快捷方式、单实例和进程生命周期管理 | 两平台一致，但不满足“桌面外壳”交付 |
| D. Electron 最新版 | 安全公告覆盖更好 | 不支持 Win7，与明确兼容要求冲突 | Win10+ 可用，Win7 不可用 |

### 决策

选择 **B：Electron 22.3.27 薄壳**，并把“Win7 仅外壳兼容、完整功能仍需 Python 3.11+”作为公开限制。

具体边界：

- 桌面壳不内置 Python、不下载运行时；按 `CRYPTALOOM_BIN` → 平台 venv → PATH 查找已安装 CLI。
- 启动 `cryptaloom serve --port 8765`，健康检查通过后加载 `http://127.0.0.1:8765/`；已有实例复用时不再启动第二个后端。
- 单实例锁；退出只终止自己启动的进程树；不杀用户已有服务。
- `nodeIntegration=false`、`contextIsolation=true`、`sandbox=true`；禁止任意导航、拦截外链、设置 CSP；默认关闭硬件加速以兼容老 GPU。
- UI 与 API 同源，因此移除 API 的 CORS 中间件；API 仍默认只绑定 loopback。
- 删除 `apps/desktop/src-tauri`，避免两套桌面实现并存。

不选 A 的原因：Tauri 需要持续维护 Rust 与系统 WebView 兼容矩阵，Win7 的 WebView2 支持不可靠，且任务书已明确改为 Electron。不选 C 的原因：无法交付独立桌面窗口与进程生命周期。不选 D 的原因：直接违背 Win7 外壳兼容要求；Electron 22 的 EOL 风险通过限制、披露和后续新平台构建选项管理，而不是假装不存在。

### 后果

#### 正面

- 桌面构建与 Web 构建共用 Node 工具链；Windows NSIS 与 Linux AppImage/deb 可从同一 `apps/desktop/package.json` 产出。
- 薄壳不复制后端逻辑；CLI/服务仍是唯一能力实现。
- 安全默认值（sandbox、contextIsolation、导航锁、CSP）可测试、可审计。
- Win7 至少可获得外壳启动路径，不必宣称完整功能支持。

#### 负面 / 代价

- Electron 22.3.27 已 EOL，可能触发已知安全公告；安装包显著大于 Tauri。
- Win7 上若没有 Python 3.11+，桌面壳只能显示“CLI 未找到”的错误页，不能扫描。
- 老 Linux 发行版的 glibc/图形库仍可能低于 Electron 22 的下限；“支持老版本”不是无条件下保证。
- 安装包 unsigned；SHA256 只证明完整性，不证明发布者身份。
- Chromium 的进程模型比 Tauri 占用更多内存。

#### 需要后续处理

- [x] 更新 `docs/compatibility.md`、`docs/user-guide/install.md`、`docs/security-boundaries.md`、`docs/release-process.md`
- [x] CI 校验 Electron 版本固定为 22.3.27，并构建 Windows/Linux 包
- [x] Windows 安装/启动/卸载实测；Linux 构建与安装脚本纳入 CI
- [ ] 评估 Win10+ 独立使用新版 Electron 的构建通道（不在 v1.0 承诺）
- [ ] 评估代码签名证书与供应链签名（不在 v1.0 承诺）

### 验证方式

- `npm run start --workspace cryptaloom-desktop` 在 Windows 实机启动，窗口标题、health 200、首页 200、关闭后后端退出。
- `npm run dist:win` 产出 NSIS，静默安装到 `%LOCALAPPDATA%\Programs\CryptaLoom Desktop`，用 `CRYPTALOOM_BIN` 指向 venv 后启动成功；卸载后目录为空。
- CI desktop job 校验 `main.js`/`preload.js` 语法、Electron 版本、Windows/Linux 构建产物存在。
- 兼容性与限制写入验收报告，不用“外壳可启动”替代“完整功能可用”。

### 参考

- `docs/archive/PROJECT_PLAN_V1.md` 第 912–933 行（v1.0，Electron 要求在第 918 行）
- `docs/release-process.md`
- `docs/security-boundaries.md`
- `apps/desktop/package.json`、`apps/desktop/main.js`

---

<a id="adr-0014"></a>

## ADR-0014：wheel 内嵌 Web、per-user 安装脚本与独立桌面安装包

| 项目 | 内容 |
|---|---|
| 状态 | Accepted |
| 日期 | 2026-11-22 |
| 决策者 | CryptaLoom maintainers |
| 相关阶段 | v1.0 |
| 影响范围 | `hatch_build.py`、`scripts/package.py`、`packaging/windows`、`packaging/linux`、`apps/desktop/package.json`、`.github/workflows/*`、安装文档 |

### 背景

v0.9 之前，Web UI 需要用户自行 `npm run build`；wheel 只含 Python 包，安装后 `serve` 常常只有 API 而没有页面。v1.0 要求 Windows/Linux 的安装、升级、卸载与打包可重复执行，并要求桌面外壳能加载本地 UI。

约束：

- 用户机器不一定有 Node，不能要求安装后再构建前端。
- 不内置 Python 运行时（体积、许可证、补丁责任都不可控）；桌面壳只依赖用户已安装的 CLI。
- 安装必须 per-user，不需要管理员权限；升级不覆盖用户数据；卸载默认保留数据。
- 安装包和脚本必须能在 CI 的隔离 HOME/`LOCALAPPDATA` 中往返测试。
- 发布产物需要统一的 SHA256 清单；v1.0 不做代码签名。
- Windows 与 Linux 的目录习惯不同：Windows `%LOCALAPPDATA%\Programs`，Linux `~/.local/opt` + `~/.local/bin`。

### 备选方案

| 方案 | 优点 | 缺点 | Windows/Linux 影响 |
|---|---|---|---|
| A. 仅 wheel，用户自行构建 Web | 包最小、构建简单 | 安装后无 UI；要求 Node；不可复现 | 两平台都多一步且易错 |
| B. wheel 内嵌 `apps/web/dist` | 一次构建、安装即用；版本与 wheel 绑定 | wheel 变大；构建顺序必须先 Web 后 wheel | 两平台一致 |
| C. 独立 Web 压缩包 + 运行时解压 | wheel 小；可单独更新 UI | 需要额外路径/版本校验；容易出现 UI 与 API 版本错配 | 安装脚本需管理第二个目录 |
| D. 单一 Electron 安装包内置 Python | 用户零依赖 | 复制解释器与依赖供应链；体积大；补丁责任重；与 CLI 分发生态冲突 | Win7 仍受 Python 3.11+ 限制，收益有限 |

### 决策

选择 **B + 独立桌面安装包**：

- `hatch_build.py` 在构建 wheel 时把 `apps/web/dist` 复制到 `cryptaloom/web`；`serve` 优先使用 wheel 内资源，开发态回退到 `apps/web/dist`。
- `scripts/package.py` 负责构建 Web、wheel、复制安装脚本并生成 `SHA256SUMS`；wheel 是 CLI 的唯一 Python 分发物。
- Windows `install.ps1` 在 `%LOCALAPPDATA%\Programs\CryptaLoom` 建 per-user venv 与 launcher；Linux `install.sh` 在 `~/.local/opt/cryptaloom` 建 venv，并在 `~/.local/bin/cryptaloom` 建 symlink。两者默认不修改系统级 PATH，卸载默认保留数据，显式 purge 才删除并校验安装根。
- 桌面端单独由 `apps/desktop` 构建 NSIS/AppImage/deb，安装目录 `CryptaLoom Desktop` 与 CLI 的 `CryptaLoom` 分离，避免升级互相覆盖；桌面壳不内置 Python。
- CI/release 先构建 Web，再构建 wheel/安装脚本/桌面包，最后用 `scripts/checksums.py` 对所有产物生成一份 `SHA256SUMS`。

不选 A 的原因：安装后无 UI，违背“安装即用”的 v1.0 验收。不选 C 的原因：UI 与 API 的版本错配会制造比 wheel 体积更大的支持成本。不选 D 的原因：内置 Python 会把运行时补丁、许可证与 Win7 不可能性带进安装包，且与现有 CLI 安装模型冲突。

### 后果

#### 正面

- 用户安装 wheel 后即可 `cryptaloom serve` 看到完整 UI，不需要 Node。
- CLI 与桌面壳可独立升级；桌面壳卸载不影响 CLI 数据。
- 安装脚本的路径、数据保留与 purge 行为可测试、可审计。
- 发布产物有统一校验清单，CI 与 release 使用同一套构建命令。

#### 负面 / 代价

- wheel 体积增加（v1.0 本地构建约 419 KB，随 Web 资源增长）。
- 构建顺序固定为 Web → wheel；忘记构建 Web 会得到缺少 UI 的 wheel，因此 CI 必须断言 `cryptaloom/web/index.html` 存在。
- 安装脚本仍需从包索引拉取运行时依赖，不是完全离线安装；离线场景需自备依赖 wheel。
- 安装包 unsigned；SHA256 不提供发布者身份。
- Linux 脚本在 CI 覆盖，但本地未实机验证所有老发行版。

#### 需要后续处理

- [x] `scripts/package.py`、`hatch_build.py`、Windows/Linux 安装与卸载脚本
- [x] CI distribution job 隔离 HOME/`LOCALAPPDATA` 往返
- [x] 安装、升级、卸载文档与发布流程
- [ ] 离线安装包/依赖 vendoring（不在 v1.0 承诺）
- [ ] 代码签名与公证（不在 v1.0 承诺）

### 验证方式

- 构建 wheel 后检查 `cryptaloom/web/index.html` 与 assets 存在；安装到隔离目录后 `cryptaloom --version` 返回 1.0.0，`serve` 首页 200。
- Windows 安装脚本实测 launcher 版本与 `-PurgeData`；Linux 脚本由 CI 在隔离 HOME 执行安装、版本、卸载、安装根删除断言。
- Electron NSIS 实测安装、启动、health 200、关闭清理、卸载目录为空。
- 发布流程从 tag 构建全部产物并生成 `SHA256SUMS`；未签名事实写入 release notes 与安全边界。

### 参考

- `docs/release-process.md`
- `docs/user-guide/install.md`
- `docs/archive/PROJECT_PLAN_V1.md` 第 912–933 行

---

<a id="adr-0015"></a>

## ADR-0015：Electron 运行时已 EOL 的处置（升级 / 保持可选 / 移除桌面壳）

> **2026-11-24 更新：** 本 ADR 的“暂停新桌面包发布”决定被 [ADR-0019](#adr-0019) **部分调整**：桌面壳的本地运行与本地打包已恢复，但托管 CI/Release 的打包与发布**继续暂停**（CI 额度用尽、安装包 unsigned、不提交新 Release）。本 ADR 中“打包仍暂停”表述对托管发布仍然成立，作为历史记录保留。

> **2026-11-22 更新：** 中期方向 A（升级）已由 [ADR-0017](#adr-0017) 部分实施——Electron 从 22.3.27 升到受支持的 **45.4.1**；按用户决定，桌面安装包**继续暂停发布**（原因从 EOL 变为 unsigned）。本 ADR 中“中期方向待定”的表述已过时，历史决策与验证记录保留。

| 项目 | 内容 |
|---|---|
| 状态 | **Accepted（部分）**（2026-11-22 用户批准“暂停新桌面包发布 + 取消 CI 版本硬断言”；同日按 ADR-0017 升级到 Electron 45.4.1，打包仍暂停） |
| 日期 | 2026-11-22 |
| 决策者 | 项目所有者（用户） |
| 相关阶段 | v1.1.1（审计提出并已实施即时处置）/ v1.1.2 及之后（中期方向） |
| 影响范围 | `apps/desktop/*`、`.github/workflows/ci.yml`（desktop job）、`.github/workflows/release.yml`（desktop/publish job）、`docs/release-process.md`、`docs/compatibility.md`、`docs/security-boundaries.md`、`docs/user-guide/install.md`、`CONTRIBUTING.md`、`CHANGELOG.md`、安装/升级路径 |

### 背景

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

### 备选方案

| 方案 | 优点 | 缺点 | Windows/Linux 影响 |
|---|---|---|---|
| **A. 升级到受支持 major（如 Electron 3x+）** | 恢复安全补丁；Chromium/Node 现代化；可用最新 electron-builder 能力 | 放弃 Win7/8/8.1（本就不是目标）；需重跑双平台构建、安装/升级/卸载验证；可能触碰签名与自动更新设计 | Windows 10/11 x64 与 Linux x64 均受益；CI desktop job 的硬断言必须同步改（属配置变更，需授权） |
| **B. 保持桌面壳但降级为“可选、非发布物”（已部分实施）** | 不阻塞主路径；用户仍可自建；品牌迁移只改显示名 | EOL 运行时仍在仓库里；每 push 若不冻结就会产出不安全安装包 | 已在 CI 停用安装包构建与上传，仅保留 `node --check` 与运行时解析；Release 的 `desktop` job 关闭 |
| **C. 移除桌面壳（仅 CLI + 本地 Web）** | 最小攻击面；删掉整条 EOL 供应链；发行物更简单 | 失去双击启动体验；`apps/desktop` 历史代码需归档；文档与兼容矩阵要改 | 两平台一致；Linux 不再需要 AppImage/deb 构建依赖 |

### 决策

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

### 后果

#### 正面

- 停止扩大 EOL 运行时的分发面（CI 与 Release 都不再产出桌面安装包）；
- 保留一条可回退的路径（`desktop` job 代码完整保留，重启只需删 `if` 行并恢复 `publish.needs`）；
- CI 不再阻断 Electron 升级，安全修复路径被打开；
- CLI 与本地 Web 未受影响。

#### 负面 / 代价

- v1.0 的桌面交付物在 v1.1.x 期间冻结，已有 1.0.0 安装包继续可用但不再更新；
- 若选升级，`electron-builder` 目标、NSIS/deb 元数据、安装升级路径都要重新验证；
- 若选移除，`docs/compatibility.md` 的 Win7/旧 Linux 段落需重写。

#### 已完成 / 待处理

- [x] 用户批准即时处置（暂停发布 + 取消版本硬断言）→ 2026-11-22
- [x] `release.yml`：`desktop` job 关闭并改名 `(PAUSED)`；`publish.needs` 去掉 `desktop`
- [x] `ci.yml`：删除 Electron 版本硬断言与安装包构建/断言/上传，保留语法与运行时检查
- [x] 文档同步：`docs/release-process.md`、`docs/security-boundaries.md` §6、`docs/compatibility.md`、`docs/user-guide/install.md`、`CONTRIBUTING.md`、`CHANGELOG.md`
- [ ] 中期方向决策（A 升级 / C 移除），建议在 v1.2 前
- [ ] 若选 A：新增“Electron 升级”ADR，列出目标 major、双平台安装/升级/卸载验证矩阵、签名方案（或明确继续 unsigned 并接受 SmartScreen 警告）
- [ ] 为将来重新启用的桌面产物补 `SHA256SUMS`（当前 `release-desktop/` 无校验清单）
- [ ] 品牌迁移（v1.1.2）只改 Electron **显示名**（窗口标题、productName 展示、快捷方式显示文案）；`appId`/安装目录变更须另行 ADR

### 验证方式

- **已实施项**：`python -c "import yaml..."` 解析 `ci.yml`/`release.yml` 确认 `desktop.if == false`、`publish.needs == ['python-dist']`、`ci.yml` desktop 步骤仅剩 Checkout / Set up Node.js / npm ci / 源码检查；下一次 push 后 `gh run view <run> --json jobs` 应显示 desktop job 无安装包步骤、且不再有 `cryptaloom-desktop-*` artifact。
- **发布侧**：`release.yml` 触发后，`gh release view` 的资产应只含 `cryptaloom-*.whl`、`.tar.gz`、`install/`、`SHA256SUMS`，不含 `.exe`/`.AppImage`/`.deb`。
- 升级后（若选 A）：Windows 10/11 与 Ubuntu LTS 上各完成一次“安装 → 启动 → 卸载”，并记录 Electron/Chromium/Node 版本与 `npm audit` 结果。
- 移除后（若选 C）：`apps/desktop` 归档，两个 workflow 删除 desktop job，`docs/compatibility.md` 明确“无桌面壳”。

### 参考

- `docs/reports/v1.1.1-baseline-audit.md` §10、§14（H-01）
- `docs/reports/v1.1.1-baseline-manifest.json` → `electron`
- Electron 22.3.27 发布页：<https://releases.electronjs.org/release/v22.3.27>（"reached end-of-support"；Chromium 108.0.5359.215；Node 16.17.1）
- `docs/security-boundaries.md` §6（现有 EOL 与 unsigned 披露）
- `docs/PROJECT_PLAN_V2.md` §v1.1.1 第 5 条（“若确认当前发布仍使用 EOL 运行时，报告建议暂停新的桌面包发布”）
- ADR-0013（Electron 22 薄壳替代 Tauri，Accepted）

---

<a id="adr-0016"></a>

## ADR-0016：v1.0 发布溯源——tag/Release 缺失的处理与分发物绑定

| 项目 | 内容 |
|---|---|
| 状态 | **Proposed**（草案，等待用户批准；未实施） |
| 日期 | 2026-11-22 |
| 决策者 | 项目所有者（用户） |
| 相关阶段 | v1.1.1（审计提出）/ v1.1.2 及之后 |
| 影响范围 | Git tag、GitHub Release、`release/`、`release-desktop/`、`docs/release-process.md`、`docs/reports/v1.0-acceptance-report.md` 措辞、`docs/user-guide/github-action.md`、`docs/user-guide/install.md`、README |

### 背景

v1.1.1 审计（`docs/reports/v1.1.1-baseline-audit.md` §2、§11、§14 C-01）发现：

- 仓库 `axin0X/CryptaLoom` **没有任何 tag**（本地与远端），**没有任何 GitHub Release**；
- `release.yml` **从未运行**（`gh run list --workflow=release.yml` 返回空）；
- 但 `release/` 与 `release-desktop/` 目录里存在 `1.0.0` 的 wheel、安装脚本、Windows NSIS 安装包，且 `SHA256SUMS` 与文件内容**一致**（审计已逐条校验通过）；
- 这两个目录都在 `.gitignore` 内，不受版本控制；wheel 内条目的时间戳被归一化为 `2020-02-02`（可复现构建），因此**无法**从产物反推构建时点或对应 commit。

而 `docs/release-process.md` 定义的发布流程要求：先提交 `release: v1.0.0`，再 `git tag -a v1.0.0` + push，由 `release.yml` 校验 `tag == "v" + __version__`。该流程**没有被执行**。

连带后果已记录在审计中：

- **H-03**：`docs/user-guide/github-action.md` 与 `docs/release-process.md` 让用户写 `uses: axin0X/CryptaLoom@v1.0.0`，而该 ref 不存在；
- 外部任何“从 Release 下载并核对 SHA256SUMS”的路径都不成立（没有 Release 页面）；
- v1.1.2 的品牌迁移缺少“旧版本”的权威锚点：无法说“从 v1.0.0 升级到 CryptaLoom”，因为 v1.0.0 在 Git 里不存在。

约束（来自任务书 §0.2/§0.7）：

- Agent **不得**未经授权提交、推送、创建/删除 tag、创建 Release、修改 remote 或仓库权限；
- 历史记录不得伪造：不能把今天的构建“补签”成当时的发布。

### 备选方案

| 方案 | 做法 | 优点 | 缺点 |
|---|---|---|---|
| **A. 补建发布点** | 在**当前 HEAD**（或用户指定的 commit）打 annotated tag `v1.0.0`，走 `release.yml` 产出 Release 与校验和 | 立即获得可引用、可下载、可回溯的 v1.0 基线；Action 文档中的 `@v1.0.0` 生效；v1.1.2 的“旧版升级测试”有明确来源 | 该 tag 指向的产物是**今天重建**的，而非“当时那份”；必须如实标注“重建于 2026-11-22”，不能声称是原始发布物 |
| **B. 明确声明“未发布内部基线”** | 不建 tag；在 README / v1.0 报告 / 安装文档把 v1.0 描述为“内部基线，未对外发布”；Action 文档改为“仅支持同仓库 `uses: ./`” | 完全诚实；零伪造风险；不引入新的发布状态 | 无外部可下载产物；Action 无法被外部引用；品牌迁移的“兼容旧用户”叙事只能是“兼容旧数据/旧配置”，无法兼容“旧下载” |
| **C. 只在 `v1.1.3+` 首次正式发布** | 接受 v1.0 无发布点，把第一个正式 Release 放在品牌迁移之后（如 `v1.1.4`） | 减少一次“重建历史”的复杂度 | 在 v1.1.2 的升级测试中，仍需自行构造“旧版安装/旧数据库”样本（可从当前 `release/` 目录取，但缺 tag 背书） |

### 决策

**提议由用户二选一：A（补建发布点，并显式标注“重建”）或 B（明确声明未发布内部基线）。** Agent 不自行执行任何一个。

推荐顺序：

1. **若项目即将对外（公开仓库/发布 Action）→ 选 A**。理由：没有可引用 ref 的 Action 等于不可用；`v1.0.0` 是后续所有兼容叙事的根。
2. **若短期仍为内部开发 → 选 B**，并在 v1.1.2 前把文档里所有 `@v1.0.0` 的示例改成“同仓库 `uses: ./`”或保留但注明“待发布”。
3. **不选“默默保留现状”**：现状是“文档说有发布、Git 里没有发布”，这会让后续所有版本对比失去基线，也让审计结论自相矛盾。

无论 A 还是 B，**必须**同步以下三件事：

- 在 `docs/reports/v1.0-acceptance-report.md` 顶部加一行“发布状态”事实说明（当前该文件称 v1.0 为“稳定版与可分发版本”，与无 tag 冲突）；
- 在 `docs/release-process.md` §2 增加“若跳过 tag 步骤，必须在报告中声明为内部基线”的规则；
- 在 `docs/user-guide/github-action.md` 的 `uses:` 示例旁注明 ref 的可用条件。

### 后果

#### 正面（方案 A）

- 获得唯一的版本锚点：`v1.0.0` → commit → 产物 → SHA256；
- 外部用户可下载并校验；Action 可被引用（前提是仓库可见性也解决）；
- v1.1.2 的“旧版数据/安装升级测试”有明确输入。

#### 负面 / 代价（方案 A）

- tag 指向的是重建产物，**不是** 2026-11-22 之前那份本地 `release/` 目录里的文件（后者哈希虽已记录，但无构建溯源）；
- 一旦公开 Release，之前所有“未发布”的内部实验记录都会暴露在版本叙事里；
- 需要一次性授权：创建 tag、推送、触发 release workflow。

#### 正面（方案 B）

- 零伪造；审计与文档完全一致；
- 不需要任何远端写操作。

#### 负面 / 代价（方案 B）

- Action 的外部可用性在 v1.1.x 期间持续为“否”；
- 品牌迁移的验收标准“从旧品牌 v1.0 安装/数据升级”只能覆盖**数据/配置**，不能覆盖“安装包升级”；
- 未来首次正式发布时，需要一次“首个 Release 之前”的额外说明。

#### 需要后续处理

- [ ] 用户决定 A 或 B（本 ADR 状态改为 Accepted 后实施）
- [ ] 若 A：确认目标 commit（建议 `3e2510f` 或专为发布准备的提交）、tag 消息、是否同时创建 Release
- [ ] 若 A：`release.yml` 的 `release_notes.py --version 1.0.0` 硬编码需改为从 tag 推导（当前写死 `1.0.0`，见审计 §7.3）
- [ ] 若 B：改写 README、v1.0 报告、`docs/user-guide/install.md`、`docs/user-guide/github-action.md` 的发布措辞
- [ ] 两种方案都要：把 `release/`、`release-desktop/` 的产物哈希写入 `docs/reports/v1.1.1-baseline-manifest.json`（已完成）作为“本地存在过的证据”

### 验证方式

- 方案 A：`git tag -l v1.0.0` 与 `git ls-remote --tags origin` 均有值；`gh release view v1.0.0` 返回资产列表；下载资产后 `SHA256SUMS` 校验通过；`uses: axin0X/CryptaLoom@v1.0.0` 在测试仓库中真实跑通（前提：仓库可被该测试仓库访问）。
- 方案 B：`rg '@v1\.0\.0' docs README.md` 的每一处都有“未发布/仅同仓库”注释；v1.0 报告顶部有发布状态说明。

### 参考

- `docs/reports/v1.1.1-baseline-audit.md` §2、§11、§14（C-01、H-03）
- `docs/reports/v1.1.1-baseline-manifest.json` → `artifacts.release_provenance`
- `docs/release-process.md` §2、§4、§6
- `docs/reports/v1.0-acceptance-report.md` §1、§9
- `docs/PROJECT_PLAN_V2.md` §0.7（禁止未经授权创建 tag/Release）

---

<a id="adr-0017"></a>

## ADR-0017：2026-11 运行时基线（Python 3.14 / Node 26 / Electron 45）

> **2026-11-24 更新：** 本 ADR 中“桌面打包继续暂停（unsigned 理由）”的结论由 [ADR-0019](#adr-0019) **部分调整**：桌面壳恢复本地运行与本地打包；托管 CI/Release 的打包发布继续暂停。unsigned 风险维持显式披露。
>
> **2026-11-26 更新：** Electron 补丁基线由 [ADR-0022](#adr-0022) 从 45.4.1 更新为 **45.5.0**（仍为受支持的 45.x，支持至 2027-04-27）；本 ADR 其余决策继续有效。

| 项目 | 内容 |
|---|---|
| 状态 | Accepted（Electron 补丁基线由 ADR-0022 更新） |
| 日期 | 2026-11-22 |
| 决策者 | 项目所有者（用户） |
| 相关阶段 | v1.2.0（运行时基线升级） |
| 影响范围 | `pyproject.toml`、`.nvmrc`、`package.json`、`apps/desktop/package.json`、`.github/workflows/ci.yml`、`.github/workflows/release.yml`、`action.yml`、`scripts/bootstrap.*`、`docs/compatibility.md`、`docs/user-guide/install.md`、`docs/development/environment.md`、`docs/security-boundaries.md`、`docs/release-process.md`、README |

### 背景

v1.0/v1.1 的运行时基线是 Python 3.11–3.13、Node 22 LTS、Electron 22.3.27。到 2026-11：

- Python 3.11/3.12 的上游支持已分别于 2024-04-01 与 2025-04-02 结束；3.13 于 2026-10-01 进入支持末期。3.14.10 已发布一年并完成十个补丁；3.15.2 虽是最新稳定版，但仅发布约六周。
- Node 26.13.1 “Lithium” 是 2026-11 的最新 LTS；Node 22 虽仍在维护，但不再是“最新成熟”基线。
- Electron 22.3.27 已于 2023-10-10 EOL；Electron 45.4.1 是当前稳定版（Chromium 156 / Node 24），上游支持至 2027-04-27。
- 项目目标平台一直是 Windows 10/11 x64 与 Linux x64；Windows 7/8/8.1 不是任务书目标，且 Electron 45 与 CPython 3.14 均不支持这些系统。

用户要求“去掉低版本 Python 和 Electron 等的支持，全部换成最新成熟的”，并确认：

1. Python 以 **3.14** 为最低版本；当前支持矩阵只覆盖 **3.14**（3.15 待依赖生态补齐后再加入）；
2. Electron 只升级依赖并继续暂停桌面安装包发布（不重新启用 Release 的 desktop job）。

> **3.15 边界：** 实测 `tree-sitter==0.26.1` 未发布 CPython 3.15 的 Windows/Linux wheel，`pip install -r requirements-dev.txt` 会回退到源码编译并要求 MSVC/gcc。项目承诺“安装不需要编译器”，因此 3.15 暂不进入 classifiers、文档支持矩阵与 CI；`requires-python` 仍保留 `>=3.14` 作为下限，待上游发布 cp315 wheel 后再单独评估。

### 决策

采用以下基线：

| 组件 | 旧基线 | 新基线 | 验证方式 |
|---|---|---|---|
| Python | ≥3.11；CI 3.11/3.13 | **≥3.14；CI 3.14** | `requires-python`、classifier 3.14、ruff `py314`、mypy `python_version=3.14`、Ubuntu/Windows 矩阵 |
| Node.js | 22 LTS（`.nvmrc` 22） | **26 LTS**（`.nvmrc` 26，26.13.1） | `.nvmrc`、`engines.node >= 26`、Node 26 下 `npm ci`/Vitest/Vite/Playwright/Electron |
| Electron | 22.3.27（EOL） | **45.4.1**（支持至 2027-04-27） | `apps/desktop/package.json`、CI `electron --version`、本地 `node --check` |
| Windows | Windows 10/11 + “Win7 仅外壳” | **Windows 10/11 x64 only** | 文档与兼容矩阵移除 Win7/8/8.1 |
| Linux | Ubuntu 20.04+ / Debian 11+ | **Ubuntu 22.04+ / Debian 12+ x86-64** | 文档与 CI（Ubuntu latest） |
| 桌面发布 | 暂停（EOL 理由） | **继续暂停（unsigned 理由）** | `release.yml` desktop job 保持 `if: false`；`publish.needs` 仍不含 desktop |

配套变更：

- 版本号从 `1.1.0` 升到 `1.2.0`；这是破坏性运行时变更，旧环境用户应停留在 `v1.1.0` Release。
- `action.yml` 默认 `python-version` 改为 `3.14`，并把 `setup-python`/`upload-artifact` 对齐到当前 major。
- 所有“当前支持”文档改写为 3.14/26/45；v1.0/v1.1 报告与审计保留原样，作为历史证据，不追改当时的运行时事实。
- 旧 ADR-0001/0003/0013/0015 不删除，只在顶部标注被本 ADR 部分取代。

### 备选方案

| 方案 | 结果 | 未采用原因 |
|---|---|---|
| A. 只升 Python 3.13+，保留 Node 22/Electron 22 | 改动最小 | 3.13 已进入支持末期，Electron 22 仍 EOL，不符合“最新成熟” |
| B. Python 3.15+ only | 绝对最新 | 3.15 仅发布约六周，且 `tree-sitter` 尚无 cp315 wheel，安装需要本地 C/C++ 工具链；3.14 生态更成熟 |
| C. 升级 Electron 并恢复桌面发布 | 桌面交付恢复 | 安装包仍未签名；用户明确选择“只升级，继续暂停” |
| D. 移除 Electron 桌面壳 | 供应链最小 | 用户未选择；桌面壳仍是可选能力 |

### 后果

#### 正面

- Python/Node/Electron 全部处于 2026-11 的受支持或最新 LTS 线；
- 去掉 Windows 7/8/8.1 与老 glibc 的兼容包袱，CI 与文档不再维护无法验证的组合；
- Electron 不再有 EOL 运行时问题，后续只需在 2027-04 前决定下一次 major 升级；
- CI 矩阵固定为 Python 3.14 × Ubuntu/Windows，不声明未验证的 3.15 组合；依赖 `requirements-dev.txt` 全量锁定。

#### 负面 / 代价

- 破坏性变更：Python 3.11–3.13、Node 22、Windows 7/8/8.1 用户无法直接使用 v1.2.0；需要继续使用旧环境时应固定 `v1.1.0`。
- 本机与 CI 需要安装/拉取 Python 3.14、Node 26 与 Electron 45；首次安装体积增大。
- 桌面安装包仍不发布，Electron 45 只通过源码构建与 CI 语法/运行时检查验证，未做双平台安装/升级/卸载矩阵。
- `npm audit` 仍需持续跟踪 Electron/构建链公告；升级不等于审计为零。

### 验证方式

- Python 3.14.10 本机：`pytest` 全量、ruff check/format、mypy、coverage gate、wheel 构建与干净 venv 安装；
- Python 3.15.2 本机：创建隔离 venv 后安装 `requirements-dev.txt` 失败，定位为 `tree-sitter==0.26.1` 无 cp315 wheel；该组合不纳入支持矩阵，已在此记录；
- CI：Python 3.14 × Ubuntu/Windows 全量通过；Node 26 下 web/playwright/distribution/desktop job 通过；
- Electron：`node --check apps/desktop/main.js`、`node --check apps/desktop/preload.js`、`electron --version` 返回 45.4.1；`npm ci` 锁文件一致；
- 文档：`rg` 检查当前文档不再声明 Python 3.11–3.13、Node 22、Electron 22 或 Win7 为支持范围（历史报告/ADR 除外）；
- 发布：`release.yml` desktop job 仍为 `if: false`，`publish.needs` 仅含 `python-dist`。

### 参考

- Python 3.14.10（支持基线）与 3.15.2（已评估，暂不支持）：<https://www.python.org/downloads/>
- Node 26.13.1 LTS：<https://nodejs.org/dist/index.json>
- Electron 45.4.1 / 支持至 2027-04-27：<https://endoflife.date/electron>
- ADR-0001（语言与工具链基线）
- ADR-0003（依赖锁定与 CI 矩阵）
- ADR-0013（Electron 22 薄壳）
- ADR-0015（Electron 运行时 EOL 处置）

---

<a id="adr-0018"></a>

## ADR-0018：CBOM 目标规范版本与只读映射策略

| 项目 | 内容 |
|---|---|
| 状态 | Accepted |
| 日期 | 2026-11-23 |
| 决策者 | CryptaLoom 维护者（诸斯涵） |
| 相关阶段 | v1.2（v1.2.1—v1.2.4） |
| 影响范围 | 新增 `cryptaloom.cbom` 只读适配器、CLI/API 导出、Web 展示、运行时依赖 `jsonschema`、随包 Schema 文件 |

### 背景

v1.2 的目标是让 CryptaLoom 的密码资产能被其他供应链/安全工具消费（PROJECT_PLAN_V2 §v1.2）。
内部 JSON（`cryptaloom.report/v1`）仍是唯一事实源，CBOM 是标准化**派生**输出。约束：

1. 不得自创标准字段；无法表达的信息必须显式 warning，不得静默丢失。
2. 适配器只读，不修改数据库与内部 JSON。
3. 离线可校验：Schema 随包固定版本，不依赖网络。
4. 隐私边界：`Project.root_path` 是唯一允许存绝对路径的字段，**不得**进入导出文件；
   证据只存摘要与相对路径，导出同样不得包含源码原文或密钥材料。
5. 四维独立（confidence / finding_status / review_status / evidence_type）不得被压成一个分。

规范核验（2026-11-23，官方来源）：

- CycloneDX **1.7** 于 2025-10-21 发布，是 1.x 系列最终版；当前最新 Schema 补丁 release 为
  **1.7.2**（2026-09-17，CycloneDX/specification GitHub release，非 prerelease）。
- **ECMA-424 第 2 版（2025-12）** 即 CycloneDX v1.7（第 1 版 2024-06 对应 v1.6）；
  ISO/IEC DIS 27055 正在走流程。CBOM 能力自 1.6 引入，1.7 延续并扩展。
- CycloneDX 2.0 于 2026-08-05 公告，预计 2026 秋发布、12 月 Ecma 批准；核验日尚未正式发布，
  主流工具（cyclonedx-npm 等）默认仍为 1.7。
- 1.7 JSON Schema 为 **draft-07**，`algorithmFamily` / `ellipticCurve` 通过相对 `$ref` 引用
  子 Schema `cryptography-defs.schema.json`（94 个算法族、246 条曲线，含 SM2/SM3/SM4/SM9/ZUC
  与 `oscaa/SM2` 曲线）。本地校验必须同时携带两个文件并注册相对引用。

### 备选方案

| 方案 | 优点 | 缺点 | Windows/Linux 影响 |
|---|---|---|---|
| A：目标 1.7，随包 1.7.2 Schema，只读 adapter 消费内部报告 payload | 正式 Ecma 标准、工具生态默认版本、CBOM 字段齐全、离线校验、不污染内部模型 | 需新增运行时依赖 jsonschema；1.7 之后 2.0 发布时需再评估 | 无差异（纯 Python + JSON） |
| B：目标 1.6 | 更早的 CBOM 版本、部分旧工具只认 1.6 | 非当前正式版；1.7 向后兼容 1.6 消费方，选 1.6 无收益 | 无差异 |
| C：等 2.0 发布再做 | 一步到位 | 核验日未发布、无正式 Schema、阻塞 v1.2；2.0 批准在 2026-12 | 无差异 |
| D：adapter 直接读 SQLite 重建资产 | 少一层 | 与报告口径分叉，违反「四格式同一事实源」；重复实现聚合/复核逻辑 | 无差异 |

### 决策

选 **A**，并固定以下契约：

1. **默认 `specVersion: "1.7"`**；Schema 文件取自 CycloneDX/specification **tag 1.7.2**，
   随包置于 `src/cryptaloom/cbom/schema/`（`bom-1.7.schema.json` + `cryptography-defs.schema.json`），
   记录来源 URL、tag 与 SHA-256。不选 B/C/D 的理由见上表。
2. **adapter 输入是 `ReportService.build()` 的 payload**（与 JSON/HTML/SARIF/Web 同一事实源），
   输出 `(bom_dict, warnings)`；不写库、不改内部 JSON。CLI 与 API 共用同一 adapter。
3. **扩展一律走 `properties`，命名空间 `cryptaloom:`**（name/value 均为 string，复杂值 JSON 编码）。
   不发明标准字段；标准没有的语义（confidence、finding_status、review_status、evidence_types、
   limitations、unknown_fields、内部 algorithm_id、相对源码位置、摘要）全部进 properties。
4. **映射不出的标准字段一律省略 + warning**，不填猜测值：
   `classicalSecurityLevel`/`nistQuantumSecurityLevel`（注册表只答「是什么」不答「够不够安全」）、
   `executionEnvironment`/`implementationPlatform`/`certificationLevel`（静态分析无法证明）。
   `algorithmFamily`/`ellipticCurve` 仅在命中官方枚举时填写，否则省略并把内部值留在 properties。
5. **扫描完整性用原生 `compositions`**：completed 且未截断 → `complete`；partial/截断 → `incomplete`；
   failed/cancelled/非终态 → `unknown`。详细 scope/统计进 properties，不冒充原生字段。
6. **证书/协议/密钥材料**：`assetType` 的 `certificate`/`protocol`/`related-crypto-material`
   映射规则在映射文档中定义，但 v1.2 **不产出**这三类组件——扫描报告 payload 不含证书实体
   （SM2Certificate 仅 CLI 只读）、协议端点与密钥材料（模型设计上不存敏感原文）。
   这是显式范围边界，不是静默丢失；导出 summary 会说明。
7. **隐私**：导出只含相对路径；`root_path`、源码原文、参数敏感值一律不出现在 CBOM。
8. **稳定排序**：components/dependencies/properties 按 ref/name 排序；`serialNumber` 用
   UUIDv5(project_id, scan_id) 稳定派生；`metadata.timestamp` 取报告生成时间（唯一非确定字段，
   测试用固定 clock）。
9. **jsonschema 升为运行时依赖**（`>=4.23,<5`，原仅在 dev）：本地校验是产品功能而非开发工具。
   用 `referencing.Registry` 注册两个 Schema 的相对引用，draft-07 校验器。

### 后果

#### 正面

- 导出物可被 Dependency-Track 等消费方按正式标准读取；Ecma 标准背书。
- 内部模型零污染；四维证据语义经 properties 完整保留，消费方可选择性忽略。
- 离线校验 + 固定 Schema tag，CI 与用户环境结果一致。

#### 负面 / 代价

- 新增运行时依赖 jsonschema（及其 referencing/attrs 闭包），wheel 体积略增。
- properties 扩展是「可保留但非标准语义」：不读 `cryptaloom:` 命名空间的工具会忽略证据维度，
  这是标准本身的表达边界，文档必须写明。
- 2.0 发布后需新 ADR 评估升级（1.x 已冻结，短期无破坏风险）。

#### 需要后续处理

- [x] 映射文档 `docs/architecture/cbom-mapping.md`（v1.2.1）
- [ ] v1.2.2 adapter + 测试；v1.2.3 CLI/API + 随包 Schema + 本地校验；v1.2.4 Web/文档/互操作
- [ ] CHANGELOG、README、data-model、release-process（Schema 文件进 wheel/sdist 的打包断言）

### 验证方式

- v1.2.3：导出文件用随包官方 Schema 本地校验通过（含空项目/candidate/unknown/多用途）；
  故意构造非法 BOM 必须校验失败并给出原因。
- v1.2.4：真实扫描 fixture 导出通过校验；证据扩展逐项保留；CI distribution job 断言
  Schema 文件存在于 wheel 与 sdist。
- 托管 CI 全矩阵（Windows/Linux）通过。

### 参考

- PROJECT_PLAN_V2.md §v1.2（v1.2.1—v1.2.4）
- CycloneDX Specification Overview：https://cyclonedx.org/specification/overview/
- ECMA-424 2nd edition（2025-12）：https://ecma-international.org/publications-and-standards/standards/ecma-424/
- CycloneDX/specification releases（1.7.2，2026-09-17）：https://github.com/CycloneDX/specification/releases
- Schema：https://github.com/CycloneDX/specification/blob/1.7.2/schema/bom-1.7.schema.json
  与 `cryptography-defs.schema.json`（同 tag）
- Authoritative Guide to CBOM（Second Edition）：https://cyclonedx.org/capabilities/cbom/
- 核验日期：2026-11-23（Asia/Shanghai）

---

<a id="adr-0019"></a>

## ADR-0019：恢复 Electron 桌面壳的本地构建与运行（托管打包发布维持暂停）

| 项目 | 内容 |
|---|---|
| 状态 | Accepted（2026-11-24 用户指示恢复桌面壳；同日明确托管 CI/Release 打包发布继续暂停） |
| 日期 | 2026-11-24 |
| 决策者 | 项目所有者（用户） |
| 相关阶段 | v1.2.0（桌面壳本地能力恢复） |
| 影响范围 | `apps/desktop/*`、`docs/release-process.md`、`docs/compatibility.md`、`docs/security-boundaries.md`、`docs/user-guide/install.md`、`README.md`、`README.en.md`、`CONTRIBUTING.md`、`CHANGELOG.md` |

### 背景

v1.1.1 按用户授权暂停了新桌面包的**发布**（ADR-0015），v1.2.0 将 Electron 从 EOL 的 22.3.27 升级到受支持的 **45.4.1**（Chromium 156 / Node 24，上游支持至 2027-04-27；v1.5.4 起补丁版为 45.5.0，见 ADR-0022）后，暂停的唯一理由变成**安装包未签名**（ADR-0017）。暂停期间的配置是：

- `release.yml` 的 `desktop` job 以 `if: ${{ false }}` 关闭并改名 `(PAUSED)`，`publish.needs` 不含 `desktop`；
- `ci.yml` 的 `desktop` job 只做 `node --check` 与 `electron --version` 解析，不构建安装包、不上传 artifact；
- 桌面壳源码与薄壳行为（同源加载、无 Node 渲染器、导航锁、CSP、单实例、只清理自启进程）始终完好。

2026-11-24 用户先指示“恢复当前项目的桌面壳”，随后明确边界：**CI/Release 的打包与发布暂停，CI 额度已用尽，也不提交新的 Release**。因此本次恢复的对象是**本地桌面能力**（运行、演示、按需本地构建），而不是托管打包发布链。

### 决策

1. **桌面壳恢复为可用的本地能力**：`npm ci` 后用 `npm run start --workspace cryptaloom-desktop` 启动；壳按既有顺序查找 CLI（`CRYPTALOOM_BIN` → 平台 venv → `PATH`），启动 `cryptaloom serve --port 8765`，健康检查通过后加载回环 Web UI，退出只终止自己启动的进程。
2. **本地打包保留但仅限自用/演示**：`npm run dist:win|dist:linux --workspace cryptaloom-desktop` 可产出 NSIS/AppImage/deb，写入 `release-desktop/`（已 gitignore）。这些产物**不作为发布物**，不进入版本控制，也不承诺安装矩阵。
3. **托管 CI 维持暂停**：`ci.yml` 的 `desktop` job 保持只做源码语法检查与 `electron --version` 解析，不恢复安装包构建、产物断言或 artifact 上传。恢复托管构建需要用户明确指令，并受 CI 额度约束。
4. **Release 维持暂停**：`release.yml` 的 `desktop` job 保持 `if: false` 与 `(PAUSED)` 命名，`publish.needs` 只含 `python-dist`；不创建 tag、不提交新 Release，现有 v1.1.0 Release 保持不变。
5. **unsigned 披露保留**：任何本地构建产物均为 unsigned，不得在文档或 UI 中暗示已签名；若将来发布，`SHA256SUMS` 只能描述完整性。
6. **不改安装身份**：`appId`（`io.cryptaloom.desktop`）、`productName`、安装目录、快捷方式与卸载项保持不变。

### 备选方案

| 方案 | 结果 | 未采用原因 |
|---|---|---|
| A. 恢复 CI 打包 + Release 发布（含桌面包） | 完整分发链 | 用户明确要求 CI/Release 暂停、额度用尽、不提交新 Release |
| B. 恢复 CI 构建但只在 CI 留 artifact | 分发面小 | 仍消耗 CI 额度，且无发布意义 |
| **C. 恢复本地运行与本地打包，托管链维持暂停（采用）** | 桌面壳可用、可演示，不触发计费与发布 | 本地打包能力完整，托管侧保持零消耗 |
| D. 继续完全冻结桌面壳 | 零风险 | 用户要求恢复桌面壳，且运行不依赖托管资源 |

### 后果

#### 正面

- 桌面端恢复可用：窗口、后端自启、健康检查、退出清理均可实机演示；
- 本地能产出可安装的 NSIS/AppImage/deb，用于自用与演示；
- 托管 CI 与 Release 零新增消耗，不产生新 Release，也不扩散 unsigned 安装包；
- 安装身份未变，历史 1.0.0 安装可平滑升级到本地 1.2.0 包。

#### 负面 / 代价

- 没有托管构建证据：桌面打包只在本地验证，CI 不含安装包构建；
- 无发布渠道：外部用户拿不到 1.2.0 桌面包，只能从源码自建；
- unsigned 风险仍在（SmartScreen 提示未知发布者）；
- Linux 包仍受 glibc 下限约束（Ubuntu 22.04+/Debian 12+），Windows 仅 10/11 x64。

#### 需要后续处理

- [ ] 托管 CI 恢复后，再决定是否恢复 desktop 打包 job（需用户明确指令）
- [ ] 评估代码签名证书与密钥管理（独立 ADR）
- [ ] 桌面端安装 → 启动 → 卸载矩阵在 Windows 10/11 与 Ubuntu LTS 上留档（按需，不强绑 CI）
- [ ] 发布桌面包时补 `SHA256SUMS` 与 unsigned 披露

### 验证方式

- `yaml.safe_load` 解析两个 workflow：`ci.jobs.desktop` 仍只有 Checkout / Set up Node.js / npm ci / Check desktop shell sources；`release.jobs.desktop.if == '${{ false }}'`、名称含 `(PAUSED)`、`publish.needs == ['python-dist']`。
- 本地 `npm run dist:win --workspace cryptaloom-desktop` 产出 `release-desktop/CryptaLoom-1.2.0-win-x64.exe`。
- 本地 `CRYPTALOOM_BIN=.venv/Scripts/cryptaloom.exe npm run start --workspace cryptaloom-desktop` 实机启动：窗口标题 CryptaLoom、`/api/health` 200、首页加载、关闭后后端进程退出。
- 事件记录：不创建 tag、不触发 release workflow、不推送 `release-desktop/` 产物。

### 参考

- ADR-0013（Electron 薄壳技术形态，仍然有效）
- ADR-0015（发布暂停决定与历史验证记录）
- ADR-0017（Electron 45.4.1 运行时基线）
- ADR-0014（wheel 内嵌 Web、per-user 安装、unsigned + SHA256）
- `.github/workflows/ci.yml`、`.github/workflows/release.yml`

---

<a id="adr-0020"></a>

## ADR-0020：本地 API 请求守卫、备份与桌面生命周期

- 状态：Accepted
- 日期：2026-11-25
- 相关：[ADR-0005](#adr-0005)、[ADR-0013](#adr-0013)、[ADR-0019](#adr-0019)
- 影响范围：`src/cryptaloom/api/`、`src/cryptaloom/storage/repositories.py`、`apps/web/`、`apps/desktop/`、集成/E2E 测试

### 背景

CryptaLoom 的本地 API 默认只绑定回环地址，且没有账号、Cookie 或 token。仅靠“无 CORS 响应头”和“只绑 127.0.0.1”不足以覆盖两类浏览器侧风险：

1. 跨站表单或简单 `POST` 可以发起状态改变请求（例如关闭服务、清理数据），CORS 只限制读取响应，不阻止请求到达；
2. DNS rebinding 可以让恶意页面以攻击者域名访问本机端口，并让浏览器把回环 API 误认为同源。

同时，数据清理前的备份、运行中项目的删除、桌面壳对“本地服务是否真的是 CryptaLoom”的判定，都是此前审计发现的薄弱点。Web 端还缺少跨页面的项目上下文，导致同一项目需要在多个页面重复选择。

### 决策

#### 1. 统一 Host / Origin 请求守卫

`api/security.py` 的 `LocalRequestGuard` 在路由前执行：

- `Host` 必须是回环名（`127.0.0.1`、`localhost`、`[::1]`、`::1`）；缺失或非回环 `Host` 返回 403。IPv6 Host 的方括号与端口被显式解析，不靠字符串包含判断。
- `GET` / `HEAD` / `OPTIONS` 不检查 `Origin`，保留只读访问与开发工具的通路。
- 非安全方法若携带 `Origin`，只接受回环 origin（协议为 `http`/`https`，端口不限）；`Origin: null`、外部 origin 返回 403。`Sec-Fetch-Site: cross-site` 同样拒绝。
- 无 `Origin` 的 CLI、curl 与 `TestClient` 请求仍可通过；这不等于“没有认证”，公开绑定仍必须自行加认证和防火墙。

这样既不把本地开发端口（Vite 5173、Playwright 随机端口）误伤，也阻止跨站写请求和 DNS rebinding。GET 响应仍受浏览器同源策略保护；CORS 头依然不发送。

#### 2. 健康检查带服务标识

`GET /api/health` 增加 `service: "cryptaloom"`（默认值兼容旧客户端）。桌面壳必须同时校验 HTTP 200、`status=ok`、`service=cryptaloom` 和非空 `version`，避免 8765 被其他服务占用时误判为本地 API。

#### 3. 备份是一等数据生命周期能力

新增 `GET /api/admin/backup`：用 SQLite online backup 生成一致性快照，作为 `application/vnd.sqlite3` 下载；临时文件在响应完成后由后台任务删除。默认文件名 `cryptaloom-backup-YYYYMMDD-HHMMSS.sqlite3`。Web 设置页在清理数据前提供“下载数据备份”，并在确认文案中明确清理不会自动备份。

#### 4. 运行中项目不能删除

`ProjectRepository.delete` 在事务内检查 `queued` / `running` 扫描；有活动扫描时抛 `ConflictError`，API 返回 409，避免删除项目后后台线程继续写入孤儿记录。项目删除仍允许删除没有活动扫描、只有已完成/失败历史记录的项目。

#### 5. 桌面壳身份与受限 IPC

- Windows AppUserModelID 与 `apps/desktop/package.json` 的 `appId` 统一为 `io.cryptaloom.desktop`。
- Web 页面带 `<meta name="cryptaloom-ui" content="1">`；桌面壳加载前验证该标记，并继续校验健康检查，缺失/被占用时显示明确错误页。
- preload 在保留 `apiBaseUrl`、`platform`、`versions` 之外，增加 `chooseDirectory()` 与 `quit()`。主进程只接受来自回环 HTTP 页面的调用帧；目录选择使用原生目录对话框，退出走 `app.quit()`，不在渲染器暴露任意 IPC。
- 目录选择、项目级扫描配置编辑和退出桌面应用均通过已有 API/桌面桥完成，不新增可远程调用的 HTTP 管理面。

#### 6. 项目上下文是应用级状态

Web 端新增 `ProjectScopeProvider`，顶栏“当前项目”与资产/PQC/Guomi/迁移/验证/图页面共享选择。选择写入 hash 的 `project` 查询参数，刷新/深链接可恢复；初始化时从 hash 读取，页面仍保留自身的项目选择作为无 Provider/测试环境的回退。

语义边界：

- 资产页严格使用全局选择；“全部项目”就是全部项目，不擅自挑选一个项目。
- 评估/迁移/验证/图页在全局为空时回退到页面本地选择或第一个项目；这与“所有页面共享同一个项目”的强绑定不同，UI 不把它表述为已强制统一。
- 顶栏切换不清理关系图的局部 focus，图页只负责自己的项目选择；这是当前接受的 UX 边界。

### 后果

**得到的好处**

- 跨站写请求、DNS rebinding 与端口误判都有明确的拒绝路径和测试；
- 清理数据前有可下载的一致性备份，运行中项目不会被删除；
- 桌面壳对 UI/服务身份有双重校验，目录选择与退出不再依赖用户手填路径或杀进程；
- 项目上下文在页面间可预期地复用，刷新和深链接不丢失。

**承担的成本**

- `Host` 守卫对反向代理/自定义域名不友好：这类部署必须把 Host 规范为回环名或自行扩展允许集合，本项目仍不推荐公开绑定。
- 备份会短暂占用磁盘空间；大库下载耗时由 SQLite backup 和 HTTP 传输决定。
- 全局项目选择是前端上下文，不是数据库级“当前项目”；API 仍按显式 `project_id` 操作，不能把 UI 状态当作授权边界。
- 关系图在顶栏切换后保留 focus 是已知边界，后续若统一“全局为空=无项目”需要单独调整页面契约。

**明确不做的事**

- 不加 token、Cookie 或内置账号体系来“模拟认证”；
- 不让备份端点在未授权情况下变成远程数据库导出；
- 不把桌面目录选择/退出做成可被任意网页调用的 HTTP 路由；
- 不通过全局选择隐式改变项目归属或扫描目标。

### 相关实现

- `src/cryptaloom/api/security.py`、`api/app.py`、`api/schemas.py`
- `src/cryptaloom/storage/repositories.py`
- `apps/web/src/project-scope.tsx`、`project-scope-context.ts`、`App.tsx`
- `apps/desktop/main.js`、`preload.js`、`apps/web/index.html`
- `tests/integration/test_api.py`、`tests/e2e/v12.spec.ts`、`tests/e2e/electron.spec.ts`

---

<a id="adr-0021"></a>

## ADR-0021：Java 字节码解析依赖与无 JVM 的 JAR 读取边界

| 项目 | 内容 |
|---|---|
| 状态 | Accepted（2026-11-25，v1.4.5） |
| 日期 | 2026-11-25 |
| 决策者 | 项目所有者（用户）/ AI Agent 执行 |
| 相关阶段 | v1.4.5 JAR 静态元数据和字节码发现 |
| 影响范围 | `src/cryptaloom/inventory/jar.py`、`pyproject.toml`、`requirements-dev.txt`、`docs/compatibility.md`、`docs/security-boundaries.md`、`docs/user-guide/cli.md`、`docs/reports/v1.4-summary.md` |

### 背景

v1.4.5 要求安全读取 JAR，不加载、不执行 JAR；如需字节码分析，先选用维护良好的解析工具并说明 Windows 兼容性。CryptaLoom 的运行时基线是 CPython 3.14；引入 JVM、GraalVM 或外部 `javap` 会把“静态读取”变成“需要 JDK 环境”的依赖，也会扩大攻击面。

### 决策

1. **不使用 JVM、不调用 `javap`**：JAR 只按 ZIP 读取，`.class` 文件用纯 Python 解析；不加载类、不执行代码、不落盘解压。
2. **选用 `javainspect==1.1.0`**：其 `parse_class_bytes` 直接解析常量池、方法、字段与 `Code` 属性；发布 wheel 为 `py3-none-any`，Windows/Linux 均可安装，不依赖本机 JDK。实测可解析 JDK 24 编译的 class 文件。
3. **固定传递依赖**：`javatools==1.6.0`、`CT3==3.4.0.post5`、`six==1.17.0`；在 `pyproject.toml` 声明 `javainspect>=1.1,<2`，在开发锁定文件固定精确版本。
4. **安全优先于覆盖**：`zipfile` 预检拒绝绝对路径、盘符、`..`、NUL、加密 entry、symlink、重复 entry、超限 entry 与异常压缩比；高压缩比拒绝整个 archive。单 class 读取与累计解压都有上限。
5. **证据分层**：字节码命中使用独立 `EvidenceType.BYTECODE_CALL`，固定 `C1` / `candidate`，不写成 `AST_CALL`，不进入 `CALLS_API` 图边，不冒充源码 confirmed。
6. **不读取密钥材料**：只读 Manifest、`pom.properties` 与 `.class`；不读取私钥、密钥库或密码。

### 备选方案

| 方案 | 结果 | 未采用原因 |
|---|---|---|
| A. 调用本机 `javap` 或启动 JVM | 解析最完整 | 需要 JDK、进程执行与 classpath 信任，违背“不执行 JAR”，跨平台与安全成本高 |
| B. 自研最小 class parser | 零第三方依赖 | 常量池/属性/指令边界维护成本高，容易在恶意 class 上出错 |
| **C. 纯 Python `javainspect` + `zipfile` 预检（采用）** | 无 JVM、Windows/Linux 可用、可控资源上限 | 依赖较新，长期维护性需跟踪；复杂反射/动态分派仍不建模 |
| D. 完全不做字节码，只读 Manifest | 最小攻击面 | 无法满足 v1.4.5 的常见 JCA/JCE 字节码发现要求 |

### 后果

#### 正面

- 用户无需安装 JDK 即可检查 JAR；
- 不执行目标代码，不落盘解压，资源上限明确；
- 字节码与源码证据分开，报告不会把 JAR 命中当成源码 confirmed。

#### 负面 / 限制

- `javainspect` 1.1.0 较新，传递依赖较旧；需在升级时重新跑恶意 archive 与 JDK 24 fixture；
- 字节码只覆盖可稳定定位的常见 JCA/JCE 调用；反射、动态分派、跨方法别名不建模；
- JAR 当前只通过 `cryptaloom jar inspect` 使用，不进入 `scan` walker/API/报告；
- 无源码行号，location 使用 bytecode offset + method scope。

### 验证

`tests/unit/test_java_jar.py` 8 用例覆盖元数据、JCA/BC 发现、动态算法 unknown、自定义类不误报、Zip Slip/duplicate/symlink、zip bomb、archive/entry/class 上限、坏 class 不中断其他 entry、manifest 续行与 CLI；夹具 `tests/fixtures/detection/java/jar/cryptaloom-jca.jar` 为 5 classes、24 bytecode calls。

---

<a id="adr-0022"></a>

## ADR-0022：v1.5 的 Electron 支持复核与 45.5.0 升级

| 项目 | 内容 |
|---|---|
| 状态 | Accepted |
| 日期 | 2026-11-26 |
| 决策 | **保留 CLI + Web + 可选 Electron 薄壳；Electron 从 45.4.1 升级到 45.5.0；核心产品继续不依赖 Electron** |
| 替代/补充 | 补充 ADR-0017、ADR-0019；不改变安装标识、用户数据目录或发布暂停状态 |

### 1. 背景与事实

v1.5.4 要求核对 Electron 当前维护状态、项目使用情况，并在“仅 CLI+Web”“升级 Electron”“移除桌面壳”之间做明确选择。

2026-11-26 核对结果：

- Electron **45** 于 2026-10-20 进入 stable，上游计划支持到 **2027-04-27**；当前 `npm view electron version` 为 **45.5.0**（2026-11-24 发布），属于同一受支持 major 的补丁版本。
- 仓库此前固定 **45.4.1**（2026-11-19 发布），仍在 45.x 支持线内，但不是该线最新补丁。
- 项目中的 Electron 只做三件事：启动已安装的本地 `cryptaloom serve`、健康检查后加载 `127.0.0.1` Web UI、提供受限目录选择/退出 IPC。扫描、规则、数据库、报告、评估、迁移与验证全部在 Python CLI/Web 服务中，**不依赖 Electron**。
- 桌面安装包仍不发布；本地构建为 unsigned；托管 CI/Release 的桌面 job 保持暂停。安装标识（`io.cryptaloom.desktop`、`CryptaLoom`、AppUserModelId`io.cryptaloom.desktop`）和用户数据目录未改变。

### 2. 方案比较

| 方案 | 好处 | 代价/风险 | 结论 |
|---|---|---|---|
| A. 仅保留 CLI + Web，移除 `apps/desktop` | 攻击面最小；不再维护 Chromium/Electron 供应链；CLI/Web 已完整可用 | 失去双击启动、原生目录选择与“关闭即清理”的桌面体验；已有桌面壳历史与文档需归档 | 暂不选。当前桌面壳是可选薄壳，维护成本可控；若未来成为负担再按 ADR 移除 |
| B. 保留 Electron，升级到 45.5.0 | 保持桌面体验；使用当前受支持 major 的最新补丁；同一 major 内升级，破坏面小 | 需要更新 lockfile 并重跑桌面壳验收；仍承担 Electron 供应链与 unsigned 安装包披露 | **选择**。补丁升级不改变 API、安装标识或用户数据目录 |
| C. 保持 45.4.1 不升级 | 零代码改动 | 仍在支持线内，但落后两个补丁；下一次安全更新仍要处理 | 不选。v1.5 是明确的维护复核点，应在还能低成本升级时对齐最新补丁 |

不选“移除桌面壳”的理由不是否认它的成本，而是当前没有证据表明它阻碍核心产品；CLI/Web 的独立运行能力已由常规测试覆盖。若 Electron 45 在 2027-04-27 前无法升级到下一个受支持 major，或桌面壳开始要求破坏安装标识/数据目录的变更，则重新评估移除。

### 3. 安全复核（升级后）

| 检查项 | 现状 | 结论 |
|---|---|---|
| `sandbox` | `webPreferences.sandbox: true` | 保持 |
| `contextIsolation` / `nodeIntegration` | `true` / `false`；渲染器只能通过 `contextBridge` 看到冻结的 `cryptaloomDesktop` | 保持 |
| CSP | 对回环响应注入 `default-src 'self'`、`script-src 'self'`、`connect-src 'self'`、`object-src 'none'`、`frame-ancestors 'none'`；状态页使用 `default-src 'none'` | 保持 |
| IPC | 仅 `choose-directory` 与 `quit`；处理前校验 `senderFrame.url` 必须是回环 HTTP 页面 | 保持 |
| 导航/新窗口 | `will-navigate` 只允许 `BASE_URL` 同源或本地状态页；`setWindowOpenHandler` 一律拒绝 Electron 新窗口，https 链接交给系统浏览器 | 保持 |
| 本地进程 | 只结束自己启动的 `serve` 子进程；Windows 用 `taskkill /T`，Unix 用 `SIGTERM`；单实例锁防止重复壳 | 保持 |
| 安装/数据 | 未改 `appId`、`productName`、AppUserModelId、安装目录或用户数据目录 | 无破坏性变更，无需另行询问 |

### 4. 实施与验证

- `apps/desktop/package.json` 固定 `electron: "45.5.0"`（精确版本，不使用 `^`）；`package-lock.json` 同步为官方 npm registry 的 45.5.0。
- `electron --version` 返回 `v45.5.0`；`node --check apps/desktop/main.js` 与 `preload.js` 通过。
- 真实 Electron E2E（Windows）**1 passed**：1320×880 窗口、`cryptaloom-ui` 页面标记、健康服务标识、preload 桥、设置页与退出 IPC。
- 未做：Linux GUI 实机启动、Windows/Linux 安装/升级/卸载矩阵、安装包签名。它们仍是发布闸门，不阻塞 CLI/Web。
- 桌面发布状态不变：`release.yml` 的 desktop job 保持关闭，不提交新 Release；安装包 unsigned。

### 5. 后续触发条件

1. 2027-04-27 前复核 Electron 46/47 等受支持 major；若无法升级，启动“移除桌面壳”评估。
2. 任何安装标识、用户数据目录、签名或自动更新变更必须先获得用户明确同意。
3. 桌面壳不得成为扫描/CLI/Web 的运行时依赖；核心功能测试不得要求 Electron。

### 6. 参考

- Electron 发布日程：<https://releases.electronjs.org/schedule>
- Electron 45.0.0 发布说明：<https://releases.electronjs.org/release/v45.0.0>
- npm `electron` 版本与发布时间：<https://www.npmjs.com/package/electron>
- 相关 ADR：[0013](#adr-0013)、[0015](#adr-0015)、[0017](#adr-0017)、[0019](#adr-0019)、[0020](#adr-0020)


---

<a id="adr-template"></a>

## ADR-0000：架构决策记录模板

复制本节模板作为新 ADR 的正文，追加到本文件末尾、模板之前；编号递增，不要复用或改名。已接受的 ADR 不得修改结论，只能通过新 ADR 取代（在旧 ADR 顶部标注 `Superseded by ADR-XXXX`）。

---

### 标题

`ADR-NNNN：<一句话决策>`

| 项目 | 内容 |
|---|---|
| 状态 | Proposed / Accepted / Deprecated / Superseded by ADR-XXXX |
| 日期 | YYYY-MM-DD |
| 决策者 | 角色或人名 |
| 相关阶段 | P0 / v0.x |
| 影响范围 | 模块、CI、数据模型、用户操作 |

### 背景

现在面临什么问题？有哪些约束（跨平台、隐私、依赖、时间、团队规模）？如果只是"想换个框架"，请说明真实痛点。

### 备选方案

| 方案 | 优点 | 缺点 | Windows/Linux 影响 |
|---|---|---|---|
| A | | | |
| B | | | |

### 决策

选择哪个方案，为什么。必须写明**不选其他方案的具体理由**。

### 后果

#### 正面

#### 负面 / 代价

#### 需要后续处理

- [ ] 文档更新位置
- [ ] 迁移步骤（如涉及数据或配置）
- [ ] 测试补充

### 验证方式

如何证明该决策在实践中有效？例如 CI 矩阵、基准数据、用户安装验证。

### 参考

链接到 `docs/PROJECT_PLAN_V2.md` 章节、外部文档或讨论记录。
