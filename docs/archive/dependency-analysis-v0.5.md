# 依赖分析与 Crypto Asset Graph（v0.4–v0.5，已归档）

> **归档说明**：图节点/关系契约已并入 `docs/architecture/data-model.md` 与 `docs/architecture/overview.md`；本文件保留 v0.4–v0.5 的首批清单覆盖、库归属映射与查询入口细节，作为历史实现记录。当前实现以 data-model 为准。

| 项目 | 内容 |
|---|---|
| 状态 | v0.4 已实现清单解析、图节点/边、增量更新、CLI/API 查询；v0.5 增加 `asset` 节点与图页面 |
| 代码 | `src/cryptaloom/inventory/`、`storage/repositories.py`、`services/inventory.py`、`apps/web/src/pages/Graph.tsx` |
| 上游依据 | `docs/archive/PROJECT_PLAN_V1.md` §12 v0.4、v0.5 与 §9.4 |
| 配套文档 | `docs/architecture/data-model.md`、`docs/adr/0008-crypto-asset-graph.md`、`docs/detection-boundaries.md` |

本文件回答三个问题：**图里有什么**、**每条边证明什么**、**哪些格式还不支持**。

---

## 1. 八类落库节点

| kind | key | 来源 | 不证明什么 |
|---|---|---|---|
| `project` | `prj_...` | 项目登记 | — |
| `module` | `module:src/app` | 扫描源码路径的父目录 | 不是构建系统模块，不证明编译/打包边界 |
| `source_file` | `file:src/app/sign.py` | 被发现并扫描的源码文件 | 不证明文件被构建产物包含 |
| `package` | `package:python:cryptography` | 清单/锁文件 | 不证明已安装、已导入、已调用 |
| `library` | `library:openssl` | 规则注册表 + 调用点/包名关联 | 包名同名不证明实际链接或版本 |
| `api` | `api:openssl:EVP_DigestInit_ex` | 已确认的 API 调用 | 不证明运行时执行 |
| `asset` | `asset:<asset_id>` | 跨扫描去重后的确认调用点 | 不证明运行时执行；同一算法在不同文件/用途仍是不同资产 |
| `algorithm` | `algorithm:sha256` | 已确认调用的语义结论 | 不证明强度、配置或运行时行为 |

v0.4 已有 project、module、source_file、package、library、api、algorithm 七类端点；v0.5 增加
`asset` 为第八类，通过 `source_file --contains--> asset` 与
`asset --implements_algorithm--> algorithm` 关联。
`protocol` 枚举为 v0.8 运行时证据预留，v0.5 不产出节点；图节点与去重资产不是同一张表的行，
不能把“同一算法在多个文件出现”直接读成一个资产。

## 2. 七类关系与证据

| relation | 证据类型 | 产生条件 | 限制 |
|---|---|---|---|
| `contains` | `SOURCE_TEXT` | 扫描路径的目录/文件归属；v0.5 也连接 `source_file → asset` | 路径推导，不是构建图 |
| `depends_on` | `DEPENDENCY_MANIFEST` | `DependencyRecord` 的 `direct` / `transitive` | 声明或锁条目；不证明加载 |
| `link_hint` | `DEPENDENCY_MANIFEST` | CMake `target_link_libraries`、Makefile `-l...` | 链接目标名；不证明链接成功 |
| `provides_library` | `DEPENDENCY_MANIFEST` | 包名与登记库同名的映射 | 版本、实际加载、符号来源未验证 |
| `calls_api` | `AST_CALL` | `Finding.is_confirmed` | 静态调用点；不证明运行时 |
| `uses_library` | `AST_CALL` | 确认 finding 带 `library` | 规则声明归属；不证明链接来源 |
| `implements_algorithm` | `AST_CALL` | 确认 finding 的 `algorithm` 非 `unknown` / `not_applicable`；v0.5 允许 `asset → algorithm` | 语义结论；不证明强度/执行 |

**硬性负向断言**：`depends_on` / `link_hint` 不产生 `algorithm` 节点，也没有 `rule_id`；
`candidate` / `degraded` finding 不产生任何 API 边。测试见
`tests/integration/test_graph_build.py::test_scan_builds_evidence_backed_graph`。

### 2.1 直接依赖 vs 传递依赖

- `direct`：项目清单明确声明（`pyproject.toml`、`package.json`、`conanfile.txt`、`vcpkg.json` 等）。
- `transitive`：只出现在锁文件（`poetry.lock`、`Pipfile.lock`、`package-lock.json`、`pnpm-lock.yaml`、classic/Berry `yarn.lock`）。
- `static_link`：构建文件的链接线索，落到 `link_hint`，**不计入包依赖数**。

同一包既被直接声明又出现在锁文件时，图仍保留两条带不同来源的边；``graph show`` 的
`direct_dependencies` 只统计「至少被直接声明一次」的唯一包，`transitive_dependencies` 只统计
「仅出现在锁文件」的唯一包。二者不是记录条数。

锁文件通常不提供父依赖，因此 v0.4 **不创建 package → package 的传递边**；宁可不画，也不编造
依赖树。这是任务书「没有证据不得建立确定关系」的直接结果。

## 3. 首批清单覆盖

| 生态 | 格式 | 读取方式 | 记录类型 |
|---|---|---|---|
| Python | `pyproject.toml`（PEP 621 / Poetry） | `tomllib` | direct |
| Python | `requirements*.txt` | 逐行解析，跳过 `-r` / URL / editable 并告警 | direct |
| Python | `poetry.lock` | `tomllib` `[[package]]` | transitive |
| Python | `Pipfile` / `Pipfile.lock` | TOML / JSON | direct / transitive |
| Python | `setup.cfg` | `configparser` `install_requires` | direct |
| Python | `setup.py` | **不执行** | warning |
| Node | `package.json` | JSON 四类依赖 | direct |
| Node | `package-lock.json` / `npm-shrinkwrap.json` | v3 `packages` 与 v1 嵌套 `dependencies` | direct root / transitive |
| Node | `pnpm-lock.yaml` | YAML `importers` / `packages` | direct / transitive |
| Node | `yarn.lock`（classic v1） | 解析 descriptor + `version`，workspace link 跳过 | transitive |
| Node | `yarn.lock`（Berry v2+） | `__metadata` YAML，解析 `npm:` descriptor + `version`，workspace link 跳过 | transitive |
| C/C++ | `CMakeLists.txt` | `find_package` / `target_link_libraries` | direct / static_link |
| C/C++ | `conanfile.txt` | `[requires]` 字面读取 | direct |
| C/C++ | `vcpkg.json` | JSON `dependencies` | direct |
| C/C++ | `meson.build` | `dependency('...')` | direct |
| C/C++ | `Makefile` / `GNUmakefile` | `-lssl` / `-lcrypto` / `-lgmssl` | static_link |
| C/C++ | `conanfile.py` | **不执行** | warning |

不支持格式不会静默成功：`ManifestParseResult.warnings` 记录 `manifest format not parsed by the current manifest parser`。
格式损坏记录 `errors`，扫描状态降为 `partial`。

## 4. 库归属映射

只把**生态明确且名称不歧义**的包映射到登记库：

| 生态 | 包名 | 登记库 |
|---|---|---|
| Python | `cryptography` | `cryptography` |
| Python | `pycryptodome` / `pycryptodomex` | `pycryptodome` |
| C | `openssl` / `libssl` / `libcrypto` / `tongsuo` | `openssl` |
| C | `gmssl` | `gmssl` |
| Node | 无 | 不映射 |

PyPI 包 `gmssl` 是 Python 实现，与 GmSSL C 库不是同一对象，因此**不做 Python 映射**。`crypto-js`
等 Node 包未登记为库，仍可作为 package 节点存在。

## 5. 图完整性

| 检查 | 行为 |
|---|---|
| 节点/边 ID | `stable_id` 以项目、类型、自然键、证据位置派生；同一关系重扫得到同一 ID |
| 去重 | 相同 `edge_id` 只保留第一条；重复计数写入 warnings |
| 悬空端点 | `validate_graph` 丢弃并记 error；仓储层再次拒绝（`ConflictError`） |
| 端点类型 | 每种 relation 只允许固定 source/target kind（如 `contains` 只能 project/module→module/file）；错配丢弃并记 error |
| 循环 | DFS 找环，丢弃闭环边并记 warning；不允许循环进入 UI/遍历 |
| 规模 | `max_nodes=4000`、`max_edges=8000`；超限截断并记 warning |
| 增量更新 | 仓储 upsert 新节点/边，删除本次未出现的旧行，保留 `first_seen_scan_id` |
| 级联删除 | 删除项目时 `graph_nodes` / `graph_edges` / `graph_builds` 一并删除 |

## 6. 查询入口

```powershell
# 全部节点/边（默认 100 节点、200 边）
.\.venv\Scripts\cryptaloom.exe graph show prj_xxx

# 只看包节点
.\.venv\Scripts\cryptaloom.exe graph show prj_xxx --kind package

# 只看已确认调用
.\.venv\Scripts\cryptaloom.exe graph show prj_xxx --relation calls_api

# 从一个算法节点向两侧追踪最多 3 跳：API、源码文件、库
.\.venv\Scripts\cryptaloom.exe graph trace prj_xxx nod_xxx --depth 3

# 机器可读
.\.venv\Scripts\cryptaloom.exe graph show prj_xxx --json
.\.venv\Scripts\cryptaloom.exe graph trace prj_xxx nod_xxx --depth 3 --json
```

HTTP：`GET /api/projects/{project_id}/graph?kind=package&node_limit=...&edge_limit=...`；
邻域追踪用 `?focus=nod_xxx&depth=3`，此时不能再同时传 `kind` / `relation`。

`kind` / `relation` 过滤后，`counts.by_kind` / `counts.by_relation` 只统计**本次匹配**的行，不再回显全项目总数；`counts.nodes` / `counts.edges` 仍是全项目总数。`trace` 返回的是诱导子图：所有返回边的两端都在返回节点集合内，避免出现悬空边。

不存在的项目或 `focus` 节点返回 404；非法 `kind` / `relation`、`focus` 与过滤器并用返回 400；尚无扫描的项目返回空图而不是错误。

## 7. 明确边界

1. 图不推断「依赖已使用」；`depends_on` / `link_hint` 只是声明/线索。
2. 图不证明运行时执行、动态导入、反射调用或宏展开后的符号。
3. 图不建立 package → package 传递树；锁文件没有父关系。
4. 图节点中的 `asset` 只是去重资产的图端点；资产清单本身由 `inventory.assets` 计算，不能从图节点数推断资产总数。
5. 图不做 PQC / 国密合规判断，也不给风险分。
6. v0.4 只有 CLI/API 查询；v0.5 已提供 `Graph.tsx` 图页面（项目/类型/关系过滤、局部展开、资产深链）。
