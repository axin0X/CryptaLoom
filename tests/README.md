# 测试指南

> **合并说明（2026-11-26）：** 本文件合并了原 `tests/e2e/README.md`、`tests/fixtures/README.md` 与 `tests/integration/README.md`。测试结构、夹具约定和运行方式只在这里维护；精确通过数、覆盖率与当前门禁以 [开发指南](../docs/development/README.md) 为单一事实源。

本目录按“验证目标”分层，不按框架分。测试通过数会随版本变化，因此本页不复制易漂移的总数；需要当前证据时看[开发指南 §5 质量证据](../docs/development/README.md#5-质量证据)。

## 1. 分层与职责

| 层 | 目录 | 驱动方式 | 主要回答的问题 |
|---|---|---|---|
| 单元 | `tests/unit/` | 直接调用函数/类 | 规则 Schema、解析器、语义、存储、报告字段等局部行为 |
| 集成 | `tests/integration/` | 真实 SQLite、真实临时项目、`TestClient`、就地调用 `main()` | 真实组件拼接后行为是否正确，分支是否覆盖 |
| 端到端 | `tests/e2e/` | 真实 `python -m cryptaloom` 子进程、真实 HTTP、真实文件 | “装出来的东西”能否按用户方式运行 |
| 跨平台 | `tests/cross_platform/` | 平台相关断言 | 路径、符号链接、大小写与换行等平台语义 |
| 夹具 | `tests/fixtures/` | 被上面各层读取 | 正例、负例、边界例与依赖清单样本 |

只写集成会漏掉入口点拼错、`[project.scripts]` 失效或静态资源挂载失败；只写 E2E 会漏分支覆盖率，因为子进程覆盖率不会回传父进程。两层都要有。

## 2. 运行

Windows：

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m pytest tests\integration -q
.\.venv\Scripts\python.exe -m pytest tests\e2e -q
.\.venv\Scripts\python.exe -m pytest -m "not e2e" -q
```

Linux：

```bash
.venv/bin/python -m pytest -q
.venv/bin/python -m pytest tests/integration -q
.venv/bin/python -m pytest tests/e2e -q
.venv/bin/python -m pytest -m "not e2e" -q
```

浏览器验收与 Electron：

```powershell
npm run test:e2e:install
npm run test:e2e
$env:CRYPTALOOM_E2E_ELECTRON = "1"
$env:CRYPTALOOM_E2E_CLI = (Resolve-Path ".\.venv\Scripts\cryptaloom.exe").Path
npm run test:e2e -- tests/e2e/electron.spec.ts
```

GitHub Actions 目前未启用；合并前以本地 Windows / Linux 完整测试、`scripts/check.ps1` / `check.sh` 和手工冒烟为准。

## 3. 夹具

### 3.1 目录

| 目录 | 用途 |
|---|---|
| `example_rule_pack/` | 规则包 Schema 夹具；只验证 schema/数据契约，不被检测器分析 |
| `detection/python/` | Python 正例、负例、边界例（stdlib / cryptography / PyCryptodome） |
| `detection/c/` | C 正例、负例、边界例（OpenSSL / GmSSL） |
| `detection/java/` | Java 正例、负例、边界例（JCA/JCE、Provider/BC、包名与空格路径、语法损坏文件）；`jar/` 为受控 JAR 与 6 个源文件 |
| `detection/java/jar/cryptaloom-jca.jar` | 5 classes / 23 bytecode calls；含 Manifest、`pom.properties` 与假 `secret/private.p12`，用于证明读取器不导出密钥材料 |
| `dependency/python/` | PEP 621、requirements、Poetry、Pipfile、锁文件；不执行 `setup.py` |
| `dependency/node/` | `package.json` 四类依赖、npm v1/v3 锁文件、pnpm lock、Yarn classic lock |
| `dependency/node/berry/` | Yarn Berry `yarn.lock`（`__metadata` YAML） |
| `dependency/node/v1/` | npm lockfile v1 嵌套 `dependencies`，避免与 v3 同名夹具冲突 |
| `dependency/c/` | CMake、conanfile.txt、vcpkg、meson、Makefile |
| `dependency/unsupported/` | 明确不执行的 `setup.py`，断言 warning 而非静默成功 |
| `dependency/project/` | 多语言端到端夹具：pyproject/requirements/package.json/package-lock/CMakeLists + `src/app` 源码 |

Maven/Gradle 清单夹具由 `tests/unit/test_java_manifests.py` 在 `tmp_path` 内生成，不落在仓库固定目录；Java 源码与 JAR 夹具位于 `detection/java/`。

### 3.2 命名与约束

文件名为 `<family>_<case>_<role>.<ext>`：`positive` 必须命中，`negative` 必须零 confirmed 命中，`boundary` 记录别名、遮蔽、动态参数或死分支等边界。

1. 每条规则变更至少要有正例和负例；`RuleDefinition` 会拒绝缺少夹具的 `api_detection` 规则。
2. 清单按数据读取，绝不执行项目代码；`setup.py` / `conanfile.py` 保持不支持并给出显式 warning。
3. 夹具必须是合成的；不要提交真实私钥、生产证书或专有源码片段。
4. 文件名描述的是用例，不是预期结论；失败测试不能靠改名“修好”。
5. 一个小文件只测一个行为。
6. 资产与图测试复用上述夹具；fixture 项目必须显式 `is_fixture=true` 或使用独立临时 SQLite，不能写入用户数据目录。`tests/e2e/serve_demo_fixture.py` 生成 25 个不同的 SHA-256 调用点并标记 `[FIXTURE]`。

`example_rule_pack/` 与检测夹具不同：它只验证规则包 JSON Schema 和质量门，没有检测器运行。

## 4. 集成测试重点

| 文件 | 覆盖重点 |
|---|---|
| `test_repositories.py` | 仓储往返、重复路径冲突、条目聚合、`mark_interrupted`、清库保留 schema、设置值形状校验、活动扫描删除冲突 |
| `test_scan_service.py` | 同步扫描真实计数、截断 → `partial`、根目录消失 → `failed`、取消、崩溃恢复幂等、后台线程 + spawn 池 |
| `test_api.py` | 全部路由、图查询（空图/过滤/focus 邻域/404/400）、状态码映射、`extra="forbid"`、回环地址判定、Host/Origin/Sec-Fetch-Site 守卫、健康 `service`、SQLite 备份快照、活动扫描删除 409 |
| `test_cli.py` | 每个命令的正文与退出码、`jar inspect` 文本/JSON 与无效 JAR、`graph show` 文本/JSON、`graph trace` 邻域、`doctor` 降级、`serve` 横幅与告警、`--workers` |
| `test_detection_engine.py` | 置信度策略、C3 条件、计数、上限 |
| `test_scan_detection.py` | 落库、迁移 v3/v4、重扫、跨进程安全 |
| `test_graph_build.py` | 真实扫描 → 七类边、确认调用才建边、模块/源码归属、跨平台 POSIX 键、增量更新、悬空边/端点类型/去重/环/限额、项目删除级联 |
| `test_assets.py` | 真实 SQLite 下跨扫描资产去重、行号漂移不分裂、current/historical 生命周期 |
| `test_asset_api.py` | `/assets` 分页/过滤/404、详情、图 focus 到资产 |
| `test_core_regressions.py` | fixture 标注与资产隔离、旧资产 ID 迁移、大图/大列表有界、报告语义、Dashboard 契约、筛选空态 |
| `test_rule_coverage.py` | 规则 ↔ 夹具矩阵（含 Java/JAR 入口）、符号完整性、匹配契约、死分支边界 |
| `test_semantic_rules.py` | 逐规则语义 verdict（含 Java）、负例零命中、RSA/ECDSA/SM2 互斥、modern AEAD/密钥、参数与 unknown、schema `LATEST_VERSION` |
| `test_parallel_detection.py` | 串并行结果逐条一致、不可读文件不中断扫描 |
| `test_java_e2e.py` | Maven + Java 源码 → API 扫描 → Java findings → JSON/SARIF/CBOM/图 |

集成层追求分支覆盖率并保持快速；报告导出、时点语义和浏览器下载分别由 `test_cli.py`、`test_core_regressions.py` 与 `tests/e2e` 覆盖。

## 5. CLI E2E

`tests/e2e/test_cli_workflow.py` 以真实子进程和真实 HTTP 验证：

| 分组 | 内容 |
|---|---|
| 版本与自检 | `--version`、无参数打印帮助、未知命令退出码 2、`doctor` 报告真实数据目录 |
| 项目命令 | `add`/`list`/`remove` 往返、空库提示、重复路径 → 退出码 4、路径不存在 → 2 |
| 扫描与报告 | 真实计数、检测已装配、文本/JSON/HTML/写文件报告形态、未知 id → 4 |
| 数据命令 | `path`、`clear` 无 `--yes` 被拒、`clear --yes`、`--purge-file` 真的删掉文件 |
| 服务 | 真实 `serve` 子进程：健康检查、经 HTTP 完成一次扫描、`/api/admin/shutdown` 优雅退出且退出码 0 |

约定：每例独立临时数据目录；HTTP 用 `http.client` 直连 `127.0.0.1`，忽略代理环境变量；端口用 `socket.bind(("127.0.0.1", 0))` 探测；子进程有超时，`serve` 在 `finally` 终止；只通过公开 CLI/HTTP 接口断言。

## 6. Playwright 与 Electron

- `core-regressions.spec.ts`：真实 FastAPI/SQLite + Vite，夹具含 25 个 SHA-256 调用点；覆盖搜索、算法/操作筛选、分页、详情抽屉、批量复核、JSON/HTML 下载、图过滤/局部展开、深链接、Dashboard 刷新、PQC 上下文与逐资产评估。HTML 必须可离线打开且不含脚本。
- `quality-hardening.spec.ts`：1320×880 下资产表不横向溢出、全局项目选择跨页面生效、项目级扫描配置、项目增删、SQLite 备份下载、主题首帧、抽屉焦点陷阱/Escape/焦点恢复。
- `electron.spec.ts`：默认 `test.skip`；设置 `CRYPTALOOM_E2E_ELECTRON=1` 后启动真实 Electron 45.5.0 桌面端，断言 1320×880 窗口、页面标记、健康服务标识、preload 桥与退出 IPC。无头 CI 不启用。自包含安装包的内置后端冒烟在打包脚本中单独执行。

运行器只操作临时目录，结束后清理自己启动的进程；不读写用户默认数据库。夹具后端绑定到随机空闲端口并通过 `CRYPTALOOM_E2E_PORT` 传给 Vite，开发代理目标读取该变量（缺省 `8765`），因此 Web E2E 不会打到开发者本机正在运行的真实服务。

## 7. 平台与维护

- Windows 与 Linux 都应运行同一组测试；平台差异集中在路径、符号链接与大小写，不通过跳过掩盖。
- Windows 未开启开发者模式时，符号链接相关用例会跳过并给出修复命令；Linux 无此限制。
- 断言具体数字（如 `files_scanned == 3`）而不是“大于 0”，否则遍历回归时测试不会失败。
- 新增/调整测试层时，先更新本页的分层或夹具表，再同步 [开发指南](../docs/development/README.md) 的门禁说明；不要在多个文档复制同一组通过数。
