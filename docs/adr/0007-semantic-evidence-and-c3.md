# ADR-0007：语义判定与受限 C3 数据流

## 标题

`ADR-0007：语义结论由按 rule_id 精确匹配的求值器产生；C3 只由同一作用域内可证明的局部绑定解锁`

| 项目 | 内容 |
|---|---|
| 状态 | Accepted |
| 日期 | 2026-11-20 |
| 决策者 | 架构 / 检测 / 语义（v0.3） |
| 相关阶段 | v0.3 |
| 影响范围 | `core/enums.py`、`core/models.py`、`detection/`、`semantic/`、`storage/`、API、Web UI、规则包 |
| 前置决策 | [ADR-0006](./0006-rule-matching-contract.md) |

## 背景

ADR-0006 固定了 v0.2 的匹配契约：符号级精确匹配，证据强度决定状态，静态扫描最高 C2。它同时留下一个条件：v0.3 解锁 C3 前必须新增 ADR 说明什么证据才够。

v0.3 的任务是在不退回文本匹配的前提下回答「这个调用在做什么」：RSA 签名与加密、ECDSA 与 ECDH、SM2 签名/加密/密钥交换必须分开；无法判断时必须 `unknown` 并记录限制。直接放宽匹配（例如给裸 `sign` 建规则）或用变量名猜用途都会破坏 ADR-0006 建立的信噪比。

## 备选方案

| 方案 | 优点 | 缺点 | 结论 |
|---|---|---|---|
| A. 保留 C2 上限，只给 API 加用途标签 | 最安全，改动小 | `private_key.sign()` 与 `public_key.verify()` 无法区分；任务书关键用途区分做不到 | 否决 |
| B. 按裸方法名建规则（`sign`、`verify`） | 覆盖看起来最高 | 任何对象的同名方法都会命中，正好违反 ADR-0006 | 否决 |
| C. 全程序类型推断 + 调用图 | 理论上最完整 | 跨平台成本高；缺少测试证据就会产出不可靠的强结论；v0.3 范围外 | 暂缓 |
| D. 受限局部数据流 + 内部伪符号 | 能区分关键用途；每条 C3 都能给出工厂调用依据；边界可枚举 | 只覆盖同一作用域内的已知工厂绑定，其他接收者仍漏报 | 采用 |

## 决策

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

## 后果

### 正面

- RSA sign/verify/encrypt/decrypt、ECDSA/ECDH、SM2 五种用途都有可测试、可解释的互斥判定。
- C3 增长的每一步都有明确依据：哪条工厂调用产生接收者、哪个实参产生参数。
- 参数变量不会伪装成字面量；摘要算法不会冒充签名算法。
- 每条语义结论都带依据和限制，UI 可以直接展示，复核者无需反推规则实现。

### 负面 / 代价

- 规则数量从 70 增至 81，其中 7 条是仅在局部绑定成立时触发的伪符号规则；规则作者必须理解绑定边界。
- 跨函数、全局、属性链上的调用仍漏报；这些漏报是有意的，并写入 `docs/semantics.md` 与 `docs/detection-boundaries.md`。
- 语义求值器按 `rule_id` 分支，新增调用形态时需要同步增加针对性测试，不能靠通用正则扩展。
- 数据库 schema 升到 v3；旧版本引擎无法读取新字段，由版本闸门拒绝。

### 需要后续处理

- 若要追踪跨函数封装链、类字段或返回值传播，必须新增 ADR 定义完整数据流边界，并扩展测试矩阵；不得直接放宽局部绑定条件。
- 运行时证据接入时才讨论 C4 的采集与审计格式。
- 去重资产模型与依赖图属于 v0.4+，本决策不改变 `findings` 仍是命中条目的事实。

## 增补（2026-11-21，v0.3 加固）

本决策的三轴模型不变，补充两个已判定值：

1. **`not_applicable`**：该 API 不选择具体算法（熵源、TLS 上下文），与 `unknown` 不同；它不进入 `unknown_fields`，也不强制 `needs_review`。
2. **`OperationType.CONFIGURATION`**：构造参数对象的调用（PSS/OAEP/PKCS1v15/ECDSA/`Cipher`/`AES.new`）不冒充 sign/encrypt；方向与执行仍由后续调用证明。

这两项不改变 schema，也不引入 v0.4 的资产图或评估逻辑；规则总数在该次加固后为 98（69 检测 / 21 算法 / 8 库）。
