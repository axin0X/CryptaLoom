# Changelog

格式遵循 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)，版本号遵循[语义化版本](https://semver.org/lang/zh-CN/)。

## [1.3.2] - 2026-11-29

### 新增

- **可选 libclang 跨文件调用后端**：新增 `detection/clang_index.py`。当项目带 `compile_commands.json` 且安装可选依赖 `cryptaloom[clang]`（libclang）时，按每个翻译单元的真实编译参数（include 路径、宏）解析 AST，以 clang USR 证明跨文件调用目标，映射回唯一 tree-sitter 符号后连边，解析原因记 `clang_cross_translation_unit`。C 与 C++（namespace 限定）均覆盖。
- **保守边界不变**：无编译数据库、libclang 缺失或无法唯一证明时，跨文件调用仍记 `cross_translation_unit_not_supported`，绝不退回同名匹配。后端只解析、不编译/链接/运行被扫描项目，不执行构建工具生成数据库；剥离 `-o`/`-c` 等输出参数与编译器 argv[0]，设翻译单元与游标上限，按路径排序保证确定性。CMake 式「绝对 `file` + 独立 build `directory`」按真实源文件解析，不把构建目录与相对路径错误拼接；Windows `command` 串保留反斜杠路径，剥离与 AST 无关的 `-W*` 告警旗标，避免 GCC 专属告警被 `-Werror` 升级后终止 libclang 解析。
- **扫描统计**：summary 新增 `compile_commands_used` 与 `clang_cross_tu_resolved`（旧扫描缺字段按现有约定显示“—”）。数据库 schema 不变（仍 v9）。

### 变更

- **可选依赖**：`pyproject.toml` 新增 `clang` extra（`libclang>=18.1,<19`），核心安装不强依赖；`requirements-dev.txt` 钉住 `libclang==18.1.1` 供本地/CI 复现。冻结桌面后端默认不含 libclang，桌面端启用跨 TU 需另行打包该可选库。
- **检测边界与 ADR**：detection-boundaries 更新 C/C++ 跨 TU 的条件支持说明；decisions 新增 ADR-0026。
- **图存储上限与截断披露**：`max_edges` 由 8,000 提到 12,000（校验、仓库读取、报告分页同步）。真实语料验收发现 8,000 上限按追加顺序截断时会把 `calls_api`/`uses_asset` 等密码证据边全部挤出图，而报告 `graph.truncated` 只反映分页截断、显示为 `false`；现改为超限时按「密码证据 > 结构 > 批量 calls_function」优先级裁剪（同优先级保序、仅在超限时重排），报告合并存储构建的截断标记。新增两个单测固定该行为。
- **图节点上限与去重顺序**：`DEFAULT_MAX_NODES` 由 4,000 提到 8,000（校验、仓库读取、报告视图同步）；边去重移到 `max_edges` 裁剪之前，重复边不再占用额度或触发虚假截断。Crypto++ gate 的 4,201 节点/7,376 边因此完整落库。新增集成测试固定「重复边不触发上限」。
- **跨 TU libclang 多进程分片**：`build_clang_index` 支持按 TU 在独立进程中解析（自动最多 4 个进程、少于 32 个 TU 保持串行、`--workers 1` 强制串行），每个 worker 独立 `Index` 并只返回纯数据，父进程按源路径排序合并。Crypto++ 174 TU 的 gate 从 18 分 51 秒降到 478.4 秒（2.36×）；summary、findings、资产语义键、7,376 条图边全部一致，177 条新增边校验仍为 177/177。
- **前端跨 TU 标记**：图页边证据表与函数调用影响列表对 `resolution_reason=clang_cross_translation_unit` 的 `calls_function` 边显示“跨 TU”徽标，画布对应边用短虚线；非跨 TU 边不显示。新增 1 个前端回归用例。
- **报告限制文案**：不再笼统写“C/C++ 跨翻译单元调用不连边”，改为按扫描是否启用 `compile_commands.json` + libclang 说明条件支持。
- **版本号**：`1.3.2`（Python 包与 npm 工作区一致）。

### 修复

- **`--host` 契约收紧**：`serve --host` 现在只接受回环地址（`127.0.0.0/8`、`localhost`、`::1`），`0.0.0.0` 或其他网卡地址在启动前直接报错退出（退出码 `2`），不再“先警告再绑定、请求被 403”。CLI 与 `LocalRequestGuard` 共用同一判定，`127.0.0.2` 不再出现“CLI 不警告、请求被拒”的分歧；移除只打印警告的 `warn_if_public`。CLI、Web UI FAQ 与安全边界文档统一说明：远程只能走 SSH 隧道，或让反向代理连接回环地址并把 `Host` 改写成 `127.0.0.1`。
- **文档事实同步**：CLI 指南版本标注与 `doctor` 示例更新到 1.3.2；发布流程补 `v1.2.1`；GitHub Action 示例统一到当时最新 tag `v1.2.1`（本次发布时更新为 `v1.3.2`）；兼容性与安装页的 Windows/Linux 测试数、覆盖率与 Vitest/Playwright 用例数改为带日期和口径的当前值；本地桌面示例包名改为 1.3.2。
- **E2E 版本断言去硬编码**：`tests/e2e/electron.spec.ts` 的桌面壳与 UI 版本改为从 `apps/desktop/package.json`、`apps/web/package.json` 读取，替换写死的 `1.3.1`/`1.3.2`；版本升级后“Web UI 过期”和“服务版本不匹配”两条用例不再因断言过期而失败。

### 验证

- 新增单元/集成测试 17 个（编译数据库两种格式解析、Windows `command` 串分词、编译器/告警旗标清洗、绝对路径按扫描根相对化、CMake 式「绝对 file + 独立 build directory」解析真实文件、缺失/malformed 容错、C 跨 TU USR 解析、C++ namespace 跨 TU、确定性、未证明同名不连边、无后端保持 unresolved、引擎接线与无数据库回归、图上限证据边优先、重复边先去重再触发裁剪、报告披露存储截断、并行/串行索引一致性）；libclang 缺失时相关用例自动跳过，核心保守行为用例无条件运行。
- **全量门禁**：`pytest -q` 4,603 passed / 2 skipped（551.18 s；跳过 1 个 POSIX 路径语义、1 个未设置 `CRYPTALOOM_POCO_DIR` 的 Poco 回归；本机符号链接用例已可运行）；`pytest --cov=cryptaloom --cov-fail-under=85` 同结果，覆盖率 **85.70%**（723.59 s）；Linux（Ubuntu 22.04.5 / CPython 3.14.10，2 vCPU）同命令 **4,600 passed / 5 skipped**、覆盖率 **85.69%**（349.58 s；跳过 3 个 Windows 路径语义、1 个 Poco 回归、1 个 OpenSSL ML-DSA-65）。`ruff check`、`ruff format --check`、`mypy src`、前端 `lint`/`typecheck`/56 个单测均通过。本轮收集 4,605 个用例，比上一轮多 3 个：`--host` 用例由“只警告”改为“启动前拒绝”，并新增 `127.0.0.2`、`127.1.2.3` 与 `Host: 127.0.0.2` 的守卫用例；前端 9 个文件 56 个用例与 Playwright 37 例（Web 核心/质量 17 + UI 冒烟 12 + Electron 8）在 Node 26.13.1 下全部通过，ESLint、`tsc --noEmit`、Vite 构建同版本通过。
- **真实语料 gate（mbedtls 3.6.8，109 个 `.c`）**：用 mbedtls 自身 CMake 工程（cmake 4.4.5 + ninja 1.13 + 系统 gcc）在 `library/build` **configure** 生成真实 `compile_commands.json`（113 条，其中 108 条属于 library 目标），未执行 build/link/run。该库解析 108/108 个 TU，得到 2,168 个定义、9,021 个调用引用。resolved 2,947→5,623（+2,676 全为 `clang_cross_translation_unit`），unresolved 5,663→2,987；findings 52→52、资产源码覆盖 52→52、其余图关系计数逐项相等；`calls_function` 边 2,924→5,579（+2,655/−0）。2,655 条新边全部通过「调用行含目标名 + 目标定义跨文件且可定位」机械校验，7 条人工抽查正确。扫描耗时 35.8 s→59.7 s（workers=1，108 个 TU 的 libclang 解析开销）。另以按真实 include 布局合成的 109 条等价上下文交叉复核，两套输入的定义/调用数、resolved 与新增边完全一致。这是单项目真实语料验证，不是普遍 precision/recall 结论。
- **真实语料 gate（Crypto++ 8.9，174 个 C++ 库 TU）**：从 Crypto++ `CRYPTOPP_8_9_0` 的 GNUmakefile 干跑命令生成 `libcryptopp.a` 目标的 174 条编译命令（只 `make -n`，未编译/链接/运行），保留该库目标的 174 个 `.cpp` 与 192 个 `.h`（366 个文件、5,340,171 B）作为独立语料。启用 libclang 后 resolved 3,088→3,273（+185 全为 `clang_cross_translation_unit`），unresolved 5,487→5,302；findings 43→43、资产源码覆盖 42→42、非调用图关系 `contains 367`/`defines 3,833` 逐项相等；`calls_function` 边 2,999→3,176（+177/−0）。177 条新边覆盖 47 个调用方文件、70 个被调函数，全部通过「调用行含目标名 + 目标定义跨文件且可定位」机械校验，7 条人工抽查正确。before 59.3 s；串行 after 18 分 51 秒（workers=1，174 个 C++ TU 的 libclang 解析开销），默认自动多进程复跑 478.4 秒（workers=0，2.36×，语义结果逐项一致）；图 4,201 节点/7,376 边完整落库（`truncated=false`）。C++ 跨 TU 不再只有 fixture；此前 fmt 10.2.1 探测失败是合成 DB 未带 GCC 工具链系统 include、且其模板实现多为内联，不是本机缺 C++ 标准库头。
- **桌面安装包重建**：从 `18c8331` 干净工作树构建 NSIS `CryptaLoom-1.3.2-win-x64.exe` 144,109,677 字节（blockmap 151,676 字节），`resources/backend` 345 个文件 / 52,657,629 字节（`cryptaloom.exe` SHA-256 `ed8b3855…`）。构建脚本的冻结后端健康检查（`/api/health` 返回 1.3.2 且 Web UI 带版本标记）与 `app.asar` 布局校验通过；安装包仍未签名，本轮未重做安装/卸载回归。

1.3.2 发布产物：`cryptaloom-1.3.2-py3-none-any.whl` 688,205 字节（SHA-256 `1ac3e296…`）、`cryptaloom-1.3.2.tar.gz` 1,181,442 字节（`ddcc9e90…`）、`cryptaloom-1.3.2-install-scripts.zip` 3,386 字节（`41702502…`），`SHA256SUMS` 296 字节；wheel 内含 `cryptaloom/web/index.html` 与 1.3.2 版本元数据。tag `v1.3.2` 指向 `de91fe0`，桌面安装包不随 Release 发布。

## [1.3.1] - 2026-11-28

把 Java 的有界密码上下文传播从“一跳字面量”推进到可证明的多机制传播，补齐项目包装函数与 JCA 外部调用之间断掉的转发链。不改变数据库 schema（仍为 v9），不新增运行时依赖。C/C++ 跨翻译单元调用图顺延为 V1.3.2（见 `docs/development/v1.3-plan.md`）。

### 新增

- **Java 传播深度提升**：Java 白名单配置字段的跨函数传播上限由 1 层提升到 3 层，仍只在调用目标唯一时传播，多调用者冲突、重赋值与动态值降级为未知。
- **JCA transformation 解析**：`Cipher.getInstance("AES/GCM/NoPadding")` 等 transformation 字符串拆分为 `algorithm` / `mode` / `padding`，覆盖 BouncyCastle 命名别名；拆分结果按白名单字段传播。
- **类型感知重载收窄**：调用实参推断静态类型（字面量、`new X`、`this`、标识符查类型环境），重载候选在按参数个数无法唯一确定时再按类型兼容过滤，唯一兼容才解析（`type_narrowed`）；零兼容回退原个数匹配，绝不比改前更差。基本类型 widening/boxing 保守匹配，不引入 `Object` 超类型规则。
- **项目自有工厂接收者上下文**：项目类 `Helper.getInstance("AES")` 产出 JCA 类型（`Cipher`/`MessageDigest`/`Mac`/`Signature`/`KeyGenerator` 等）局部变量时，把工厂实参绑定为该变量的配置；单 `getInstance` + 单 `return` 的纯委托方法做摘要复用。仅对声明为 JCA 接收者类型且实参为字符串字面量/常量生效，是否识别仍由语义评估器决定。
- **构造器参数→final 字段桥接**：单构造器类中 `this.field = param` 的唯一赋值建立桥接；构造器参数 fact 唯一时，同类实例方法中以该字段名为实参的调用点继承其值，按位置匹配 finding，同行链式调用按 callee 表达式优先排序。
- **参数别名与常量上下文**：形参 camelCase↔snake_case 别名、`static final` 常量与有限字面量字段上下文纳入传播（第二轮机制）。

### 变更

- **检测边界文档**：如实更新 Java 传播能力（深度 3、transformation 拆分、类型收窄、接收者工厂、字段桥接），并保留冲突/动态值/反射/动态分派保持未知的边界。
- **版本号**：`1.3.1`（Python 包与 npm 工作区一致）。任务书原 V1.3.1 的 C/C++ 跨文件调用图顺延为 V1.3.2。

### 验证

2026-11-28，Windows 11 x64，CPython 3.14.10：

- `pytest -q`：4,583 passed / 2 skipped（603.14 秒）；新增 5 个 Java 传播测试（接收者工厂、纯委托、类型收窄、字段桥接、冲突负例），Java 传播相关测试共 8 个通过。
- `ruff check`、`ruff format --check`、`mypy src` 通过。
- 真实语料受控 spike（Nimbus jose-jwt 9.40 / Spring Security Crypto 6.3.3 / Shiro crypto-cipher 2.0.5 / Tink 1.15.0，CLI 独立数据目录扫描 + 稳定键 diff）：`algorithm=unknown` 合计 163→143（nimbus 33→20、spring 20→19、shiro 5→5、tink 105→99）；44 处 finding 原位更新，finding 位置集合与资产源码覆盖集合零增删；图边 +279 / -0（`calls_function` 来自重载解析、`implements_algorithm` 来自算法补齐、nimbus 3 条 `propagates_crypto_context`）。44 处算法迁移逐条核对源码全部正确，冲突项正确保持 unknown。这是受控语料上的可解子集下降与稳定性验证，不是全量 precision/recall，也不代表对所有 Java 项目的普遍收益。
- 桌面安装包未随本增量重建（仍为 1.3.0 安装包），未创建 tag/Release，托管 CI 暂停未触发。

## [1.3.0] - 2026-11-28

把源码扫描从“单文件调用点”推进到“项目级函数与调用图”，并把结果接入图查询、影响分析、报告和 Web 页面。不改变数据库 schema（仍为 v9）。

### 新增

- **项目符号索引**：Python / Java / C / C++ 在原有解析遍内提取函数与方法符号（位置、符号类型、所属类型、签名参数），按文件聚合后建立项目级索引，供跨文件解析使用。
- **直接调用解析**：新增保守的项目级调用解析器，只在候选唯一时连边；支持 Python 模块/导入别名/方法接收者、Java 类限定与静态导入、C/C++ 同文件声明与局部函数指针。C/C++ 跨翻译单元显式记为 `cross_translation_unit_not_supported`，禁止同名连边；动态分派、反射、无法证明的指针调用保持 unresolved，并统计 ambiguous。
- **有界密码上下文传播**：`algorithm` 等白名单配置字段沿唯一调用目标传播跨函数字面量，Python 上限 3 层、Java/C/C++ 默认 1 层；多调用者冲突、重赋值与动态值降级为未知，不跨模块追通用数据流。
- **函数级资产图**：新增 `function` 节点、`defines` / `calls_function` / `propagates_crypto_context` / `uses_asset` 四种关系，证据类型新增 `AST_DECLARATION`；调用与传播边允许自环/互调，结构关系仍做环检测。
- **调用影响查询**：API `GET /api/projects/{project_id}/graph/impact/{node_id}` 与 CLI `graph impact`，支持 callers / callees / both 与 1–8 层，只沿已解析 `calls_function` 有向边，返回实际深度、节点/边上限截断、所选子图内 unresolved/ambiguous 调用点与函数到资产的边；非函数节点 400，不存在 404。
- **扫描调用图统计**：扫描 summary 持久化 `symbols_total`、分语言符号数、`call_sites_total/resolved/ambiguous/unresolved/external`、分语言解析数、`call_graph_edges` 与传播事实计数；CLI 扫描输出、Web 扫描详情、API 和报告读取同一份记录，不在各端重算。
- **图页面函数视图**：关系过滤增加四种新关系，函数节点显示语言/类型、签名摘要、源码起止行、参数数量、返回类型、解析限制、本函数未决调用点数与未决原因摘要；边表显示起止名称、证据类型、位置、条数与限制原因；`calls_function` 用实线、`propagates_crypto_context` 用虚线区分，不只靠颜色。
- **报告调用图统计**：JSON/HTML 报告新增 `graph.call_graph`（函数、defines、调用、传播、资产边、`call_graph_edges`、resolved/unresolved/ambiguous/external 与页面截断），并声明“只包含静态解析到唯一目标的直接调用”。

### 变更

- **图截断语义**：节点达到上限被截掉后，指向这些节点的边不再逐条报 “endpoint node is missing” error，而是合并为一条 warning 并计入 `dropped_truncated_edges`；只有真正不存在的端点仍记 error。大型项目扫描不会再因上限截断被打成 `partial` 之外的错误状态。
- **检测边界文档**：把“跨文件数据流不追”改为有界跨函数传播，并新增直接调用图的动态分派/反射/函数指针/C++ 跨 TU 边界说明；架构总览补充函数节点、四种关系、证据类型与 impact API。
- **CLI / Web 文档**：补充 `graph impact` 用法和函数节点、影响面板说明。
- **版本号**：`1.3.0`（Python 包与 npm 工作区一致）。

### 验证

2026-11-28，Windows 11 x64，CPython 3.14.10：

- `pytest -q`：4,575 passed / 2 skipped（688.20 秒）；跳过项为 POSIX 路径语义和未设置 `CRYPTALOOM_POCO_DIR` 的 Poco 回归。
- `ruff check`、`ruff format --check`（236 个文件）、`mypy src`（100 个源文件）通过。
- 前端 `npm run lint`、`npm run typecheck`、`npm run build` 通过；Vitest 9 个文件 55 个用例通过。
- Web E2E：核心回归 10 个、UI 冒烟 12 个；Electron 8 个（含真实内嵌 Web UI 的函数影响面板与资产抽屉）。Electron 使用重建后的 `apps/web/dist`，不是开发态 Vite 页面。
- 真实项目抽查：Python `jwcrypto 1.5.6`（9 个源文件、420 个函数、578 条调用边、590 resolved / 1,604 unresolved / 0 ambiguous / 611 external）与 Java `nimbus-jose-jwt 9.40`（282 个源文件、1,839 个符号、1,374 条调用边、1,382 resolved / 3,846 unresolved / 551 ambiguous / 531 external）。两个项目分两轮各抽查 15 条调用边，端点与源码调用位置一致，未发现伪造或同名误连边；这是抽样精度，不是全量 precision/recall。
- Linux 一致性：Linux x64（内核 6.6，Debian），CPython 3.14.10，同一源码快照 `pytest -q` 4,572 passed / 5 skipped（355.90 秒）。跳过 3 个 Windows 路径语义、Poco 回归和本机 OpenSSL 未启用 ML-DSA-65；与 Windows 的 4,575 passed / 2 skipped 同为 4,577 个用例，差异仅为按平台跳过。首次运行 1 failed 是源码包漏带 `benchmarks/runs/v1.2-quality-after.json`，补归档后全绿，不是代码差异。
- 桌面安装包重建与回归：从 `c5bf19c` 干净工作树构建 NSIS `CryptaLoom-1.3.0-win-x64.exe` 144,003,423 字节（blockmap 151,547 字节），`app.asar` 109,451 字节，`resources/backend` 344 个文件 / 52,501,152 字节（`cryptaloom.exe` 11,992,009 字节）。未设 `CRYPTALOOM_BIN` 启动安装版时使用随包后端，`/api/health` 返回 1.3.0 / CPython 3.14.10 / schema 9，UI meta 为 1.3.0，打包的 JS 包含函数影响与未决原因文案。静默安装与卸载均返回 0，安装目录、开始菜单/桌面快捷方式和卸载注册项被移除。安装包仍未签名。

### 修复

- **图删除方法被覆盖**：`GraphRepository.delete_for_project()` 曾被同名 `impact()` 定义覆盖，导致项目删除逻辑不可达；恢复为独立方法。
- **传播事实字段遮蔽**：传播内部 `_Fact.field` 改名 `field_name`，避免遮蔽 dataclass `field`。
- **类型与静态检查**：清理 tree-sitter 节点、调用参数、符号文件 ID 等 99 个 mypy 错误；规则 schema 的 `evidence_type` 枚举补齐 `AST_DECLARATION`。

## [1.2.1] - 2026-11-28

把 1.2.0 之后合入的界面、数据维护与桌面壳改动收进一个版本。

### 新增

- **批量决策**：API `POST .../migration-plans/{version}/decisions/batch`、CLI `plan decide-batch` 与 Web“批量决策”面板支持对显式任务列表一次写入同一决定（单事务、逐条保留记录，可被后续单条覆盖）。Web 面板复用任务表上方的任务目标/资产筛选，显示筛选后数量并要求勾选确认覆盖。
- **自包含桌面安装包**：`npm run dist:win|dist:linux` 现在先构建 Web UI，再用 PyInstaller 冻结 CLI/API/Web/规则资源到 `build/desktop-backend`，由 electron-builder 复制到安装包的 `resources/backend`。桌面主进程优先启动随包后端，`CRYPTALOOM_BIN` 仅作外部覆盖；NSIS 增加许可页、双语安装界面、卸载显示名与产品元数据，并生成 `SHA256SUMS-desktop.txt` 与 `desktop-build.json`。安装后不再要求本机 Python 或 CLI。
- **国密标准与控制项证据面板**：Guomi 页自动读取 `GET /api/standards/guomi`，折叠展示 22 条标准的编号、名称、角色、状态、生效日期与官方来源；选择第三/第四级后调用 `POST .../assessments/guomi-evidence`，展示控制项总数、状态计数、证据引用、限制与人工复核，固定 `compliance_claimed=false`，切换项目隐藏旧报告。
- **证据阻塞可解除（schema v9）**：新增 `migration_blocker_closures`，按 `(project_id, plan_version, task_id, blocker_id)` 记录解除来源、运行 ID/digest、声明、负责人与时间，可撤销。`protocol_proof` 可引用同一项目/版本/任务下 `status=passed` 的 `protocol_handshake` 运行；`unknown_fact` / `conflict` 只接受人工声明（≥ 10 字 + 负责人）。入口包括 API `POST/DELETE .../blockers/{blocker_id}/close`、CLI `plan blockers` / `close-blocker` / `reopen-blocker`、Web“任务决策与证据”面板，报告 JSON/HTML 同步输出解除记录。
- **验证运行自动回写**：`protocol_handshake` 且 `status=passed` 的运行经 `ValidationService` 钩子自动解除对应 `protocol_proof` 阻塞（`resolved_by=validation_run`）；其他测试类型不自动解除，回写钩子异常不影响验证运行落库。
- **状态机修正**：任务 `done` 不再越过未解除证据或未满足依赖，任一存在即回落 `blocked`；`blocked_by_evidence` 只由未解除证据触发，清空后按决策进度推进。页面统计 `blockers_open` / `blockers_closed` 只计证据类阻塞，放在页面顶层，避免改变计划 `computed_input_digest`。

### 变更

- **迁移计划页**：直接展示计划快照自带的边界说明（含“执行与验证留待后续阶段”），并解释 `blocked_by_evidence` 的来源与解除入口——任务标记完成不会越过证据；任务表新增资产列与资产筛选，决策状态选项改为中文并注明“已完成”只是人工标记。
- **迁移任务分页与范围统一**：计划页改为加载完整 `task_states`（500/页循环），任务表与批量决策共用全量筛选和每页 50 条分页，显示筛选后/总任务数；翻页或筛选清空当前选择，避免“表格前 50 条、批量 481 条”的范围错位。提交决策、解除/撤销证据后重新加载时保留当前任务与页位置。
- **口径修正**：README 与架构总览把“验证闭环”改为“验证证据”——验证任务由迁移计划派生，协议握手通过只解除对应的 `protocol_proof` 阻塞，不推进任务执行状态；侧边栏分组与验证页文案同步改为“迁移与验证”“迁移验证证据”。
- **扫描记录可达性**：新增 `GET /api/scans/page`（`total`/`matched`、每行 `deletable`/`delete_block_reason`）与 `DELETE /api/scans/{scan_id}`；Web 列表每页 50 条、带项目列，详情 entries/findings 各自 50 条分页并新增 SARIF 下载。删除只允许终态旧记录，项目最新 `completed`/`partial` 资产基线保留。
- **项目生命周期**：新增 `PATCH /api/projects/{id}` 与编辑弹窗，支持改名和未扫描前改根目录；已有扫描时拒绝改根目录，避免把旧目录观测重标到新目录，根路径重复返回 409。
- **验证比较与规则页**：验证页新增任务搜索、测试状态/证据状态筛选、50 条分页与“跨扫描比较”面板；新增规则页与 `POST /api/rules/validate`，展示规则包/规则清单、运行时未解析引用和启用统计。
- **备份恢复**：新增 `POST /api/admin/restore?confirm=true` 与设置页上传入口；只接受原始 SQLite 字节（512 MB 上限），活动扫描返回 409，恢复前自动写 `pre-restore-*.db`，失败返回快照路径。读取上传改为流式累计，超过上限立即 413。
- **桌面壳诊断**：动态读取 `app.getVersion()`；复用已运行服务与自启动服务都要求 health 版本严格一致，不一致显示双方版本；始终捕获 stderr 并在失败页显示最后 12 行；新增“重新尝试”“打开帮助”；运行中后端退出加载独立错误页，不再只写 DEBUG。
- **桌面体验**：记住窗口尺寸/位置并限制在当前显示器工作区；关闭窗口隐藏到托盘，托盘菜单支持显示/检查更新/退出；新增帮助菜单、关于对话框、离线帮助页、手动与启动 3 秒后静默检查更新（只提示并打开 Release，不自动下载）；preload 暴露 `runtimeInfo/showAbout/openHelp/checkUpdates`，设置页显示桌面版本、Electron/Chromium/Node、平台和服务来源，并按 `backendOwned` 解释退出行为；帮助文件与图标随包分发。

### 修复

- **数据维护的活动扫描守卫**：`POST /api/admin/clear-data` 此前不检查活动扫描，会在后台扫描写入时删空数据库、级联抽走其扫描行；现在与 `restore` 一致，存在 `queued`/`running` 扫描时返回 409。CLI `data clear` / `data restore` 补齐同一守卫：先回收崩溃遗留的僵尸 `running` 记录（按 worker PID 判活），再拒绝仍有活动扫描的请求（退出码 `1`），避免维护命令与运行中的 `serve`/桌面壳互相破坏。CLI `pre-restore` 快照文件名加入微秒，避免同一秒内两次恢复因重名失败。
- **Web E2E 端口隔离**：`run_playwright.mjs` 把隔离夹具绑定到随机空闲端口（`CRYPTALOOM_E2E_PORT`），但 Vite 开发代理仍硬编码 `8765`，导致整套 Web E2E 打到开发者的真实服务或空端口。Vite 代理目标改为读取 `CRYPTALOOM_E2E_PORT`（缺省仍 `8765`），E2E 不再依赖或污染本机真实数据库。同时修正迁移决策回归用例的过期定位器：任务行按钮在 UI 重构后为「决策 / 证据」（打开决策抽屉），用例仍找旧的「记录决策」内联按钮而必然超时。
- **评估翻页的快照一致性**：PQC/Guomi 项目评估每页请求都会对实时资产清单重跑评估，翻页间隙若有新扫描完成，前后页可能来自不同快照且此前毫无提示。评估响应新增资产快照指纹 `snapshot_digest`（资产 ID + 最近扫描 + 证据数，不含复核决定），前端钉住首页指纹，后续页指纹变化时显式警告并提供「重新加载第一页」。
- **项目上下文统一**：带 `?project=` 的资产深链接（评估页「查看资产」）此前在全局选择器存在时被忽略，列表与抽屉落在不同项目；现在进入资产页时把深链项目写入全局选择。PQC/Guomi 在全局为空时静默回退第一个项目，现显式提示；总览页汇总全部项目、不受全局选择影响，选择器在该页禁用并说明原因。
- **资产批量复核防误覆盖**：批量驳回与标记待复核会覆盖已有的人工复核结论，现先弹确认；表头全选框补齐半选态。另清理 PQC/Guomi/迁移/验证页项目回退表达式中冗余的 `|| ''`。

### Verification

2026-11-28，Windows 11 x64，CPython 3.14.10：`pytest -q` **4,547 passed / 2 skipped**（8 分 29 秒；跳过 POSIX 路径语义与需本机 Poco 源码的回归），含 3 个数据维护守卫用例与 1 个评估快照指纹用例；`mypy src` 95 个源文件通过，Ruff check 与本次修改文件的 `ruff format --check` 通过。Web `vitest` 9 个文件 / 54 passed（新增批量复核确认、深链项目采纳与快照变化守卫 3 例），`tsc --noEmit`、ESLint、Prettier（本次修改文件）与 Vite production build 通过；Web Playwright 15 passed（代理端口隔离后整套约 31 秒，含修正后的迁移决策用例）；Electron Playwright 7 passed（桌面桥/设置页、无效端口、渲染进程恢复、报告下载、活动扫描退出确认、旧 Web 构建拒绝、版本不一致拒绝）。本地 8765 实机：扫描记录 2 条（最新 completed 删除被拒、旧记录可删），条目 19 条与命中 101 条均返回 `total`/`matched`；验证计划 v1 为 481 任务 / 10 页；规则校验 30 包 / 443 条通过；跨扫描比较返回覆盖完整与 101 条仍存在。国密筛选仍为 297/481，第三级证据 12 个控制项（已观察 0 / 需人工复核 9 / 无证据 1 / 不可评估 2）。桌面 NSIS 安装包重新构建为 143,905,731 字节（blockmap 151,366 字节），`app.asar` 109,451 字节，仍只含 `main.js`、`preload.js`、`help.html`、图标与 `package.json`；`resources\backend` 为 PyInstaller 6.22.3 / CPython 3.14.10 冻结后端，340 个文件、52,289,636 字节，`cryptaloom.exe` 11,919,229 字节。冻结后端通过 `/api/health` 与 Web UI 冒烟、`rules validate`（30 包）、Demo 扫描（27 个资产）和 CBOM 1.7 离线 Schema 校验；`win-unpacked` 与静默安装后的应用均在未设置 `CRYPTALOOM_BIN` 时启动 `resources\backend\cryptaloom.exe`，应用/UI 版本一致。静默安装 `/S /D=<临时目录>` 与卸载均返回 0，安装目录、开始菜单/桌面快捷方式和卸载注册项被移除。安装包仍未签名（`NotSigned`）；`SHA256SUMS-desktop.txt` 记录安装包与 blockmap 校验和。

1.2.1 发布产物由 `scripts/package.py` 重新生成：wheel 642,109 字节、sdist 1,082,887 字节，wheel 内含 `cryptaloom/web/index.html`；安装脚本与 `SHA256SUMS` 同步更新。新增 `examples/ui-smoke-project` 与 12 条 Web UI 冒烟用例（`tests/e2e/ui-smoke.spec.ts`），同一套用例覆盖通过路径与阻断路径（最新扫描禁删、批量接受 unknown 语义资产被拒、非法备份 400、clear-data 无 confirm 400、同扫描比较被拒等），本机 12 passed。桌面安装包未随本版重新构建，仍按需本地生成。

## [1.2.0] - 2026-11-27

运行时基线升级、Java 支持、CBOM 标准输出与国密证据映射。

### 不兼容变更

- **运行时**：Python 最低版本提升到 3.14、Node.js 到 26 LTS、Electron 到受支持的 45.x；Windows 7/8/8.1 与老 glibc 发行版不再支持。仍在使用 Python 3.11–3.13 或 Node 22 的环境应继续固定 `v1.1.0`。

### 变更

- **CBOM**：新增 CycloneDX 1.7 只读导出（CLI `report --format cbom`、API、Web 面板），随包官方 Schema 可离线校验。原生字段只填有证据支撑的值，标准没有的语义走 `cryptaloom:` properties，映射不出时省略并给 warning。
- **质量加固**：新增 87 条 Python 规则，补绑定、宏与指针语义；真实项目复扫 jwcrypto 45 → 101 条全 confirmed。
- **规则规模**：30 包 / 443 条，相对 1.1.0 补齐常见库覆盖。
- **桌面**：安装包继续暂停发布，原因是未签名。

### 国密标准目录与证据映射（2026-11-27）

- 新增 `cryptaloom.guomi_evidence`：`packs/standards.yaml` 收录 22 条可追溯的国密国家标准，记录编号、标题、类型、状态、替代关系与官方来源；`cryptaloom standards guomi` 与 `GET /api/standards/guomi` 可读取。目录只有元数据，不含标准全文。
- `packs/mapping.yaml` 定义 GB/T 39786-2021 第三、四级技术子集的 12 个控制项。`cryptaloom assess guomi-evidence` 与对应 API 输出只读证据报告，状态为 `evidence_observed` / `no_evidence_in_scope` / `manual_review` / `not_assessable` 四种，固定 `compliance_claimed=false`，没有评分或通过/失败字段。
- 每条证据标注角色（`direct` / `supporting` / `ambiguous` / `traditional`），`evidence_observed` 至少需要一条直接证据。证据只取项目资产、SM2 证书结构与 TLCP 静态配置，HTTP 入口不接收文件路径。

### Java 支持（2026-11-25）

- `detection/java_detector.py`：基于 `tree-sitter-java` 的 AST 解析，覆盖 import、类型与成员声明、对象创建、方法调用、字符串常量；支持 `var`、cast、工厂返回与常量传播（字符串拼接、整数算术、条件表达式）。
- 新增两个规则包：`crypto.api.java.jca`（47 条）与 `crypto.api.java.provider_bc`（21 条）。`getInstance` 只记配置，`sign` / `verify` / `doFinal` 才记执行；`Cipher` 方向需要同一变量的 `init` 证明。
- `inventory/manifests.py` 静态解析 `pom.xml`、`build.gradle(.kts)` 与 lockfile，区分直接/传递依赖，不执行构建、不下载依赖。`cryptaloom jar inspect` 只读 JAR 的 Manifest、`pom.properties` 与 class 字节码，不加载、不解压落盘；字节码命中使用独立证据类型，固定为候选。

### 检测与规则（2026-11-24）

- 新增 C++ 类型引用检测：从声明、参数、字段与别名提取具名类型，支持模板实参内层类型、`auto` 推断与 `using` 导入；类型命中固定 C1/candidate，不升级为 confirmed 调用。
- Python 接收者链解析补上工厂与 fluent 方法、多行链式调用和参数注解绑定。
- 扩充规则包：Botan、Crypto++、Nettle、libgcrypt、BearSSL、NSS，以及 pyOpenSSL、PyJWT、passlib、argon2-cffi、bcrypt、python-jose、M2Crypto、ecdsa、rsa、PyNaCl。内置规则现为 **30 包 / 443 条 / 590 个检测符号**。
- C/C++ 增加 `include_hints` 作用域围栏：没有对应密码头文件的裸名命中被丢弃，Crypto++ 语料的错误归属从 172 条降到 35 条。
- 真实语料复核：9 个项目 1,183 → 1,207 findings（+24），0 删除。机制可移植不等于覆盖通用。

### 开发者体验（2026-11-26）

- `cryptaloom rules validate [paths...]`：复用运行时模型、质量门与全局 ID 冲突校验，`--fixtures-root` 检查夹具是否存在，`--json` 输出机读结果。
- 官方 Demo [`examples/demo-project`](examples/README.md#example-demo)，Windows `scan.ps1` 与 Linux `scan.sh` 一条命令运行，基线 5 文件 / 27 findings。

### 文档

- 合并重复文档，移出内部过程记录：项目文档从 89 份压到 22 篇，路线图、报告归档、试用说明与治理模板不再单独维护，结论保留在 README、本文件与各功能文档。
- README 按 1.2.0 现状重写版本与安装路径，补术语说明（国密 / finding / asset）与 Web UI 截图（[`docs/assets/dashboard.png`](docs/assets/dashboard.png)）；新增 [`SECURITY.md`](SECURITY.md)，说明漏洞上报渠道、支持版本与范围。检测基准归档迁到 `benchmarks/runs/`，报告内嵌快照与脚本默认输出路径同步。

### Verification

2026-11-27，Windows 11 x64，CPython 3.14.10：`pytest --cov=cryptaloom --cov-fail-under=85` 4,521 passed / 2 skipped，覆盖率 85.71%；`ruff check`、`ruff format --check`、`mypy src`（95 个源文件）通过；Vitest 38、`tsc --noEmit` 通过。同日 Ubuntu 22.04.5 LTS x86_64，CPython 3.14.10：全量 `pytest --cov=cryptaloom` 4,518 passed / 5 skipped（4 分 08 秒），覆盖率 86%；跳过的 3 项为 Windows 路径语义用例，另 2 项需本机 Poco 源码与 OpenSSL ML-DSA-65 构建。检测基准（合成语料，单人标注）：development confirmed 110/118、candidate-inclusive 117/118；heldout 55/60、60/60；precision 1.0。Java development 22/22，heldout 14/14。

本次发布由本地构建与校验，未由托管 CI 验证（GitHub Actions 未启用，Release 工作流保持暂停）：wheel、sdist、安装脚本与 `SHA256SUMS` 由 `scripts/package.py` 在本机产出；wheel 在 Windows 干净 venv 中安装并跑过 `cryptaloom doctor` 与官方 Demo 扫描（5 文件 / 27 findings），Linux 侧完成源码 editable 安装与全量测试。

## [1.1.0] - 2026-11-22

首个正式 GitHub Release：wheel、sdist、安装脚本与 `SHA256SUMS`。

- **品牌与包结构**：项目更名 CryptaLoom，包名、CLI、数据目录与 `CRYPTALOOM_*` 环境变量统一。
- **检测基准**：新增人工标注的 `benchmarks/`（Python / C / C++），标注记为 `single_review`、`synthetic`，candidate 不计为误报。
- **C/C++ 解析与库归属**：补齐 C 规则缺口，按头文件与符号区分库归属。
- **语义质量**：keyed BLAKE2 判为 MAC、`secrets` 归独立库、EC 私钥生成识别。
- **扫描性能**：600 文件数据集 auto 7.54 s / 373.3 MB → 4.63 s / 91.8 MB，findings 与图完全一致。
- **覆盖统计**：扫描摘要新增不支持语言与 unknown 计数，JSON/HTML/SARIF/Web UI 从同一 summary 派生。

## [1.0.0] - 2026-11-22

稳定版与可分发形态。

- 打包、per-user 安装/卸载脚本、Electron 薄壳、GitHub composite Action 与 SARIF、外部规则包加载、数据库备份与恢复。
- 跨版本兼容与性能基线；真实开源项目试点。
- 桌面安装包从本版起不随 Release 发布。
