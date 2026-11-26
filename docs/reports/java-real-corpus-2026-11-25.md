# Java 真实密码项目语料实测（2026-11-25）

## 结论

三项优化里，**高频 JCA/BC 规则扩充在真实 Java 密码项目上产生了明确、可复核的增量**；**常量传播与类型解析在这一批真实语料上的直接 finding 增量为 0**，它改善的是正确性边界和合成场景，不能包装成真实项目命中提升；**真实语料基准本身已经建立**，但只够支撑 yield/parse 对比与抽样核验，尚不足以计算项目级 precision/recall。

在 5 个固定版本、未修改源码的真实项目、3,645 个 Java 文件上：

- findings **872 → 1,120**，净增 **248（+28.4%）**，全部 `confirmed_static` / C2，candidate 为 **0**；
- 新增命中来自 22 条新规则中的 18 条（其余 4 条未在这批语料命中），**0 条旧 finding 被删除**；
- `algorithm unknown` **409 → 370（-39，-9.5%）**；
- parse coverage 保持 **3,645/3,645 = 100%**；
- 对新增命中按哈希稳定抽取 40 条逐行对照源码，**40/40 是真实 JCA/BC API 构造或调用，抽样未见误报**。

## 语料与方法

语料清单固定在 `benchmarks/corpus/real-java.json`，源码从 Maven Central 固定版本下载并校验 SHA-256，缓存目录不入库：

| 项目 | 版本 | Java 文件 | 划分 | 用途 |
|---|---|---:|---|---|
| Google Tink | 1.15.0 | 681 | development | 真实 AEAD/流式加密/密钥管理 |
| Nimbus JOSE+JWT | 9.40 | 282 | development | JOSE/JWT、AES-CBC、ECDH、证书工具 |
| Apache Shiro crypto-cipher | 2.0.5 | 12 | development | JCA Cipher/KeyGenerator 封装 |
| Bouncy Castle bcprov | 1.80 | 2,625 | heldout | JCA Provider、PQC、对称/公钥引擎 |
| Spring Security Crypto | 6.3.3 | 45 | heldout | 密码编码器、密钥生成 |

扫描入口为 `scripts/benchmark_java_real.py`，直接调用 `engine.run(root, entries, ...)`，不做 Maven/Gradle 构建、不执行目标代码。前后结果分别为：

- 基线：`docs/reports/benchmarks/java-real-baseline.json`
- 常量/类型解析阶段：`docs/reports/benchmarks/java-real-after-constants.json`
- 全优化：`docs/reports/benchmarks/java-real-after.json`

## 消融结果

| 阶段 | findings | algorithm unknown | usage unknown | 说明 |
|---|---:|---:|---:|---|
| 基线（v1.4.6 规则） | 872 | 409 | 345 | 5 项目，0 candidate |
| + 常量传播与类型解析 | 872 | 409 | 345 | **真实语料逐项完全不变** |
| + 高频 JCA/BC 规则 | **1,120** | **370** | **560** | 净增 248，全部 C2 |

常量阶段单独复跑 `java-real-after-constants.json`，四个 unknown 字段（algorithm/usage/provider/operation）数量逐项相同。原因不是实现失效，而是真实项目里的算法参数大多来自方法参数、包装器或 `conscryptProviderOrNull()` 一类方法调用，不是同类 `static final` 字符串；`EngineFactory.CIPHER.getInstance(...)` 这类跨类泛型字段接收者也仍未解析。该优化对合成夹具、同类常量与 wildcard/同名类负例有效，但对这批真实语料的直接 yield 是 0，报告中不把它算作真实项目提升。

## 优化后项目分布

| 项目 | 基线 | 优化后 | 增量 |
|---|---:|---:|---:|
| Tink | 205 | 254 | +49 |
| Nimbus JOSE+JWT | 123 | 155 | +32 |
| Shiro crypto-cipher | 3 | 9 | +6 |
| Bouncy Castle bcprov | 497 | 651 | +154 |
| Spring Security Crypto | 44 | 51 | +7 |
| **合计** | **872** | **1,120** | **+248** |

按库：`java.jca` 849 → 1,074（+225），`java.bouncycastle` 23 → 46（+23）。两个 heldout 项目（bcprov、Spring Security Crypto）合计 +161，占新增的 64.9%，说明增量不是只在 development 项目上过拟合。

## 新增命中的规则来源

| 规则 | 新增命中 |
|---|---:|
| `secret_key_spec.constructor` | 124 |
| `iv_parameter_spec.constructor` | 48 |
| `certificate_factory.get_instance` | 12 |
| `certificate_factory.generate_certificate` | 11 |
| `sm2_engine.constructor` | 11 |
| `pbe_key_spec.constructor` | 8 |
| `cipher_output_stream.constructor` | 6 |
| `cipher_input_stream.constructor` | 5 |
| `key_generator.get_instance` | 4 |
| `key_store.get_instance` | 4 |
| `oaep_encoding.constructor` | 4 |
| `sm2_engine.init` | 2 |
| `sm2_engine.process_block` | 2 |
| `oaep_encoding.process_block` | 2 |
| `x25519_agreement.calculate_agreement` | 2 |
| `key_generator.init` | 1 |
| `key_generator.generate_key` | 1 |
| `key_store.load` | 1 |

`SecretKeySpec` + `IvParameterSpec` 两项占新增的 69.4%，集中在 Tink、Nimbus 与 bcprov 的 JCA 适配层；这不是把依赖或类名当资产，而是命中了真实 `new SecretKeySpec(...)` / `new IvParameterSpec(...)` 构造。

## unknown 变化怎么读

| 字段 | 基线 | 优化后 | 变化 |
|---|---:|---:|---:|
| algorithm | 409 | 370 | -39 |
| usage | 345 | 560 | +215 |
| provider | 86 | 96 | +10 |
| operation | 19 | 21 | +2 |

algorithm 的净减 39 由两部分组成：

- `SecureRandom.nextBytes` 134 条、`generateSeed` 5 条从 `algorithm unknown` 改为 `not_applicable`，合计 **-139**；
- 新增规则带回 **100** 条动态算法参数，净结果 **-39**。

usage 增加 215，是因为新增的密钥规格、IV、PBE、证书工厂与流包装器本身就是“资产已出现、用途尚未归因”的调用；这不是漏检，也不应为了好看强行填 `encrypt`/`decrypt`。provider 增加 10 来自 `KeyStore`/`CertificateFactory`/`KeyGenerator` 的 Provider 参数多为变量；operation 增加 2 来自 `OAEPEncoding.processBlock` 方向未知。保留 unknown 是当前的诚实边界。

## 抽样核验

从 248 条新增命中中按 `(project,path,line,rule_id)` 哈希稳定抽取 40 条，逐行打开源码核对，样本覆盖 5 个项目与主要新增规则。代表性命中包括：

```java
AlgorithmParameterSpec params = new IvParameterSpec(TEST_NONCE);
SecretKeySpec keyspec = new SecretKeySpec(secretKey.getEncoded(), "AES");
mac.init(new SecretKeySpec(new byte[mac.getMacLength()], macAlgorithm));
SecretKey rv = new SecretKey(keyEncBytes, wrappedKeyAlgorithm);
return KeyStore.getInstance(type, providerName);
engine.init(true, new ParametersWithRandom(key, random));
return engine.processBlock(buffer.getBuf(), 0, buffer.size());
CertificateFactory cf = CertificateFactory.getInstance("X.509", "BC");
```

40 条全部为真实 API 构造/调用，未发现项目自定义同名类误报。按 0/40 的抽样结果，95% 置信的误报率上界约为 7.2%；这只是抽样证据，不等于全语料 precision。

## 报告与 UI 兼容回归（同日补充）

真实 Java 报告的四种格式均通过：JSON、HTML、SARIF、CBOM。回归中发现并修复两处报告语义问题：

- Java `Cipher.init` 的 `ENCRYPT_MODE`/`DECRYPT_MODE` 曾以 `mode` 参数导出，CBOM 误判为分组模式并产生 11 条 `unknown_mode`。现改为 `direction`，CBOM 对旧数据 `mode=encrypt/decrypt` 兼容识别；Java 夹具 CBOM 警告 619 → 608，`unknown_mode` 归零。旧扫描的 CBOM 无需重扫；旧扫描的 JSON/HTML 仍保留历史 `mode` 参数，需要重扫后才会刷新为 `direction`。
- `key_generation` 资产原在 CBOM 中为 `primitive=unknown` / `cryptoFunctions=["unknown"]`；现映射为 `primitive=other` / `cryptoFunctions=["keygen"]`。

前端资产页不硬编码 Java 枚举，新增 Java `java.jca` / `key_generation` 行渲染与筛选测试；`vitest` 38 passed，`npm run build` 通过。上述修复不改变 finding 数：真实语料复跑仍为 872 → 1,120（+248），0 删除、0 candidate。

## CBOM algorithmFamily 优化（2026-11-26）

针对 Java 夹具的 19 条 `unmapped_algorithm_family` warning，补齐“有方案证据的 EC/RSA”映射，并把“裸密钥族”从 mapping gap 改为明确的 ambiguous 状态：

- `Signature.getInstance("SHA256withECDSA"/"SHA256withRSA")` 的 `digest` 可证明 ECDSA / RSASSA-PKCS1；
- `Cipher.getInstance("RSA/ECB/OAEP...")` 与 BC `OAEPEncoding` 写入 `padding=oaep`，映射 RSAES-OAEP；
- `RSA/ECB/PKCS1Padding` 在 `mode=ecb` + `padding=pkcs1v15` 时映射 RSAES-PKCS1；
- 裸 `ec`/`rsa` keygen、KeyFactory、无 padding/digest 的配置，以及仅有加密用途但 padding 缺失的旧资产省略 `algorithmFamily`，组件带 `cryptaloom:algorithm_family_status=ambiguous`，导出摘要报 `ambiguous_algorithm_families`，不再伪装成“未登记算法”。

复扫 Java 夹具（`scn_90b2e0377b2a44cc87ddae60`）仍为 128 assets / 128 findings；CBOM warning 608 → **589**，`unmapped_algorithm_family` 19 → **0**，全部 29 个 EC/RSA 资产中 16 个获得标准族、13 个保留为 ambiguous。原 19 条 warning 的收敛为：10 条 `ec` ambiguous、1 条 `ec`→ECDSA、2 条 `rsa` ambiguous、3 条 `rsa`→RSAES-OAEP、3 条 `rsa`→RSASSA-PKCS1；另有 1 条缺 padding 的 RSA 配置从旧的默认 RSAES-PKCS1 改为 ambiguous。旧扫描 `scn_a18...` 使用新适配器导出 589 warnings / 17 ambiguous，无 `unknown_mode`，且缺 padding 的旧 `mode=ecb` 不会被猜成 RSAES-PKCS1。真实 5 项目复跑仍为 **1,120 findings**（confirmed 1,120 / candidate 0 / parse coverage 100%），映射优化未改变检测命中。

## 有效性边界

可以说的：

- 真实 Java 密码项目上 findings 净增 248，旧命中 0 删除，全部 C2 confirmed；
- heldout 项目贡献 161 条，增量不是只在 development 集出现；
- 新增命中抽样 40/40 为真实 API，0 candidate，parse coverage 100%；
- `SecureRandom.nextBytes/generateSeed` 的 algorithm 语义修正减少了 139 条伪 unknown。

不能说的：

- 不能说“Java 扫描准确率整体提升”或“已达到 Python/C 同等覆盖”；
- 不能给出项目级 precision/recall：当前没有逐调用点人工真值，40 条只是抽样；
- 不能把常量传播单独算作真实项目增益：这一批语料上是 0；
- 不能把 `usage unknown` 增加解释成检测退步，它反映新增资产类型尚未做下游上下文归因；
- 不能把 parse coverage 100% 当作召回率。

后续若要收紧结论，最小成本是给 5 个项目补 30–50 个逐调用点真值（正例/负例/边界），再算小样本 precision；更大的收益点仍是 `EngineFactory.CIPHER` 这类跨类接收者解析，以及 `SecretKeySpec` 到 `Cipher`/`Mac` 的用途归因，而不是继续堆同名 API 规则。
