# ADR-0008：Crypto Asset Graph 的关系类型与证据边

## 标题

`ADR-0008：项目级资产图使用稳定节点/边 ID；依赖声明、链接线索与已确认调用是不同关系，不得相互升级`

| 项目 | 内容 |
|---|---|
| 状态 | Accepted |
| 日期 | 2026-11-21 |
| 决策者 | 架构 / 检测 / 存储（v0.4） |
| 相关阶段 | v0.4 |
| 影响范围 | `core/enums.py`、`core/models.py`、`inventory/`、`storage/migrations.py`、`services/`、CLI、API |
| 前置决策 | [ADR-0006](./0006-rule-matching-contract.md)、[ADR-0007](./0007-semantic-evidence-and-c3.md) |

## 背景

v0.3 能回答「这个 API 调用在做什么」，但仍把每次扫描的命中当作独立条目。v0.4 的任务是建立
软件包依赖、代码模块、密码库与 API 之间的关系，并支持从算法追到源码位置。最容易犯的错误是
把「`cryptography` 出现在 requirements.txt」当成「项目使用 cryptography 的 RSA 签名」：前者
只是可安装依赖，后者需要确认调用点。图模型必须在类型层面阻止这种升级。

同时，清单格式差异很大：Python/Node 的锁文件与 C/C++ 的 CMake/Makefile 产生不同强度的线索；
`setup.py` / `conanfile.py` 如果执行会违反「不运行被扫描代码」的硬约束。

## 备选方案

| 方案 | 优点 | 缺点 | 结论 |
|---|---|---|---|
| A. 单一 `DEPENDS_ON` 边，依赖即使用 | 实现最简单，图很小 | 把「声明」误报成「使用」，直接违反任务书负向断言 | 否决 |
| B. 只记录已确认 API 调用，不解析清单 | 无误报 | 无法回答包/库/模块关系，也看不到未调用依赖 | 否决 |
| C. 关系分型 + 每条边带证据 + 确认调用才建算法节点 | 语义可审计；依赖/链接/调用各自可查；负向测试可写 | 图比单一关系大；需要清单解析器和完整性校验 | 采用 |
| D. 全量调用图 / 包依赖传递闭包 | 理论上更完整 | 跨文件解析成本高，锁文件常不提供父依赖，强推会造假边 | 暂缓 |

## 决策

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

## 后果

### 正面

- 可以用 `graph show --relation calls_api` 只看已确认调用，用 `depends_on` 只看声明；
- `graph trace <node> --depth 3` 可从算法节点追到 API、源码文件与依赖库，且不会返回悬空边；
- 算法节点可从 `implements_algorithm` 反向追到 API、源码文件和模块；
- 依赖包没有调用时不会伪造算法资产；
- 同一项目反复扫描不会累积重复边，旧包/旧调用会被删除；
- 清单解析失败、未知格式、图截断都在扫描 warnings/errors 中可见。

### 负面 / 代价

- 图可能包含大量普通依赖包；用 4000/8000 限额换取可渲染性，超限会截断并告警；
- 锁文件通常不包含父依赖，无法构建真实包到包的传递树；因此只记录项目到包的传递条目，不伪造包间边；
- `setup.py` / `conanfile.py` 的项目仍缺少依赖，需用户改到数据型清单；
- v0.4 只有 CLI/API 查询，没有图页面；可视化留给 v0.5。

### 需要后续处理

- v0.5 图 UI 必须消费本 ADR 的边类型，不得把 `depends_on` 画成「已使用」；
- 若要做包到包的完整依赖树，需要引入锁文件父关系解析并新增 ADR 说明证据强度；
- 去重资产模型（`CryptoAsset`）仍需单独的聚合 ADR，不得把图节点直接重命名为资产；
- 新增清单格式时先补 fixture 和负向测试，再扩解析器。

## 验证

- `tests/unit/test_manifest_parsers.py`：直接/传递/链接线索、生态特定库映射、不执行脚本清单；
- `tests/integration/test_graph_build.py`：真实扫描生成七类边、依赖不产生算法节点、增量更新、悬空边拒绝、去重/环/限额；
- `tests/integration/test_api.py::TestGraph`、`tests/integration/test_cli.py::TestGraphCommand`：查询、过滤与 `focus`/`trace` 邻域；
- `tests/unit/test_migrations.py`：v4 图表落地。
