# 技术决策记录

只记录会影响后续改动的选择：每条一句话说明决定了什么、为什么，实现细节看代码和对应文档。

| 编号 | 决策 | 时间 | 状态 |
|---|---|---|---|
| <a id="adr-0001"></a>0001 | 语言与工具链基线：Python 3.14、Node 26 LTS、TypeScript；Python 侧 ruff / mypy strict / pytest 三重门禁 | 2026-11-20 | 部分由 0017 更新 |
| <a id="adr-0002"></a>0002 | 单一发行包 + `src/` 布局：一个 wheel 装齐 CLI、API 与 Web 资源，导入路径固定为 `cryptaloom` | 2026-11-20 | 有效 |
| <a id="adr-0003"></a>0003 | 依赖锁定与跨平台矩阵：`requirements*.txt` 固定精确版本，Windows 与 Linux 各跑一遍全量测试 | 2026-11-20 | 部分由 0017 更新 |
| <a id="adr-0004"></a>0004 | 用标准库 `sqlite3` 做本地持久化，不引入 SQLAlchemy / Alembic；schema 版本随迁移递增 | 2026-11-20 | 有效 |
| <a id="adr-0005"></a>0005 | 本地回环 API + 同构 CLI：FastAPI 只绑定 `127.0.0.1`，CLI 与 Web 共用同一套 service 层 | 2026-11-20 | 有效 |
| <a id="adr-0006"></a>0006 | 规则匹配契约：符号精确匹配，证据强度决定 `finding_status`，`api_detection` 规则缺夹具即加载失败 | 2026-11-20 | 有效 |
| <a id="adr-0007"></a>0007 | 语义按 `rule_id` 精确求值，参数保留来源；C3 只在同作用域私钥绑定可证时成立，否则降 C2 | 2026-11-21 | 有效 |
| <a id="adr-0008"></a>0008 | 资产图七类节点、七种关系边；只有 confirmed finding 才能产生算法节点与 `calls_api` 边 | 2026-11-21 | 有效 |
| <a id="adr-0009"></a>0009 | PQC 策略独立成层，按 `algorithm_id + UsageType` 匹配；候选不宣称传统算法已被攻破 | 2026-11-21 | 有效 |
| <a id="adr-0010"></a>0010 | Guomi 评估独立于 PQC：SM2 按用途拆角色，证书只做结构与名称链，TLCP 只做静态配置 | 2026-11-22 | 有效 |
| <a id="adr-0011"></a>0011 | 双目标比较是只读编排层：嵌入两套原评估，固定 7 维差异，计划快照不可变 | 2026-11-22 | 有效 |
| <a id="adr-0012"></a>0012 | 验证状态与证据状态分离：六态描述本次运行，证据由「测试通过 + 完整 after scan + 资产已迁移」共同决定 | 2026-11-22 | 有效 |
| <a id="adr-0013"></a>0013 | 桌面端用 Electron 薄壳替代 Tauri；Win7 只承诺外壳兼容，完整功能不在支持范围 | 2026-11-22 | 部分由 0015/0017/0022 更新 |
| <a id="adr-0014"></a>0014 | wheel 内嵌 Web 资源，另出 per-user 安装脚本与独立桌面安装包 | 2026-11-22 | 有效 |
| <a id="adr-0015"></a>0015 | Electron 运行时 EOL 的处置：暂停新桌面包发布，取消 CI 对 Electron 版本的硬断言 | 2026-11-22 | 部分有效 |
| <a id="adr-0016"></a>0016 | v1.0 发布溯源：补建发布点并标注「重建」，或声明为内部基线；尚未决定，未实施 | 2026-11-22 | Proposed |
| <a id="adr-0017"></a>0017 | 2026-11 运行时基线：Python 3.14、Node 26、Electron 45；3.15 因 tree-sitter 无 wheel 暂不纳入 | 2026-11-23 | 有效 |
| <a id="adr-0018"></a>0018 | CBOM 目标 CycloneDX 1.7：只用有证据的字段，标准没有的语义走 `cryptaloom:` properties，映射不出就省略并给 warning | 2026-11-23 | 有效 |
| <a id="adr-0019"></a>0019 | 桌面壳恢复本地运行与本地打包，安装包不随 Release 发布，托管构建保持关闭 | 2026-11-24 | 有效 |
| <a id="adr-0020"></a>0020 | 本地 API 加 Host/Origin 守卫、SQLite 备份与恢复端点；桌面壳退出只结束自己启动的进程 | 2026-11-25 | 有效 |
| <a id="adr-0021"></a>0021 | JAR 读取不依赖 JVM：纯 Python 解析 class 字节码，证据固定 C1/candidate，不进入图边 | 2026-11-25 | 有效 |
| <a id="adr-0022"></a>0022 | Electron 复核后升到 45.5.0，`sandbox` / `contextIsolation` / CSP 维持原约束 | 2026-11-26 | 有效 |
| <a id="adr-0023"></a>0023 | 桌面安装包自包含：PyInstaller 冻结 CLI/API/Web/规则到 `resources/backend`，主进程优先使用随包后端，外部 CLI 仅作显式覆盖 | 2026-11-28 | 有效 |
| <a id="adr-0024"></a>0024 | v1.3 调用图只做静态、保守、项目内直接调用，未唯一证明的目标保持 unresolved/ambiguous/external；调用与传播关系允许环，结构关系继续严格校验；C/C++ 跨翻译单元留到 v1.3.2；不做全程序、动态或运行时调用分析 | 2026-11-28 | 有效 |
| <a id="adr-0025"></a>0025 | Java 有界传播增强收口为 v1.3.1：深度提到 3，加入 JCA transformation 拆分、类型感知重载收窄、项目工厂接收者上下文与单构造器 final 字段桥接，均只在可证明唯一时生效、冲突/动态值保持 unknown；spike gate 改用「可解子集下降 + finding 位置稳定 + 资产覆盖稳定 + 零删边 + 零错误值」口径；C/C++ 跨 TU 顺延 v1.3.2 | 2026-11-28 | 有效 |
| <a id="adr-0026"></a>0026 | C/C++ 跨翻译单元调用图（v1.3.2）用可选 libclang 后端：仅当项目带 `compile_commands.json` 且 libclang 可导入时，按真实编译上下文解析 TU、以 clang USR 证明跨文件调用并映射回唯一 tree-sitter 符号；无编译上下文或无 libclang 时保持 `cross_translation_unit_not_supported`，绝不退回同名匹配；只解析不构建、不运行被扫描项目，解析有 TU/游标上限，跨 TU 索引按源路径排序合并保证确定性（默认最多 4 个进程，`--workers 1` 串行） | 2026-11-28 | 有效 |

## 新增条目

编号递增、不复用。在表格末尾追加一行，写清决定了什么、理由和日期；只有当取舍需要展开时才在表格下方补一小节。

### ADR-0025 补充：spike gate 口径与版本顺延

第二轮 gate 用「资产条目 key 稳定 / 零增边」判定，会把**按算法合法重新聚合**（同一源码位置因算法补齐而归入不同资产条目）误判为不稳定，也会把重载解析、算法补齐带来的合法新增边判为失败。第三轮改为五条口径：可解子集 `algorithm=unknown` 下降、finding 位置集合 `(rule_id,path,line_start)` 零增删、资产源码覆盖集合（所有 `source_locations` 的 `(path,line_start)` 并集）零增删、图边零删除、迁移算法逐条核对源码零错误值。资产条目数 ±20 是按算法重新聚合的结果，不是代码位置变化，故不计入不稳定。四真实语料结果：unknown 163→143、44 处原位更新、边 +279/-0、迁移全部正确、冲突项保持 unknown。

版本顺延：任务书原把 V1.3.1 留给 C/C++ 跨翻译单元调用图。Java 传播增强先收口，占用 V1.3.1；C/C++ 跨 TU 内容不变，顺延为 V1.3.2。两者是不同能力线，不合并发布。

### ADR-0026 补充：为什么用可选 libclang 而非同名匹配

C/C++ 没有编译上下文时，跨文件「同名 + 归一化签名」连边只是猜测：同名函数可能分属不同翻译单元、不同链接语义（`static`/`inline`），宏与 include 路径会改变实际目标。这与本项目「证据不足宁可少连边」的原则冲突，因此 v1.3.0 一律记 `cross_translation_unit_not_supported`。

v1.3.2 引入 libclang 作为**可选**后端（`pip install cryptaloom[clang]`，核心安装不强依赖）：拿到 `compile_commands.json` 后，用每个 TU 的真实编译参数（include 路径、宏定义）解析 AST，函数定义与调用引用都以 clang USR 标识；跨文件调用只有在 USR 唯一证明、且能映射回唯一 tree-sitter 符号时才连边（`clang_cross_translation_unit`）。拿不到编译数据库、libclang 缺失、或解析无法证明时，行为与 v1.3.0 完全一致。后端只调用 libclang 解析（不编译、不链接、不执行构建工具生成数据库），剥离 `-o`/`-c` 等输出参数，设 TU 与游标上限，按路径排序保证确定性。冻结桌面后端默认不含 libclang，故桌面端跨 TU 能力需另行打包该可选库；源码运行安装可选 extra 即可启用。

### ADR-0026 补充：mbedtls 真实语料 gate 与图存储上限（2026-11-29）

真实语料验收用 Mbed-TLS/mbedtls `v3.6.8` 的 `library` 树（109 个 `.c`、65 个 `.h`）。项目仓库不预置 `compile_commands.json`，本轮在本机安装 cmake 4.4.5/ninja 1.13，用 mbedtls 自身 CMake 工程在 `library/build` **configure**（不 build、不链接、不运行）生成真实数据库：113 条，其中 108 条属于 library 目标（上游目标未含 `ecp_curves_new.c`），绝对 `file` + 独立 build `directory` + Windows `command` 串。该数据库下 libclang 18.1.1 解析 108/108 个 TU（每个带 1 个缺 `limits.h` 的 error 诊断，不阻断定义与调用引用收集），得到 2,168 个定义、9,021 个调用引用。另用按真实 include 布局合成的 109 条等价上下文做交叉复核，两套输入的定义/调用数、resolved、`clang_cross_tu_resolved` 与新增边完全一致；合成文件不随项目发布，只作对照。

前后对照（独立数据目录）：resolved 2,947→5,623（+2,676，恰为 `clang_cross_tu_resolved`），unresolved 5,663→2,987（−2,676），findings 52→52、资产源码覆盖 52→52、其余图关系计数逐项相等，`calls_function` 边 2,924→5,579（+2,655/−0）。2,655 条新边全部通过「调用行含目标名 + 目标定义在另一文件且可定位」的机械校验，7 条人工抽查逐条正确。

该语料暴露了一个与跨 TU 无关但会被它放大的缺陷：图存储上限 `max_edges=8000` 按追加顺序截断时，`calls_api`/`uses_asset` 等密码证据边先于批量 `calls_function` 边被丢弃，且报告 `graph.truncated` 只反映分页截断、显示为 false。修复为：上限提到 12,000；超限时按「密码证据 > 结构 > 批量调用」优先级裁剪，同优先级保序；报告与图 API 合并存储构建的截断标记。理由是丢弃一条调用边只损失一个调用者视角，丢弃一条证据边会让 finding/资产在图中失去锚点。修复后 mbedtls 8,568 条边完整落库。

真实 CMake 数据库还暴露了三处路径/命令行问题，均已在收口前修复并补单测：绝对 `file` 必须优先相对扫描根映射；解析时必须使用加载时保存的绝对源路径，不能用「build directory + 已归一化 file」重拼；Windows `command` 串的反斜杠不能被 POSIX `shlex` 当转义符吃掉，GCC 专属 `-W*` 旗标（含 `-Werror`）必须剥离，否则 libclang 会把未知告警升级为错误并终止 TU 解析。修复后 108/108 TU 解析成功。

### ADR-0026 补充：Crypto++ 真实 C++ 语料 gate（2026-11-29）

为验证 C++ 而非仅 fixture，另用 Crypto++ `CRYPTOPP_8_9_0` 的 `libcryptopp.a` 目标做 gate。数据库由项目自身 GNUmakefile 的 `make -n -j1 libcryptopp.a` 干跑得到 174 条真实编译命令，再附加 `--gcc-toolchain` 与 GCC include 搜索参数供 libclang 发现 C++ 标准库头；未执行编译、链接或运行。为避免测试 TU 影响图规模，只保留该库目标的 174 个 `.cpp` 与 192 个 `.h`（366 个文件、5,340,171 B）。

before/after：resolved 3,088→3,273（+185，全部 `clang_cross_translation_unit`），unresolved 5,487→5,302，findings 43→43、资产源码覆盖 42→42、`contains 367`/`defines 3,833` 不变；`calls_function` 2,999→3,176（+177/−0）。177 条新边覆盖 47 个调用方文件和 70 个被调函数，全部通过「调用行含目标名 + 目标定义在另一文件且可定位」机械校验，7 条人工抽查正确；图 4,201 节点/7,376 边完整落库（`truncated=false`）。before 59.3 s；串行 after 18 分 51 秒（workers=1，174 个 C++ TU 的 libclang 开销），默认自动多进程复跑 478.4 秒（workers=0，2.36×，语义结果逐项一致）。C++ 跨 TU 由 fixture + 真实语料双覆盖；扫描仍只连调用边，不做跨翻译单元的数据流传播。

该 gate 同时暴露了旧图节点上限：4,201 个节点超过 4,000，若不调整会在保存前截断。修复为 `DEFAULT_MAX_NODES` 4,000→8,000（校验、仓库读取、报告视图同步），并把边去重移到 `max_edges` 裁剪之前，重复边不再占用额度或制造虚假截断；新增集成测试固定该行为。

### ADR-0026 补充：libclang 跨 TU 索引的多进程分片（2026-11-29）

串行 libclang 是 Crypto++ gate 的主要耗时：174 个 TU、约 18 分 51 秒，其中文件分析前的 tree-sitter 阶段只有约 59 秒。把 `build_clang_index` 改为按 TU 的多进程分片：每个 worker 独立创建 `Index`，只返回 `definitions`、`calls` 和计数等纯数据；父进程按 `command.file` 排序合并，保持与串行相同的 first-wins 语义。自动模式最多 4 个进程（AST 内存较重，低于文件阶段的 8 进程上限），少于 32 个 TU 保持串行；`--workers 1` 继续强制串行，作为确定性基线。

同一 Crypto++ 语料用 `--workers 0` 复跑：478.4 秒，相对 1,131 秒为 2.36×；summary 逐项相同（call_sites_total 33,550、resolved 3,273、`clang_cross_tu_resolved` 185、findings 43、资产 43、图 4,201 节点/7,376 边），findings 与资产按语义键比较相同，7,376 条图边按端点语义键比较相同，177 条新增跨 TU 边校验仍为 `checked=177 expected=177 failures=0 unmatched=0`。线程池没有作为默认方案：同一 `CXIndex` 不应跨线程共享，且 `_walk_tu` 的 Python 遍历受 GIL 限制；进程池同时隔离 native crash。

此前 fmt 10.2.1 探测失败的原因是合成数据库未带 GCC 工具链系统 include，且 fmt 的模板实现多为头文件内联、跨 TU 定义少；不是本机缺 C++ 标准库头或编译器。该失败只作为工具输入问题的排查记录，不作为 C++ 能力结论。
