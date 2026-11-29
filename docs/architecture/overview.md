# 架构总览

| 项目 | 内容 |
|---|---|
| 版本 | 1.2.0 |
| 实现映射 | `src/cryptaloom/*`、`apps/web/*`、`apps/desktop/main.js`、`packaging/*`、`action.yml` |
| 相关文档 | [数据模型](#data-model)、[检测边界](../detection-boundaries.md)、[评估与迁移](../assessments.md)、[技术决策](../decisions.md)、[开发](../development/README.md) |

---

## 1. 架构目标

1. **一个发现引擎，多条迁移路径**：发现、语义、资产、策略、迁移、验证分层，PQC 与 Guomi 只共享资产模型，不共享结论。
2. **证据优先**：任何结论都能回溯到证据类型、位置、范围与规则版本。
3. **可替换边界**：语言解析、外部工具、策略包都以接口/规则包形式接入，不写死在编排逻辑里。
4. **跨平台一致**：路径、编码、换行、进程调用在 Windows 与 Linux 上语义一致。
5. **本地优先**：默认回环、本地存储、无遥测。
6. **可增量交付**：每个版本可独立运行，不靠半成品占位功能撑场面。

## 2. 分层与依赖方向

依赖只能自上而下，禁止反向依赖与跨层直连。

```mermaid
flowchart TD
    subgraph Interface["Interface Layer"]
        CLI["cli"]
        API["api — FastAPI"]
        WEB["apps/web (React + TS)"]
        DESK["apps/desktop — Electron 45.5.0 thin shell"]
    end
    subgraph Orchestration["Orchestration Layer"]
        SVC["services: 项目/扫描编排、汇总"]
        CORE["core: 领域模型 / 契约 / 路径安全"]
    end
    subgraph Storage["Persistence Layer"]
        STORE["storage: SQLite 迁移与仓储"]
    end
    subgraph Discovery["Discovery Layer"]
        DISC["discovery: 文件遍历 / 解析"]
        ADAPT["adapters (可选外部工具)"]
    end
    subgraph Semantic["Semantic Layer"]
        SEM["semantic — 用途/参数/证据"]
    end
    subgraph Inventory["Inventory & Graph Layer"]
        INV["inventory + graph — 清单/边/查询"]
    end
    subgraph Policy["Policy Layer"]
        POL["policies/pqc + policies/guomi — 规则包 + 纯函数评估"]
    end
    subgraph Migration["Migration & Validation Layer"]
        MIG["migration — 双目标比较 / 任务 DAG / 混合方案规则 / 路线报告"]
        VAL["validation — 任务派生 / 工具适配 / 扫描差异 / 证据"]
    end
    subgraph Reporting["Storage & Reporting"]
        REP["JSON / HTML / SARIF"]
    end

    WEB --> API
    DESK --> WEB
    CLI --> SVC
    API --> SVC
    SVC --> CORE
    SVC --> DISC
    SVC --> STORE
    STORE --> CORE
    DISC --> CORE
    DISC --> ADAPT
    DISC --> SEM
    SEM --> INV
    INV --> POL
    POL --> MIG
    MIG --> VAL
    VAL --> REP
    INV --> REP
```

**模块现状**：分层全部实现。扫描落库后由 `inventory.assets` 从全项目 findings 重建跨扫描去重资产，`AssetService` 统一支持清单、Dashboard、详情、复核和报告；`PQCService` 与 `GuomiService` 各以只读资产快照调用自己的纯函数引擎，CLI/API/报告/UI 共用结果但从不共享结论。`migration` 只读消费两套已完成评估，生成 7 维比较、共享前置、冲突、混合方案评审和任务 DAG；`MigrationService` 负责不可变计划、人工决定与 digest 校验。`validation` 从计划派生验证任务，探测 OpenSSL/GmSSL/Tongsuo/liboqs 的真实版本与能力，执行固定功能模板、记录脱敏命令与输入版本、比较迁移前后扫描，并按六态与证据规则落库；`ValidationService` 区分执行状态与证据状态。`services.reports` 输出 JSON / HTML / SARIF 2.1.0 与 CBOM；`storage.db` 提供 online backup/restore 与 integrity/schema 校验；`rules.registry` 支持内置包与 `CRYPTALOOM_RULE_PACKS` 外部包的统一质量门。

桌面端是自包含 Electron 应用（45.5.0）：安装包把 PyInstaller 冻结的 CLI、API、Web UI 与规则包放进 `resources/backend`，主进程优先启动它，健康检查后加载回环 Web UI；源码运行仍可回退到本机 CLI，`CRYPTALOOM_BIN` 可显式覆盖。单实例、只清理自启进程，CSP/导航锁/sandbox 齐全。Release 的 desktop job 关闭，不发布桌面包（[ADR-0019](../decisions.md#adr-0019)、[ADR-0023](../decisions.md#adr-0023)）。UI 与 API 同源，API 不发送 CORS 头，写保护由 Host/Origin 守卫承担（[ADR-0020](../decisions.md#adr-0020)）。自动迁移执行不在范围。

关键约束：`cli` 与 `api` **都不得绕过 `services` 直接读写数据库**——`services` 是唯一的能力实现，两个入口只是薄适配器（见 [ADR-0005](../decisions.md#adr-0005)）。

## 3. 模块职责与禁止事项

| 包 | 职责 | 明确禁止 |
|---|---|---|
| `cryptaloom.core` | 领域枚举、Pydantic 数据契约、ID 方案、证据摘要、路径安全、数据目录解析 | 读取文件、解析源码、执行业务分析 |
| `cryptaloom.storage` | SQLite 迁移、连接与事务、仓储（唯一写 SQL 的地方） | 业务校验、领域判断 |
| `cryptaloom.services` | 项目/扫描编排、资产查询与复核、Dashboard 汇总、PQC/Guomi 评估编排、双目标评估与迁移计划/决定编排、验证任务派生/适配器选择/证据判定、证书/TLCP/工具证据、JSON/HTML 报告 | 直接写 SQL、解析源码做算法判断、生成无证据迁移结论、把测试通过说成全系统安全 |
| `cryptaloom.discovery` | 源码遍历、清单文件发现与条目分类、实际覆盖范围记录 | 执行被扫描项目的代码或构建脚本；解析清单内容（由 `inventory` 负责）；采集配置/证书内容 |
| `cryptaloom.semantic` | 用途/操作判定、参数提取、判定依据与 unknown 记录 | 仅凭变量名/注释/字符串断言用途；产出 C4 |
| `cryptaloom.inventory` | 首批清单解析（含 Maven/Gradle）、受控 JAR 元数据/字节码读取、图构建/校验、跨扫描资产去重与稳定 ID | 把「依赖存在」升级为「已使用」；合并不同用途/位置/参数；执行 setup.py/conanfile.py/Maven/Gradle/JAR |
| `cryptaloom.policies` | 独立 PQC / Guomi / 组合 profile 评估；PQC 与 Guomi 各有规则包、加载器与纯函数引擎 | 两个 profile 共享结论、把算法并列启用说成「安全混合」、从证据强度推导风险、宣称合规 |
| `cryptaloom.migration` | 双目标比较、7 维差异、共享前置/冲突、混合方案评审、任务 DAG、人工决定与路线报告 | 合并两套 verdict、自动改写业务代码/配置、自动启用混合方案、把接受任务说成迁移完成 |
| `cryptaloom.validation` | 验证任务、固定功能模板、工具能力探测、外部命令/库适配、迁移前后差异、证据状态与报告 | 把单次测试通过表述为全系统安全；工具缺失时伪造通过；未授权网络探测 |
| `cryptaloom.adapters` | TLCP / 国密工具证据适配：外部工具能力探测与结果归一 | 假定工具已安装或版本符合预期 |
| `cryptaloom.api` | 本地 HTTP 接口、Host/Origin 请求守卫、健康检查服务标识、SQLite 备份下载（与 CLI 同构的入口） | 与 CLI 重复实现业务逻辑；绕过 services 直接读写数据库 |
| `cryptaloom.cli` | 命令行入口、输出与退出码 | 绕过服务层直接读写数据库 |
| `apps/web` | 本地 Dashboard、资产清单/详情、PQC 与 Guomi 评估、迁移计划、迁移验证、图浏览器与报告入口 | 硬编码统计、示例数据混入真实视图、虚构迁移/验证/合规结论 |
| `rules/` | 版本化规则包与 Schema | 规则逻辑写进 Python 业务代码 |

## 4. 目录映射

分层语义与目录布局的对应关系。本项目采用单一 Python 发行包 + `src` 布局，保持同一分层边界（理由见 [ADR-0002](../decisions.md#adr-0002)）。

| 分层 | 本项目位置 |
|---|---|
| `apps/cli` | `src/cryptaloom/cli` |
| `apps/api` | `src/cryptaloom/api` |
| `apps/web` | `apps/web`（一致） |
| `packages/core` | `src/cryptaloom/core` |
| `packages/discovery` | `src/cryptaloom/discovery` |
| `packages/semantic` | `src/cryptaloom/semantic` |
| `packages/inventory` | `src/cryptaloom/inventory` |
| `packages/policies` | `src/cryptaloom/policies` |
| `packages/migration` | `src/cryptaloom/migration` |
| `packages/validation` | `src/cryptaloom/validation` |
| `packages/adapters` | `src/cryptaloom/adapters` |
| `rules/`、`tests/`、`docs/`、`scripts/`、`.github/` | 同名目录 |

## 5. 数据流（目标态）

```mermaid
sequenceDiagram
    participant U as 用户 (CLI/UI)
    participant O as Orchestration
    participant D as Discovery
    participant S as Semantic
    participant I as Inventory
    participant P as Policy (pqc/guomi)
    participant V as Validation

    U->>O: 创建项目 + 扫描配置
    O->>D: 遍历范围（排除项、大小/深度上限）
    D->>D: 采集证据（源码/清单/配置/证书）
    D->>S: 候选调用 + 证据
    S->>S: 归一化用途与参数（unknown 允许）
    S->>I: 资产 + 证据 + 置信度/状态
    I->>P: 资产快照
    P->>P: 独立评估 PQC / Guomi
    P->>I: 评估结果 + 未决项
    I->>U: 清单 / 图 / 报告
    U->>V: 请求验证任务
    V->>I: 验证结果（环境、输入版本、日志摘要）
    I->>U: 前后差异 + 审计证据
```

每一步都必须能单独失败并降级：单文件解析失败记录为该文件的错误，不中断整次扫描；外部工具缺失记录为 `not_available`，不伪造结果。

### 5.1 扫描到报告

1. `project add` 只登记路径与忽略规则，不读取、不上传源码；
2. `scan` 遍历文件（受大小、深度、条目数与二进制检测限制），按语言分发到检测器；
3. 同一遍解析同时产出函数/方法符号与调用点；项目级解析器只在目标唯一时连 `calls_function`，并对密码配置字面量做有界跨函数传播；启用 `compile_commands.json` + libclang 时，跨 TU 阶段按翻译单元分片（默认最多 4 个进程，`--workers 1` 串行），父进程按源路径排序合并；
4. 检测结果进入语义求值，确定用途、参数与置信度，再落成 finding；
5. finding 汇总为去重资产与资产图；只有 confirmed 调用才产生算法节点和 `calls_api` 边；函数节点通过 `uses_asset` 指向其调用点对应的去重资产，传播结果写入 `propagates_crypto_context`；
6. 评估层读资产做 PQC / Guomi 判定；迁移层只读消费两套评估，比较并生成计划；验证层从计划派生任务；
7. 报告层从同一份 summary 派生 JSON / HTML / SARIF / CBOM，CLI 与 Web 共用这条链路。

## 6. 关键设计决策

| 决策 | 结论 | 记录 |
|---|---|---|
| 后端/前端语言 | Python 3.14 / TypeScript，不引入第二套后端语言 | [ADR-0001](../decisions.md#adr-0001) |
| Python 打包布局 | 单一发行包 + `src` 布局，子包对应逻辑层 | [ADR-0002](../decisions.md#adr-0002) |
| 依赖锁定与 CI 矩阵 | pip 全量锁定 + npm lockfile；Windows/Linux × Python 3.14 | [ADR-0003](../decisions.md#adr-0003) |
| 持久化 | SQLite，短连接 + WAL，迁移用 Python 描述，只向前 | [ADR-0004](../decisions.md#adr-0004) |
| 服务边界 | 回环 HTTP API；CLI 与 UI 共用 `services`，API 不得比 CLI 多做事 | [ADR-0005](../decisions.md#adr-0005) |
| 数据契约实现 | Pydantic v2，`extra="forbid"`，跨字段不变量在构造期校验 | [数据模型](#data-model) |
| 证据存储 | 只存 `sha256` 摘要 + 长度，不存明文片段 | [`../detection-boundaries.md`](../detection-boundaries.md) |
| 路径安全 | `pathlib` + 解析后根目录比较，符号链接逃逸即拒绝 | `core/paths.py` |
| 规则格式 | YAML/JSON + JSON Schema 2020-12，正/负/边界例必填 | [`../rules-authoring.md`](../rules-authoring.md) |
| 规则匹配 | 符号级精确匹配；`MatchKind` 按语言区分；结论强度由证据决定 | [ADR-0006](../decisions.md#adr-0006) |
| 语义与 C3 | 按 `rule_id` 精确求值；C3 只由同一作用域内可证明的局部绑定解锁；三轴分离 | [ADR-0007](../decisions.md#adr-0007) |
| 资产图与证据边 | 项目级稳定 ID 增量图；依赖/链接/调用分型；无证据不建边；算法节点只来自确认调用 | [ADR-0008](../decisions.md#adr-0008) |
| PQC 策略层 | 独立规则包；按用途匹配；候选类别不变量；迁移状态固定未开始 | [ADR-0009](../decisions.md#adr-0009) |
| Guomi 策略层 | 独立 `guomi` profile；固定 `compliance_claimed=false`；SM2 按用途拆分；候选人工决定；五类影响必须完整 | [ADR-0010](../decisions.md#adr-0010) |

## 7. 扩展点

1. **规则包**：新增算法/API/库规则不改代码，只加规则包；检测规则还必须附 fixture（30 包 / **443 条**规则 = 362 检测 / 51 算法 / 30 库，**590 个检测符号**）。C++ 的 `type_reference` 匹配把类型声明记为 C1 配置线索，绝不升级为已执行调用；`auto` 声明只从其 `new` / `std::make_shared` / `std::make_unique` / 直接构造 / 花括号初始化器提取类型；同词法作用域内可证明接收者类型的方法调用按 C2/`AST_CALL` 记录，未知接收者不猜；当前还支持 `namespace` 与 `using Ns::Type;` 类型解析、Python 多级 fluent 链与显式参数注解。Java 规则使用 `java_method`，项目自定义同名类需 import/FQN 证明归属；JAR 字节码使用独立 `BYTECODE_CALL`。**当前 C++ 方法伪符号只有 Botan 包登记的 3 条规则，其他 C++ 库没有同类规则；该能力是通用机制，不是已验证的通用覆盖。** PQC 与 Guomi 各自使用独立的 `policies/*/packs/*.yaml`，每条算法/规则必须带来源、版本、理由与正/负/边界测试引用。C3 规则还需证明局部数据流。
2. **策略 profile**：`pqc`、`guomi`、`pqc+guomi` 为独立策略包；新增自定义 profile 不改资产模型。
3. **语言支持**：Discovery 以语言适配器注册（Python、C/C++、Java）。新增语言需要解析器、`MatchKind` 取值、规则与 fixture 三件套；Java 源码使用 `java_method`，JAR 字节码使用独立 `BYTECODE_CALL`，不冒充源码 AST。
4. **外部工具适配**：`adapters` 暴露 `available()/version()/run()` 三件套，缺失时降级为 `not_available`。
5. **报告格式**：`services.reports` 统一生成 JSON 核心事实源，并派生 HTML 与 SARIF 2.1.0；覆盖统计从 `ScanRun.summary` 单一结果源派生，避免各入口分别计算。新增语言、规则或报告字段时必须同步更新 JSON/HTML/SARIF/Web UI 契约与测试。

## 8. 失败与降级策略

| 场景 | 行为 |
|---|---|
| 单文件无法解码 / 过大 / 解析失败 | 记录 `file_errors`，扫描状态降为 `partial`，继续其余文件；能解析但带语法错误的文件只产出 `candidate` 级命中 |
| 跨 TU libclang worker 异常 | 该 TU 计为 `translation_units_failed`，不中止整次扫描；父进程按源路径排序合并其余结果，保证串行/并行语义一致 |
| 目录深度或文件数超限 | 停止遍历该子树，`scope.truncated = true`，报告中披露 |
| 符号链接指向根目录外 | 拒绝并记录 `PathEscapeError`，不跟随 |
| 外部工具缺失或版本不符 | 能力标记 `not_available`，相关结论输出 `unknown`，不阻塞其它能力 |
| 网络探测未获授权 | 不发起任何请求 |
| 数据库被占用（Windows 文件锁） | 明确报错并提示关闭占用进程，不静默丢数据 |

## 9. 测试架构

| 层次 | 位置 | 内容 |
|---|---|---|
| 单元 | `tests/unit` | 数据契约不变量、ID/摘要、Schema 与质量闸门、迁移执行器、遍历分类 |
| 跨平台 | `tests/cross_platform` | 路径包含关系、盘符/大小写、中文与空格路径、符号链接逃逸 |
| 集成 | `tests/integration` | 遍历 → 入库 → 聚合；扫描 → 图构建/增量更新；跨扫描资产/复核/报告时点；API 路由与错误映射；CLI 命令体与退出码 |
| 端到端 | `tests/e2e` | 真实 CLI/API 子进程；Playwright 15 条驱动真实 Chromium 完成资产、图、报告、复核、项目上下文与设置主流程；可选 1 条真实 Electron 桌面端验收，另有打包后 `win-unpacked`/安装目录的内置后端冒烟 |
| 前端 | `apps/web/src/**/*.test.tsx` | 渲染、空状态、无伪造数据 |

CI 配置覆盖两个平台的同一组 fixture。托管 Actions 暂未启用时，以 `scripts/check.ps1` / `check.sh` 与本地 Windows/Linux 实测替代。路径展示统一为正斜杠，语义结果必须一致。

集成与端到端是**两层，不是一层**：集成测试直接调用 `main()`/`create_app()`，快且能覆盖分支；端到端测试只验证"装出来的东西能用"，因此不追求覆盖率（子进程的覆盖率不会回传）。

## 10. 已知限制

- **语义推断是受限的**：可提取可证明的调用参数并按 `rule_id` 判定用途，EVP 摘要可提取为 `digest` 但不冒充签名算法；Python 只追踪同一作用域内已知工厂绑定（含失效语义与内联构造接收者），C++ 只追踪同一词法作用域内的简单接收者变量，不跨函数、不跟踪类字段/`this->` 或返回值；静态扫描最高 C3，不产出 C4；
- **命中、图节点与资产是不同数据**：`assets.measured` 统计 findings 行；图记录依赖/调用关系；`asset_inventory` 才是跨扫描去重资产。资产聚合只覆盖已保存 findings，不证明运行时执行或完整调用链；
- **清单解析是首批而非全格式**：Python 支持 pyproject/requirements/poetry.lock/Pipfile/Pipfile.lock/setup.cfg；Node 支持 package.json/package-lock/npm-shrinkwrap/pnpm-lock/Yarn classic 与 Berry；C/C++ 支持 CMake/conanfile.txt/vcpkg/meson/Makefile。`setup.py`、`conanfile.py` 明确不执行；未知格式记录 warning；
- **C/C++ 不再只是裸 tree-sitter**：`.h` 先 C、报错后才回退 C++；解析视图会清空 ABI/声明/属性标注（`*_API`、`*_EXPORT`、`__declspec`、`*_DEPRECATED`、`*_BEGIN_NAMESPACE`、`EXTERN_C_BEGIN`、`extern template class` 等），但原始 excerpt/行号不变。同文件函数式单层宏可证明展开、局部可证明函数指针可追踪；通用宏展开仍未实现，对象式别名与复杂宏/未赋值指针漏报；`#include` 只作为线索写入 `limitations`；
- **依赖存在不等于使用**：`depends_on` / `link_hint` 只证明清单或构建文件写了什么；只有确认调用产生 `calls_api`、`uses_library`、`implements_algorithm`；
- 同一次扫描内文件分析按文件并行（进程池）；启用 `compile_commands.json` + libclang 时，跨 TU 解析另按 TU 并行（最多 4 个进程，按源路径排序合并，`--workers 1` 强制串行）；Crypto++ 174 TU gate 的串行 18 分 51 秒降至 478.4 秒（2.36×，语义结果逐项一致）；但同一项目仍不支持并发扫描（服务层按调用排队），也没有跨进程任务队列；
- 扫描进程被杀后，遗留运行要等**下一次 API 或 CLI 启动**才被标记为 `failed`；CLI 的每个命令都会调用 `recover_interrupted()`；
- 累积统计（累计扫描文件/字节）按"工作量"语义重复计数，同一文件扫两次算两次，界面有注释说明；
- 符号链接相关测试需要主机具备创建符号链接的能力：Windows 未开启开发者模式时会跳过并给出修复命令，Linux 环境无此限制；
- POSIX 大小写敏感语义只能在 Linux 验证，Windows 上该用例按平台跳过；
- macOS 未纳入验证矩阵；
- **Java 覆盖是源码规则 + 独立 JAR 检查，不是完整运行时证明**：树解析只覆盖已登记 JCA/JCE 与 Provider/BC 符号，建保守的有界跨函数调用图与白名单配置传播（深度上限 3，含 transformation 拆分、类型感知重载收窄、项目工厂接收者上下文与构造器字段桥接，见[检测边界](../detection-boundaries.md)），但不展开反射/动态代理；Maven/Gradle 只读声明与可读 lockfile，不执行构建、不下载依赖；`cryptaloom jar inspect` 只读 Manifest 与 class 字节码，JAR 不进入 `scan` walker、不建 `CALLS_API` 边，字节码命中固定 C1 candidate；JAR 无源码行号，动态分派/复杂别名不建模。Go/Rust/JS/TS 仍只发现、不解析。

---

<a id="data-model"></a>

## 数据模型（SQLite v8 与不变量）

| 项目 | 内容 |
|---|---|
| 状态 | 可执行契约（Pydantic v2）+ SQLite schema v8。契约覆盖项目、扫描范围、finding 与证据、跨扫描资产与生命周期、PQC/国密评估、双目标比较与迁移计划、人工决定、验证任务与运行证据、工具能力与扫描差异。`ScanRun.summary` 里的 `files_unsupported`、`findings_unknown`、`files_manifest`、`entries_dropped_files`、`entries_dropped_dirs`、`source_files_dropped`、`depth_limited_dirs` 均为附加字段；早期扫描缺这些键时报告显示“未记录”，不是 0。报告层在 JSON 之上派生 HTML、SARIF 2.1.0 与 CycloneDX 1.7 CBOM，CBOM 只读派生，不改数据库（见 [cbom-mapping.md](../user-guide/cbom.md#cbom-mapping)） |
| 代码 | `src/cryptaloom/core/models.py`、`core/enums.py`、`policies/pqc/models.py`、`policies/guomi/models.py`、`migration/models.py`、`validation/models.py`、`certificates/models.py`、`storage/migrations.py` |
| 设计依据 | 本文「1. 设计原则」；字段级定义以代码为准 |
| 不变量测试 | `tests/unit/test_models.py`、`tests/unit/test_guomi_rules.py`、`tests/unit/test_guomi_engine.py`、`tests/unit/test_guomi_certificates.py`、`tests/integration/test_migration_plan.py`、`tests/unit/test_validation_models.py`、`tests/unit/test_validation_comparison.py`、`tests/integration/test_migration_validation.py`、`tests/integration/test_graph_build.py` |

本节说明模型**为什么这样设计**，以及哪些组合被代码明确禁止。字段类型与默认值以 `core/models.py` 为准，下面的表只列会影响结论的约束。

---

### 1. 设计原则

1. **资产 ≠ 算法名**：同一算法的签名用途与密钥传输用途是两个资产，因为迁移后果不同。
2. **四个维度独立**：证据强度（`confidence_level`）、事实类型（`finding_status`）、人工复核（`review_status`）、证据来源（`evidence_type`）不得合并为一个「风险分」。
3. **不存敏感原文**：证据只存规范化摘要与长度，仓库路径一律相对于项目根。
4. **构造期拒绝非法状态**：跨字段约束用 Pydantic 校验实现，非法对象无法被创建。
5. **`unknown` 是一等答案**：用途、算法、依赖类型都允许 `unknown`，不允许猜测。

---

### 2. 实体总览

```mermaid
erDiagram
    PROJECT ||--o{ SCAN_RUN : "has"
    PROJECT ||--o{ COMPONENT : "contains"
    PROJECT ||--o{ LIBRARY_DEPENDENCY : "depends on"
    SCAN_RUN ||--o{ CRYPTO_ASSET : "produces"
    SCAN_RUN ||--o{ EVIDENCE : "collects"
    CRYPTO_ASSET ||--o{ EVIDENCE : "supported by"
    CRYPTO_ASSET }o--|| ALGORITHM_DEFINITION : "instantiates"
    CRYPTO_ASSET }o--o| API_DEFINITION : "called via"
    CRYPTO_ASSET }o--o| COMPONENT : "located in"
    CRYPTO_ASSET ||--o{ MIGRATION_ASSESSMENT : "assessed by"
    MIGRATION_ASSESSMENT ||--o{ MIGRATION_RECOMMENDATION : "yields"
    CRYPTO_ASSET ||--o{ VALIDATION_RUN : "validated by"
    PROTOCOL_ENDPOINT }o--o{ CRYPTO_ASSET : "negotiates"
    RULE_DEFINITION ||--o{ EVIDENCE : "justifies"
```

落库实体包括 `Project`、`ScanRun`/`ScanScope`、`scan_entries`、`Finding`、`settings`、
`graph_nodes`、`graph_edges`、`graph_builds`，以及 `crypto_assets`、`asset_findings`。图和资产都是
**项目级**的：扫描按稳定 ID 更新同一张图，并从全项目 findings 重建同一份去重资产清单。

`CryptoAsset` 是持久化实体。`asset_findings` 保存资产与原始 finding 的多对多证据链接；
`Finding` 仍是单次扫描观察，不能与跨扫描资产混用。图边仍必须带证据来源、类型与限制。

---

### 3. 核心实体

#### 3.1 `Project`

| 字段 | 约束 |
|---|---|
| `project_id` | 稳定标识，`new_id("prj")` |
| `name` | 展示名，1–200 字符 |
| `root_path` | 用户授权的绝对根路径（唯一允许存绝对路径的字段） |
| `created_at` / `updated_at` | 带时区；`updated_at >= created_at` |
| `scan_config` | 排除目录、语言、分析器开关、大小/深度上限 |
| `platform_info` | 采集平台信息，用于复现 |
| `is_fixture` | 测试 fixture 显式标记；UI 显示 `FIXTURE`，与用户真实项目分开 |
| `asset_identity_version` | 旧项目为 0，首次读取资产时按 findings 重建并写入 2，用于迁移旧资产 ID |

`ScanConfig` 的安全默认值：`follow_symlinks=False`、`respect_gitignore=True`、`max_file_size_bytes=2 MiB`、`max_depth=64`。

#### 3.2 `ScanRun` / `ScanScope`

| 字段 | 说明 |
|---|---|
| `status` | `queued` / `running` / `completed` / `partial` / `failed` / `cancelled` |
| `started_at` / `finished_at` | 终态必须有 `finished_at`；不得早于 `started_at` |
| `scanner_version` / `rule_pack_versions` | 结果可复现的前提 |
| `scope` | **实际**扫描路径、排除项、语言、文件数、字节数、`truncated` |
| `summary` | 真实计数，不允许负数；含 `files_scanned`/`files_analyzed`/`files_parsed`/`files_parse_failed`/`files_skipped`/`files_unsupported`/`findings_*`/`rules_loaded`/`rules_evaluated` 等 |
| `errors` / `warnings` | 单文件失败不隐藏 |

`scope` 描述的是「真的扫了什么」，不是「被要求扫什么」。报告必须披露 `scope`，否则读者会把「未发现」误读为「不存在」。

`summary` 含 `files_unsupported`（识别为 source 但语言不支持）与 `findings_unknown`（usage=unknown 的命中数）。两者是**附加字段**，早期扫描没有它们；报告与 UI 对缺失键按 `0` 展示，所以旧扫描里的 0 应读作“未记录”，不能当作“确认没有不支持文件或未知用途命中”。新扫描可直接采信。

#### 3.3 `CryptoAsset`

| 字段 | 说明 |
|---|---|
| `asset_id` | `stable_id("ast", project_id, algorithm, usage, operation, library, path, symbol, scope, occurrence)`；行号、源码文本与参数值不参与身份 |
| `algorithm_id` | 引用 `AlgorithmDefinition`，可为 `alg.unknown` |
| `usage_type` / `operation` | 用途与操作分别保存，`unknown` 合法；不同用途/操作不得合并 |
| `parameters` | 密钥长度、曲线、模式、输出长度等，仅在可识别时记录；规范化参数是观察属性，不参与资产身份 |
| `component_id` / `library_id` / `protocol_id` | 可空：无法关联时必须留空而不是猜 |
| `source_locations` | 相对路径 + 行号，只保留最近一次观察的 location |
| `confidence_level` | C0–C4 |
| `finding_status` | 事实类型 |
| `review_status` | 人工复核状态 |
| `first_seen_scan_id` / `last_seen_scan_id` | 重扫保持稳定；用于 current/stale 判定 |
| `is_current` | `last_seen_scan_id` 等于项目最近一次带 findings 的扫描时为 1；删除源码后为 0 |
| `finding_count` / `unknown_fields` / `limitations` | 证据数、最强代表观察的需复核字段与不能证明的事项 |
| `asset_findings` | 资产与原始 finding 的多对多链接；报告证据与详情共用 |

扫描完成后从全项目 findings 重建资产。unknown 取最强代表观察的字段，后续扫描解析后可从
`needs_review` 回到 `unreviewed`。合法人工 accepted/rejected 在重建时保留；旧身份迁移时通过
重叠证据转移复核决定，含 unknown 的资产不能被接受或回到 unreviewed。

#### 3.4 `Evidence`

| 字段 | 说明 |
|---|---|
| `evidence_type` | 15 种来源之一（见 §3.6） |
| `source_uri` | 清单文件、配置、证书或端点标识 |
| `scope` | 扫描范围 / 测试场景 / 端点范围 |
| `excerpt_digest` | `sha256:<64 hex>`，不得存原文 |
| `excerpt_length` | 摘要对应的规范化长度，便于判断片段规模 |
| `location` | 相对路径 + 行号（可空） |
| `rule_id` / `scanner_version` | 产生该证据的规则与版本 |
| `limitations` | 该证据**不能**证明什么 |
| `redacted` | 默认 `True` |

摘要在哈希前统一换行符（`CRLF`/`CR` → `LF`），否则同一文件在 Windows 与 Linux 检出后摘要不同，前后对比会失真。

#### 3.5 `RuleDefinition`

| 字段 | 说明 |
|---|---|
| `rule_id` / `rule_version` | 点分命名 + 正整数版本 |
| `rule_type` | `api_detection` / `algorithm_registry` / `library` / `protocol` / `policy` |
| `symbols` | 待匹配符号，`api_detection` 必填 |
| `semantic` | 规则命中后断言的算法/用途/操作，`algorithm: unknown` 合法 |
| `confidence_requirement` | 该规则最高可支撑的置信度 |
| `evidence_requirements` | 至少一种证据类型，`api_detection` 必填 |
| `references` | 可核查来源（标准编号/文档版本） |
| `match_kind` | `qualified_call`（仅 Python）/ `call`（仅 C/C++）/ `type_reference`（仅 C++）/ `java_method`（仅 Java）；`api_detection` 必填，见 [ADR-0006](../decisions.md#adr-0006) |
| `tests.positive` / `tests.negative` / `tests.boundary` | fixture 路径，`api_detection` 三者必填 |
| `enabled` | 是否启用 |

**质量闸门（代码强制）**：`api_detection` 规则若缺少 symbols、`match_kind`、正例、负例、边界例、`limitations`、`references` 或证据要求，构造即失败。

#### 3.5.1 `Finding`

一次扫描在某个位置命中的一条规则。它**不是** `CryptoAsset`：资产需要跨扫描去重与用途合并，`Finding` 只是「某次扫描看见了什么」。

| 字段 | 说明 |
|---|---|
| `finding_id` | 由 `scan_id + rule_id + path + line + symbol` 派生；同一行重复命中加 `-2` 后缀 |
| `scan_id` / `rule_id` / `rule_pack_id` / `rule_version` | 可回溯到规则与版本 |
| `language` / `library` / `symbol` | 命中对象 |
| `algorithm` / `usage` / `operation` | 语义结论，允许 `unknown`；`operation` 是统一操作轴 |
| `parameters` | `ExtractedParameter` 数组：值、来源类型、`unknown_reason`、敏感标记 |
| `semantic_basis` / `unknown_fields` | 判定依据与未知字段；未知字段触发 `needs_review` |
| `location` | `path` + `line_start` + `line_end` |
| `confidence_level` / `finding_status` / `review_status` | 证据强度、事实状态、人工流程三轴独立 |
| `evidence_type` / `evidence_types` | 主证据类型与完整证据列表（C3 为 `AST_CALL` + `DATA_FLOW`） |
| `excerpt_digest` / `excerpt_length` | `sha256:` 摘要 + 长度，不存原文 |
| `degraded` | 是否为降级命中（仅记号匹配） |
| `limitations` | 该条命中不能证明什么；含固定「静态分析无法证明运行时执行」 |

**不变量（模型强制）**：`degraded=True` 只允许 `SOURCE_TEXT` + `candidate` + `C0` 这一种组合；`evidence_type` 必须包含在 `evidence_types` 中；`unknown_fields` 非空时 `review_status` 必须为 `needs_review`。想让降级命中"更强"，只能让文件真正解析成功。语义字段定义见 `docs/detection-boundaries.md` 附录 A。

#### 3.5.2 `GraphNode` / `GraphEdge`

节点按 `project_id + kind + key` 派生稳定 ID；边按两端节点、关系、证据文件与行号派生稳定 ID。
同一项目重扫时按 ID upsert，`first_seen_scan_id` 保留，未出现的旧边/旧节点被删除。

| 节点 kind | key 示例 | 含义 |
|---|---|---|
| `project` | `prj_...` | 项目根 |
| `module` | `module:src/app` | 扫描路径推导出的目录归属 |
| `source_file` | `file:src/app/sign.py` | 被扫描的源码文件 |
| `function` | `function:sym_...` | 有函数体的函数/方法定义；key 为稳定符号键，属性含路径、语言与符号类型 |
| `package` | `package:python:cryptography` | 清单声明的包，带生态与版本 |
| `library` | `library:openssl` | 规则注册表中的密码库 |
| `api` | `api:openssl:EVP_DigestInit_ex` | 具体 API 符号 |
| `asset` | `asset:ast_...` | 跨扫描去重后的确认调用点；属性含 `asset_id` |
| `algorithm` | `algorithm:sha256` | 已确认调用指向的算法 |
| `protocol` | `protocol:...` | 运行时证据预留；当前不产出节点 |

| 边 relation | 允许的端点（source → target） | 允许的证据 | 它证明什么 / 不证明什么 |
|---|---|---|---|
| `contains` | project/module → module/source_file；source_file → asset | `SOURCE_TEXT` | 路径归属；也连接源码文件与去重资产，不证明构建产物包含该文件 |
| `depends_on` | project → package | `DEPENDENCY_MANIFEST` | 清单声明或锁文件条目；不证明已安装/导入/调用 |
| `link_hint` | project → library | `DEPENDENCY_MANIFEST` | 构建文件的链接目标名；不证明实际链接或加载 |
| `provides_library` | package → library | `DEPENDENCY_MANIFEST` | 包名与登记库同名；版本与实际加载未验证 |
| `calls_api` | source_file → api | `AST_CALL` | 已解析的源码调用点；不证明运行时执行 |
| `uses_library` | source_file → library | `AST_CALL` | 规则声明的库归属；不证明链接来源 |
| `implements_algorithm` | api/asset → algorithm | `AST_CALL` | 该调用点/去重资产语义指向的算法；不证明强度或运行时行为 |
| `defines` | source_file → function | `AST_DECLARATION` | 源码中的函数定义；只证明解析到该声明，不证明运行时分派或执行 |
| `calls_function` | function → function | `CALL_GRAPH` | 静态解析到唯一目标的直接调用；动态分派、函数指针、反射不连边；C/C++ 跨翻译单元默认不连边，仅在带 `compile_commands.json` 且启用可选 libclang 时按 USR 唯一证明连边，索引默认按 TU 多进程分片（[ADR-0026](../decisions.md#adr-0026)） |
| `propagates_crypto_context` | function → function | `DATA_FLOW` | 白名单配置字面量经参数抵达密码 API；只覆盖有界 1–3 层传播 |
| `uses_asset` | function → asset | `AST_CALL` | 函数体内含指向该去重资产的密码调用点；不表示函数拥有资产 |

**负向不变量**：`depends_on` / `link_hint` 不得产生算法节点；只有 `confirmed_static` 的
`Finding` 能产生 `calls_api`、`uses_library`、`implements_algorithm`。`GraphEdge` 构造器在
模型层拒绝「API 边无 rule_id」「API 边证据不是 `AST_CALL`」「`provides_library` 证据不是
`DEPENDENCY_MANIFEST`」以及「非 API 边携带 rule_id」；`defines`/`calls_function`/
`propagates_crypto_context`/`uses_asset` 也固定证据类型且不携带 rule_id。

**完整性与限额**：`validate_graph` 去重边、丢弃真正悬空的端点、按 relation 固定两端节点类型
（错配即丢弃并记 error）、检测结构环并丢弃闭环边、按 `max_nodes=8000` / `max_edges=12000` 截断。
边超限时按「密码证据 > 结构 > 批量 calls_function」的稳定优先级裁剪，避免先丢 finding/资产的图锚点。
递归函数与互相调用产生的 `calls_function` 环是真实代码属性，不参与环删除。节点上限导致的
端点缺失按截断处理（不记为错误，只合并为一条 warning）。所有丢弃和截断都写入扫描
warnings/errors，不静默。

**影响查询**：`GET /api/projects/{id}/graph/impact/{node_id}` 只沿已解析的 `calls_function`
有向边做 BFS，支持 `callers` / `callees` / `both` 与 `depth=1..8`，返回实际深度、截断状态、
所选子图内 unresolved/ambiguous 调用点数，并附带子图内函数的 `uses_asset` 资产边。非函数节点拒绝查询；
调用/传播边不会混入依赖方向。

---

#### 3.6 证据类型

`SOURCE_TEXT`、`AST_CALL`、`AST_DECLARATION`、`TYPE_REFERENCE`、`IMPORT_REFERENCE`、`CALL_GRAPH`、`DATA_FLOW`、`DEPENDENCY_MANIFEST`、`BINARY_SYMBOL`、`BYTECODE_CALL`、`CONFIGURATION`、`CERTIFICATE`、`NETWORK_PROBE`、`RUNTIME_TRACE`、`TEST_RESULT`、`MANUAL_REVIEW`。

类型决定「能支撑多强的结论」：例如 `SOURCE_TEXT` 最高只能支撑 C1，`DATA_FLOW` 在受限局部绑定的条件下支撑 C3，`RUNTIME_TRACE` / `TEST_RESULT` 才能支撑 C4。静态扫描不产出 C4。

#### 3.7 策略与验证实体

| 实体 | 关键点 |
|---|---|
| `MigrationAssessment` | 每个 profile（`pqc` / `guomi`）一行；`verdict` 由策略包定义，当前不预设词表；必须带 `rationale` 与 `unknowns`。`pqc+guomi` 不是第三套 verdict，而是两套结果并列 + `AssetComparison` |
| `MigrationRecommendation` | 候选方案 + 前提 + 影响范围；`requires_manual_decision` 默认 `True` |
| `ValidationRun` | 运行记录；保存环境、输入版本、脱敏命令、退出码、日志摘要与 digest、检查、范围、比较结果；`passed`/`failed` 必须有 `finished_at` |
| `AlgorithmDefinition` / `ApiDefinition` | 算法与 API 的登记信息，含 `references` |
| `LibraryDependency` | `kind` 区分 `direct` / `transitive` / `static_link` / `unknown` |
| `Component` / `ProtocolEndpoint` | 业务模块与协议端点（端点未被授权时不得探测） |

#### 3.8 PQC 策略契约

| 实体 | 关键点 |
|---|---|
| `PQCRulePack` | 独立 `pqc` profile、语义版本、`min_engine_version`；算法 ID 与规则 ID 唯一；恰好一条 fallback |
| `PQCAlgorithmDefinition` | 类别、允许用途、标准参数集、理由、前提、影响、权衡、来源与正/负/边界测试 |
| `PQCAssessmentRule` | 按 `algorithm_id + UsageType` 匹配；候选类别必须与规则类别一致；来源/版本/理由/测试必填 |
| `PQCAssessmentContext` | 保密年限、迁移周期、协议、性能与尺寸约束；缺失字段保留 `null`，摘要为规范化 JSON 的 SHA-256 |
| `PQCAssessment` | 固定 `migration_status=not_started`、`current_compromise_asserted=false`；含风险因素、候选、未知、人工复核、规则追溯 |
| `PQCProjectAssessment` | 项目级规则包版本、上下文摘要、资产总数与逐资产结果；不落库 |

`PQCCategory` 固定为 `signature` / `key_establishment` / `hash` / `symmetric` / `unknown`。哈希和对称规则不得声明候选；签名和密钥建立候选只能来自对应类别。所有候选 `requires_manual_decision=True`，引擎不选择 ML-KEM/ML-DSA/SLH-DSA 的具体参数集。

#### 3.9 Guomi 策略契约

| 实体 | 关键点 |
|---|---|
| `GuomiRulePack` | 独立 `guomi` profile、语义版本、`min_engine_version`；算法 ID 与规则 ID 唯一；恰好一条 fallback；规则匹配键 `(algorithm, UsageType)` 不得歧义 |
| `GuomiAlgorithmDefinition` | 候选族及其允许用途、参数集、理由、前提、五类影响、权衡、来源与正/负/边界测试；它表示可评估候选，不表示资产已在用 |
| `GuomiAssessmentRule` | `category` 必须与所路由的 `UsageType` 一致；`guomi_candidate` 必须是传统算法暴露且带候选，`already_guomi` 必须是国密暴露且不带候选，`needs_review` 不得带候选 |
| `GuomiAssessmentContext` | 部署协议、目标运行时（`gmssl`/`tongsuo`/`openssl`/`other`/`unknown`）、密钥管理约束、数据格式约束；缺失保留 `None`，约束去重排序，摘要为规范化 JSON 的 SHA-256 |
| `GuomiAssessment` | 固定 `profile=guomi`、`status=evaluated`、`compliance_claimed=false`；含 `sm2_role`、候选、五类影响、unknown、人工复核、规则追溯；`assessment_id` 必须由资产、规则包版本、上下文摘要和规则 ID 重算一致 |
| `GuomiProjectAssessment` | 项目级规则包版本、上下文摘要、总数、逐资产结果、verdict/exposure 计数；不落库；逐资产必须共享同一上下文与摘要 |
| `GuomiProjectAssessmentPage` | API 分页视图；`context_scope` 区分 `default`/`provided`，保留完整 `total`，只对 `items` 分页 |

`GuomiCategory` 固定为 `signature` / `key_establishment` / `hash` / `symmetric` / `certificate` / `protocol` / `unknown`；`GuomiImpactScope` 固定为 `interface` / `certificate` / `protocol` / `key_management` / `data_format`，每个登记算法必须覆盖全部五类。`sm2_role` 只取 `signature` / `key_exchange` / `public_key_encryption` / `certificate`；SM2 的签名、密钥交换、公钥加密与证书不得按算法名合并。证书记录 `SM2Certificate`、名称链 `SM2CertificateChain` 与文件报告 `SM2CertificateFileReport` 都是只读值对象，不写入 SQLite。

#### 3.10 双目标与迁移计划契约

| 实体 | 关键点 |
|---|---|
| `DualAssetAssessment` | 嵌入完整 `CryptoAsset`、可选 `PQCAssessment`/`GuomiAssessment`、可选 `AssetComparison`；profile 形状由构造器强制：`pqc` 不得带 Guomi，`guomi` 不得带 PQC，`pqc+guomi` 必须三者齐全；嵌入评估的 `asset_id` 必须一致 |
| `DualProjectAssessment` | 两套规则包身份分别保留；`total` 等于逐资产数、资产 ID 唯一、item profile 一致；`compliance_claimed` 固定 `false`；分页版 `DualProjectAssessmentPage` 只切 `items` |
| `TargetOption` | 一侧原始 verdict/exposure/候选摘要/unknown；PQC 候选不得携带 Guomi `role` |
| `AssetComparison` | 恰好一条 PQC + 一条 Guomi option；7 个 `DifferenceDimension` 必须齐全且唯一；冲突 ID、共享前置 ID 在资产内唯一；`requires_manual_decision=True` |
| `SharedPrerequisite` / `PlanConflict` | 共享前置至少一个维度并带两侧 rule id；冲突固定 5 类、严重度 `blocking`/`review`，必须给出 resolution |
| `MixedSchemeAnalysis` | 固定 `status=review_required`、`automatic_activation=False`、`safe_to_enable=False`；没有 `is_safe`/`may_enable` 字段；标准引用、安全证据、协议要求、限制均非空 |
| `PlanTask` / `PlanTaskSource` / `TaskTrace` | 任务 ID 唯一；`source.asset_id` 必须等于任务资产；定向任务只能追溯匹配 profile，`shared` 任务至少两条 trace；每任务至少一条 trace，且 trace 唯一；不得自依赖 |
| `TaskDependencyEdge` | 与全部 `depends_on` 完全一致；端点必须是本计划任务 |
| `PlanTask` 状态输入 | `TaskBlocker` 四类：`unknown_fact`/`conflict`/`protocol_proof`/`manual_decision`；人工决定只解除 `manual_decision` |
| `ImpactGraph` | 节点 6 类（asset/component/library/protocol/source/task），边 `affects`/`has_task`；节点 ID 唯一、边端点存在；未截断时必须覆盖全部任务 |
| `PlanDecision` | `(project_id, plan_version, task_id)` 稳定决定 ID；拒绝必须 `not_applicable`，接受不得 `not_applicable`；`updated_at >= decided_at` |
| `MigrationPlan` | 不可变快照；`plan_id` 由项目与版本稳定生成；拓扑序覆盖全部任务且不违反依赖；摘要任务数与任务列表一致；`computed_input_digest` 排除 digest/生成时间/创建状态/决定 |
| `MigrationPlanView` / `MigrationPlanPage` | 快照 + 最新决定 + 计算任务状态；页面只切任务，状态必须与返回任务一一对应 |
| `MigrationRulePack` | 独立 `pqc+guomi` profile、语义版本、最低引擎版本；3 条 curated mixed scheme，scheme ID 唯一 |
| `DualAssetAssessment.limitations` | 至少一条；组合层必须声明“并列保留、不改变 verdict、不推断安全” |
| `compliance_claimed` | 双目标项目评估与页面固定 `false` |

#### 3.11 验证契约

| 实体 | 关键点 |
|---|---|
| `FunctionalTestTemplate` | 固定 `template_id`、`test_type`、输入修订与 covered/not_covered；内置模板 ID 为 `signature-roundtrip-v1`、`public-key-encryption-roundtrip-v1`、`kem-roundtrip-v1`、`tls-handshake-v1`；无适用模板用 `not-applicable-v1` |
| `ValidationInput` | 只存输入修订、长度与 SHA-256 digest，不存密钥/共享秘密；digest 必须是合法 sha256 |
| `ValidationTarget` | 具体候选资产、源算法、用途、目标族与参数集；不把源资产算法当作目标算法 |
| `NetworkTarget` | `host/port/server_name` + `authorization` 固定 `True`；host 不得含协议、斜杠、空格或以 `-` 开头；只能由调用方显式构造 |
| `ToolCapability` | `adapter_id`、显示名、可执行路径、版本、`available`/`missing`/`error`、签名/KEM 算法、支持的测试类型、探测命令、限制与探测时间；缺失不得伪造能力 |
| `ValidationCheck` / `CommandRecord` | 检查 ID/描述/是否通过/观察摘要；命令 argv 脱敏、退出码、期望退出码、`success`/`expected_failure`/`unexpected_failure`/`timeout`、stdout/stderr 摘要与 digest |
| `ValidationEnvironment` | Python、平台、主机名摘要、工具版本；同一环境之外不得复用旧结论 |
| `ValidationScope` | covered/not_covered 与固定 `system_security_claimed=False`、说明“通过仅限记录环境与用例” |
| `ScanMigrationPair` | 同一路径上不同算法资产的 source/target 配对；目标算法必须属于计划目标族，不能以同 asset_id 冒充迁移 |
| `ScanComparison` | 五类差异 `migrated`/`remaining`/`uncovered`/`new`/`removed`；计数自洽；`coverage_complete` 需 after scan completed 且未截断 |
| `ValidationTaskView` | 计划任务、template_id、目标、运行状态、证据状态、最新运行、运行次数、原因；状态与证据分离 |
| `ValidationRunRecord` | 运行 ID、计划/任务、模板、测试类型、适配器、状态与证据状态、时间、输入、目标、检查、命令、范围、比较、限制、日志 digest；`passed` 证据必须带完整比较且目标 migrated |
| `ValidationPlanSummary` / `ValidationPlanView` / `ValidationReport` | 六态计数与证据计数；只汇总每任务最新运行，报告固定 `system_security_claimed=false` |
| `not_applicable` 运行 | 不得带 commands/checks；证据状态必须为 `not_applicable`；工具缺失或模板不适用时仍保留限制 |

---

### 4. 置信度与状态的合法组合

`FindingStatus.allowed_confidence` 是唯一权威表，代码在构造 `CryptoAsset` 时强制：

| finding_status | 允许的 confidence | 含义 |
|---|---|---|
| `candidate` | C0, C1, C2 | 有线索但未确认为调用 |
| `confirmed_static` | C2, C3 | AST 调用已确认 |
| `configured` | C1, C2, C3 | 配置显式声明 |
| `runtime_observed` | C3, C4 | 特定场景观测到 |
| `test_validated` | C4 | 指定用例验证通过 |
| `unknown` | C0, C1 | 无法可靠判断 |
| `suppressed` | 任意 | 工作流状态，不改变证据强度 |

被拒绝的示例（均有测试）：`candidate + C4`、`test_validated + C3`、`confirmed_static + C0`、`runtime_observed + C2`、`unknown + C3`。

**置信度不是风险**：C4 表示「证据充分」，C0 表示「证据弱」，两者都不表示风险高低。

---

### 5. 标识符方案

| 前缀 | 用途 | 生成方式 |
|---|---|---|
| `prj` | 项目 | `new_id` |
| `scn` | 扫描任务 | `new_id` |
| `ast` | 密码资产 | `stable_id("ast", project_id, algorithm, usage, operation, library, path, symbol, scope, occurrence)`；已落库 |
| `evd` | 证据 | `stable_id` |
| `nod` | 图节点 | `stable_id("nod", project_id, kind, key)` |
| `edg` | 图边 | `stable_id("edg", project_id, relation, source, target, source_uri, path, line, rule_id)` |
| `pqc` | PQC 评估 | `stable_id("pqc", asset_id, rule_pack_version, context_digest, rule_id)`；不落库 |
| `guomi` | Guomi 评估 | `stable_id("guomi", asset_id, rule_pack_version, context_digest, rule_id)`；不落库 |
| `gmcert` | SM2 证书 | `certificate_id` 由证书 DER 摘要派生；证书链 `stable_id("gmcert", *sorted(certificate_ids))`；不落库 |
| `gmtlcp` | TLCP 静态配置报告 | `stable_id("gmtlcp", source, content_digest)`；不落库 |
| `dual` | 双目标单资产结果 | `stable_id("dual", asset_id, profile, assessment_id[, guomi_assessment_id, pack_version])`；不落库 |
| `cmp` | 资产比较 | `stable_id("cmp", asset_id, pqc_assessment_id, guomi_assessment_id, pack_version, outcome)`；不落库 |
| `prereq` / `conf` | 共享前置 / 冲突 | `stable_id` 基于资产、维度或冲突类型与两侧 rule id；不落库 |
| `mplan` | 迁移计划 | `stable_id("mplan", project_id, str(plan_version))`；落库 |
| `task` / `block` / `edge` | 计划任务 / 阻塞项 / 依赖边 | `stable_id` 基于计划、资产、目标、阶段或两端任务；随快照落库 |
| `dec` | 人工决定 | `stable_id("dec", project_id, str(plan_version), task_id)`；落库 |
| `imp` / `iedge` | 影响图节点 / 边 | 随计划快照落库 |
| `val` | 验证任务 | `new_id` |

- 前缀规则：`^[a-z][a-z0-9]{1,11}$`，非法前缀直接抛 `InvalidIdentifierError`；
- `stable_id` 用 `\x1f` 连接参与字段，避免 `("ab","c")` 与 `("a","bc")` 碰撞；
- 稳定性要求：同一项目的同一发现在重新扫描后应得到相同 `asset_id`，否则 前后对比会失效。

---

### 6. 时间、路径与编码约定

| 约定 | 规则 |
|---|---|
| 时区 | 所有时间戳存 UTC 且必须带时区；裸 `datetime` 被拒绝 |
| 路径存储 | 仓库内路径一律相对根、正斜杠、不含 `..`；绝对路径只出现在 `Project.root_path` |
| 路径比较 | 解析符号链接后比较；Windows 大小写不敏感 |
| 显示 | 报告与 UI 统一正斜杠，Windows 与 Linux 输出可直接对比 |
| 编码 | 文本按 UTF-8 处理；无法解码的文件记录为错误而不是猜测 |
| 换行 | 摘要前统一为 `LF` |

---

### 7. 版本与演进

- 模型演进需在 `CHANGELOG.md` 记录；破坏性变更必须新增 ADR 并给出迁移方案（引入 SQLite 后尤其重要）；
- 数据库 schema 版本与包版本分离，首版迁移脚本已随库发布；
- 新增枚举值属于兼容变更，但删除/重命名枚举值属于破坏性变更；
- 规则包 Schema 变更需同步更新 `rules/_schema/rule-pack.schema.json` 与 `tests/unit/test_rule_schema.py` 的词表一致性测试。

---

### 8. 落地状态（含未落地部分）

| 规划对象 | 状态 |
|---|---|
| 持久化表结构 / SQLite DDL | ✅ 已落地：迁移 v9 含 `crypto_assets` / `asset_findings`、`findings.scope`、`projects.is_fixture` / `asset_identity_version`、`migration_plans` / `migration_plan_decisions` / `migration_blocker_closures`、`validation_runs`，以及项目/扫描/findings/settings/图表 |
| `Finding` 落库 | ✅ 已落地：位置、语义字段、状态/置信度/复核三轴、证据列表、摘要、`degraded`、`limitations` |
| `GraphNode` / `GraphEdge` 落库 | ✅ 已落地：项目级增量图、证据边、去重/环检测/限额 |
| 清单解析（Python/Node/C） | ✅ 首批：pyproject/requirements/poetry/Pipfile/setup.cfg；package.json/package-lock/pnpm；CMake/conan/vcpkg/meson/Makefile；不执行 setup.py/conanfile.py |
| `CryptoAsset` / 证据链接落库（去重资产） | ✅ 已落地：项目级稳定 ID、跨扫描聚合、多对多 `asset_findings`；`Evidence` 独立实体仍未落库 |
| 图边表（`contains`、`calls_api`、`uses_library`、`implements_algorithm` 等） | ✅ 已落地（含 `source_file → asset`） |
| 报告序列化格式 | ✅ JSON/HTML 已落地；另外 PQC/Guomi 项目级与逐资产章节；SARIF 2.1.0 已落地（`report_schema=cryptaloom.report/v1`）；四种格式共用 `coverage.statistics`/`findings_breakdown`/`rule_coverage` |
| PQC 评估契约 | ✅ 已落地：独立规则包、用途匹配、上下文摘要、固定未迁移状态；只读不落库 |
| Guomi 评估契约 | ✅ 已落地：独立规则包、SM2 用途、五类影响、固定 `compliance_claimed=false`；只读不落库 |
| 双目标比较契约 | ✅ 已落地：`DualAssetAssessment`/`AssetComparison`；不落库，计划快照内嵌 |
| 迁移计划与人工决定 | ✅ 已落地：`migration_plans.snapshot` 存不可变计划，`migration_plan_decisions` 按 `(project_id, plan_version, task_id)` 存最新人工决定；无“迁移完成”状态。快照里的 `status` 固定为生成时的值（`needs_decision`），实时状态以 `plan_status` 为准；`blocked_by_evidence` 只来自未解除的证据阻塞（`unknown_fact` / `conflict` / `protocol_proof`）。证据可逐个解除或撤销：协议证明只接受同项目/版本/任务的通过协议握手运行，其余类型只接受人工声明（≥ 10 字 + 负责人）。`done` 仍受未解除证据与未满足依赖约束 |
| 验证证据 | ✅ 已落地：`validation_runs` 保存运行快照；功能模板、工具探测、协议握手、扫描差异与证据状态已完成。验证任务由迁移计划派生（共用 `plan_version` 与任务 ID），运行结果更新自身证据状态；`protocol_handshake` 且 `status=passed` 的运行会经钩子自动解除对应 `protocol_proof` 阻塞（其他测试类型不自动解除）。仍未形成全自动闭环：验证证据不推进任务执行状态，也不代表迁移完成；GmSSL/Tongsuo/liboqs 适配器待真实安装环境复验 |
| SM2 证书 / TLCP 静态证据 | ✅ 已落地：手写 DER/PEM 解析、名称链、TLCP 配置检查、显式工具探测；仅 CLI 暴露，不落库 |
| 数据库迁移框架 | ✅ 已落地（Python 描述的版本化迁移，只向前） |