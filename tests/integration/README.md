# tests/integration — 集成测试

拼接真实组件、但**不启动子进程**：真实 SQLite 文件、真实临时项目树、真实 FastAPI `TestClient`、
就地调用 CLI 的 `main()`。这一层追求分支覆盖率，跑得快。

## 当前内容（v1.4）

| 文件 | 数量 | 覆盖重点 |
|---|---|---|
| `test_repositories.py` | 20 | 仓储往返、重复路径冲突、条目聚合、`mark_interrupted`、清库保留 schema、设置值形状校验、活动扫描删除冲突 |
| `test_scan_service.py` | 15 | 同步扫描的真实计数、截断 → `partial`、根目录消失 → `failed`、取消、崩溃恢复幂等、后台线程 + spawn 池 |
| `test_api.py` | 64 | 全部路由、图查询（空图/过滤/focus 邻域/404/400）、状态码映射（400/404/409/422/500/501）、`extra="forbid"`、回环地址判定、Host/Origin/Sec-Fetch-Site 守卫、健康 `service`、SQLite 备份快照、活动扫描删除 409 |
| `test_cli.py` | 39 | 每个命令的正文与退出码、`jar inspect` 文本/JSON 与无效 JAR、`graph show` 文本/JSON、`graph trace` 邻域、`doctor` 在坏数据目录上的降级、`serve` 横幅与告警、`--workers` |
| `test_detection_engine.py` | 30 | 置信度策略、C3 条件、计数、上限 |
| `test_scan_detection.py` | 16 | 落库、迁移 v3/v4、重扫、跨进程安全 |
| `test_graph_build.py` | 8 | 真实扫描 → 七类边、确认调用才建边、模块/源码归属、跨平台 POSIX 键、增量更新、悬空边/端点类型/去重/环/限额、项目删除级联 |
| `test_assets.py` | 2 | 真实 SQLite 下跨扫描资产去重、行号漂移不分裂、current/historical 生命周期 |
| `test_asset_api.py` | 3 | `/assets` 分页/过滤/404、详情、图 focus 到资产 |
| `test_v05_regressions.py` | 9 | fixture 标注与资产隔离、旧资产 ID 迁移、大图/大列表有界、报告语义、Dashboard 契约、筛选空态 |
| `test_rule_coverage.py` | 2,053 | 规则 ↔ 夹具矩阵（含 Java/JAR 入口）、符号完整性、匹配契约、死分支边界 |
| `test_semantic_rules.py` | 1,034 | 逐规则语义 verdict（含 Java）、负例零命中、RSA/ECDSA/SM2 互斥、modern AEAD/密钥、参数与 unknown、schema `LATEST_VERSION` |
| `test_parallel_detection.py` | 2 | 串并行结果逐条一致、不可读文件不中断扫描 |
| `test_java_e2e.py` | 1 | Maven + Java 源码 → API 扫描 → Java findings → JSON/SARIF/CBOM/图 |

本层共 3,336 条测试（`pytest --collect-only -q tests/integration`）；全量 Python 套件 4,295 条收集、4,293 passed / 2 skipped（2026-11-25 本地，v1.4 完成后）。单元层的清单解析见 `tests/unit/test_manifest_parsers.py`（主路径 11 例）与 `tests/unit/test_manifest_edge_cases.py`（边界 16 例，合计 27 例，`manifests.py` 分支覆盖 100%），Java 清单另见 `tests/unit/test_java_manifests.py`，JAR 另见 `tests/unit/test_java_jar.py`。报告导出由 `test_cli.py` 与 `tests/e2e/test_cli_workflow.py` 覆盖，报告时点语义与压缩标记由 `test_v05_regressions.py` 覆盖，浏览器下载由 `tests/e2e/v05.spec.ts` 与 `v12.spec.ts` 覆盖。

## 与 E2E 的分工

- **这里**：调用 `main()` / `create_app()` 等入口函数，验证行为与分支；
- **`tests/e2e`**：用 `python -m cryptaloom` 真实子进程 + 真实 HTTP，验证「装出来的东西能用」。

只写 E2E 会漏覆盖率（子进程覆盖率不回传），只写集成会漏装配问题（入口点拼错、静态资源挂载失败）。
两层都要有。

## 约定

- 使用临时目录（`tmp_path`），不依赖仓库内固定路径；
- 不执行被扫描项目的任何代码；
- 断言中比较路径时使用正斜杠相对路径，保证 Windows/Linux 一致；
- 断言具体数字（`files_scanned == 3`）而不是「大于 0」，否则遍历回归时测试也不会失败。
