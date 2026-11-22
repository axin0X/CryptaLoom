# 真实密码 / TLS 项目矩阵测试（9 仓库）

> **基线报告，已被同日晚些时候的 P0/P1 修复复扫取代。** 本文第 1–4 节保留修复前
> 69.4% 数据用于对照；修复后 78.54% 的权威结果、证据门与剩余边界见
> [`crypto-oss-remediation-2026-11-22.md`](crypto-oss-remediation-2026-11-22.md)
> 与 [`crypto-oss-summary-2026-11-22.md`](crypto-oss-summary-2026-11-22.md)。
> 新证据快照为 `pilots/crypto-oss-20261122/summary.json`（v7）。

日期：2026-11-22
测试对象：CryptaLoom `1.0.0` 工作区；9 个真实密码/TLS 仓库，固定 commit 浅克隆。
性质：**真实仓库压力测试、解析器覆盖率测量与库归属误报修复验证**。本文的命中数是静态线索，不是漏洞数、运行时行为或合规结论；解析成功也不等于语义正确。

## 1. 结论

本轮把上一阶段只基于 Poco 1.15.4 的结论扩展到 9 个异构项目，覆盖 OpenSSL 系、国密分支、独立 C/C++ 密码库和 OpenSSL 消费方：

| 类别 | 仓库 |
|---|---|
| OpenSSL 系 | OpenSSL、Tongsuo |
| 国密 | GmSSL |
| 独立 C/C++ 密码库 | Mbed TLS、wolfSSL、Botan、Crypto++、libsodium |
| OpenSSL 消费方 | OpenSSH portable |

结果如下：

| 指标 | 结果 |
|---|---:|
| 仓库 | 9 |
| C/C++ 源文件 | 9,445 |
| 源码字节 | 227,436,141 |
| 扫描分析文件 | 9,562 |
| 扫描解析成功 | 6,632（**69.4%**） |
| 扫描解析失败 | 2,927（30.6%） |
| 独立探针文件 | 9,445 |
| 独立探针失败 | 2,938（**31.1%**） |
| 独立探针解析率 | **68.9%** |
| findings | 6,315 |
| confirmed_static | 2,833 |
| candidate | 3,482 |

最重要的结论有三条：

1. **真实 C/C++ 项目的解析率不是 Poco 的 94.4%。** 9 仓库整体探针解析率为 68.9%，`.c` 失败率 34.9%、`.h` 32.8%、`.cpp` 12.0%。不能把 Poco 单项目结果外推成“真实 C/C++ 普遍可用”。
2. **解析器归一化确实有效，但只能解决一部分问题。** 整体探针从约 61.0% 提升到 68.9%；Crypto++ 从 16.2% 提升到 70.7%，Botan 从 75.2% 提升到 90.2%，OpenSSL 61.3%→65.8%，Tongsuo 57.7%→62.7%，wolfSSL 55.1%→57.1%。GmSSL、libsodium、Mbed TLS、OpenSSH 基本不变。
3. **比解析率更关键的是库归属。** 按裸调用名匹配会把独立密码库的同名 API 误归因为 OpenSSL。定向核验后，**106 条原 `confirmed_static` 被降级为 candidate**：Botan 3 条、Crypto++ 4 条、wolfSSL 99 条；修复后，Botan/Crypto++/wolfSSL 中不再有 C/C++ 的 `library=openssl` confirmed 命中。三条 OpenSSL 仓库内部的 `ssl/tls_depr.c` HMAC 调用因 `ssl_local.h` 本地证据保留。

因此基线时可以声明：**在 9 个真实仓库上，扫描链路可运行，解析率 68.9%，跨库同名误归因已从 confirmed 降为 candidate。** 不能声明：所有真实 C/C++ 项目解析可用、6,315 条命中都是真实密码使用、规则覆盖所有密码库。

## 2. 测试对象与方法

所有仓库浅克隆到 `release-test/crypto-oss/<key>`，每仓库独立 SQLite 数据目录 `release-test/crypto-oss-data/<key>`，使用 `--workers 0` 扫描。commit 与 project/scan ID 如下：

| 项目 | commit | scan_id |
|---|---|---|
| OpenSSL | `9e9aae5e` | `scn_44e4db3b46b94d85b995c214` |
| Tongsuo | `ddf053ed` | `scn_2b9171cc22e74e3d85809010` |
| GmSSL | `24ae482701a7b124826c382fffc55c19f76d475d` | `scn_6d569c6eb7124249bd8c5386` |
| Mbed TLS | `0e2cc5fd` | `scn_729f56c8ba794aac9a2aa053` |
| wolfSSL | `206e9a5b` | `scn_8d104b83b58c448db050b157` |
| Botan | `2cb8de49` | `scn_96dd7f5419a44e5c8b97fcf9` |
| Crypto++ | `5873a73a` | `scn_d74839cb795f42a38d28a60e` |
| libsodium | `7614ada6` | `scn_2924c02b0a114248aa9ead70` |
| OpenSSH portable | `fa4b2a82` | `scn_39cdce45bab34bfa88587bb3` |

完整 commit、project_id、扫描摘要、findings 分布、解析失败分类和样本在
[`pilots/crypto-oss-20261122/summary.json`](pilots/crypto-oss-20261122/summary.json)。

## 3. 解析覆盖率

“扫描分析”包含扫描器实际送入解析的 C/C++ 文件；“独立探针”直接遍历仓库源文件，走同一套生产归一化路径，用来排除扫描器跳过、扩展名过滤等干扰。

| 项目 | 分析 | 解析成功 | 失败 | 解析率 | 探针失败/探针文件 |
|---|---:|---:|---:|---:|---:|
| Botan | 1,651 | 1,489 | 162 | 90.2% | 162 / 1,580 |
| Crypto++ | 464 | 328 | 136 | 70.7% | 136 / 464 |
| GmSSL | 381 | 273 | 108 | 71.7% | 107 / 381 |
| libsodium | 456 | 325 | 131 | 71.3% | 131 / 456 |
| Mbed TLS | 150 | 88 | 62 | 58.7% | 62 / 132 |
| OpenSSH portable | 450 | 383 | 67 | 85.1% | 66 / 450 |
| OpenSSL | 2,203 | 1,450 | 752 | 65.8% | 753 / 2,192 |
| Tongsuo | 2,188 | 1,371 | 816 | 62.7% | 817 / 2,181 |
| wolfSSL | 1,619 | 925 | 693 | 57.1% | 704 / 1,609 |

第二列到第五列是扫描口径；最后一列是独立探针。两者接近，说明扫描器的文件过滤不是主要偏差来源。

### 3.1 解析器改了什么

第二批归一化只改“解析视图”，原始 excerpt 和行号保持不变；不做通用宏展开，也不改变文本证据。新增覆盖：

- Crypto++：`NAMESPACE_BEGIN/END`、`USING_NAMESPACE`、`CRYPTOPP_DLL`、`CRYPTOPP_ALIGN_DATA`、`CRYPTOPP_DEFINE_NAME_STRING`
- Botan：`BOTAN_PUBLIC_API`、`BOTAN_FFI_EXPORT`、`BOTAN_FORCE_INLINE`、`BOTAN_FUTURE_EXPLICIT`、`BOTAN_FN_ISA_*`、`BOTAN_EARLY_INIT`、`BOTAN_INTERNAL_HEADER`
- OpenSSL：`__owur`、`ossl_unused`、`OSSL_DEPRECATEDIN_*`、`OSSL_FIPS_IND_DECLARE`
- wolfSSL：`WOLFSSL_LOCAL`、`XALIGNED`、`WOLF_ENUM_DUMMY_LAST_ELEMENT`
- 通用：`NON_EMPTY_TRANSLATION_UNIT`、命名空间调用宏、函数式导出/属性宏、声明限定符、对齐宏、小写声明标记

### 3.2 提升幅度

| 项目 | 初始解析 | 最终解析 | 初始率 | 最终率 |
|---|---:|---:|---:|---:|
| Crypto++ | 75 / 464 | 328 / 464 | 16.2% | **70.7%** |
| Botan | 1,241 / 1,651 | 1,489 / 1,651 | 75.2% | **90.2%** |
| OpenSSL | 1,350 / 2,203 | 1,450 / 2,203 | 61.3% | **65.8%** |
| Tongsuo | 1,262 / 2,188 | 1,371 / 2,188 | 57.7% | **62.7%** |
| wolfSSL | 892 / 1,619 | 925 / 1,619 | 55.1% | **57.1%** |
| 整体探针 | — | 6,507 / 9,445 | ≈61.0% | **68.9%** |

GmSSL、libsodium、Mbed TLS、OpenSSH 的解析率基本不变，分别约 71.7%、71.3%、58.7%、85.1%。

## 4. 剩余解析失败

按扩展名汇总独立探针：

| 扩展名 | 文件 | 失败 | 失败率 |
|---|---:|---:|---:|
| `.c` | 5,053 | 1,763 | 34.9% |
| `.h` | 3,122 | 1,025 | 32.8% |
| `.cpp` | 1,246 | 150 | 12.0% |
| `.cc` | 24 | 0 | 0.0% |

按首错类别：

| 类别 | 数量 |
|---|---:|
| `other` | 1,611 |
| `preprocessor` | 1,006 |
| `leading_macro_call` | 319 |
| `explicit_operator_call` | 1 |
| `operator_declaration` | 1 |

高频首错 token：

| token | 次数 |
|---|---:|
| `#ifdef` | 529 |
| `static` | 328 |
| `#ifndef` | 202 |
| `}` | 180 |
| `/*` | 160 |
| `#` | 128 |
| `#if` | 88 |
| `else` | 75 |
| `int` | 53 |
| `const` | 45 |
| `return` | 44 |
| `if` | 39 |
| `class` | 33 |
| `namespace` | 32 |
| `typedef` | 31 |
| `void` | 30 |
| `struct` | 25 |
| `#define` | 23 |
| `OPT_TEST_DECLARE_USAGE("certfile` | 20 |
| `*/` | 19 |

解释边界：

- 预处理器相关首错（`#ifdef`/`#ifndef`/`#if`/`#`/`#define`/`#else`）合计约 960 次，和 `preprocessor` 类别 1,006 基本对应。当前只做有限的 `#if 0` 处理，不求解通用条件，也不建立真实 include/宏展开图。
- `other` 1,611 是当前六类归因未覆盖的 tree-sitter ERROR/missing；其中包含条件编译分支、汇编、复杂声明和宏生成声明，不能简单归为“语法太难”。
- `.cpp` 失败率 12.0%，显著低于 `.c`/`.h`，说明现代 C++ 的命名空间/模板归一化有效；但 C 头文件和条件编译仍是主要短板。
- 这些失败会计入扫描 `partial`，不会把文件当作解析成功，也不会把文本命中升级为 confirmed；这是当前可信度策略的一部分。

## 5. 命中与库归属正确性

### 5.1 原归因结果

最终 6,315 条 findings：

| 项目 | findings | confirmed | candidate |
|---|---:|---:|---:|
| Botan | 23 | 20 | 3 |
| Crypto++ | 4 | 0 | 4 |
| GmSSL | 1,146 | 1,074 | 72 |
| libsodium | 0 | 0 | 0 |
| Mbed TLS | 0 | 0 | 0 |
| OpenSSH portable | 28 | 24 | 4 |
| OpenSSL | 2,456 | 908 | 1,548 |
| Tongsuo | 2,059 | 787 | 1,272 |
| wolfSSL | 599 | 20 | 579 |

库分布：`openssl` 5,127、`gmssl` 1,146、`hashlib` 27、`cryptography` 9、`os` 4、`ssl` 2。

这里的 `confirmed_static` 只表示“在可解析调用点、规则允许 C2、文件无语法错误”，不证明符号来自 OpenSSL，也不证明运行时执行。

### 5.2 已确认的跨库同名误报

定向核验发现，独立密码库中的同名 API 被错误归因为 OpenSSL：

| 项目 | 位置/符号 | 原结果 | 证据 |
|---|---|---|---|
| Botan | `src/lib/tls/tls13/tls_cipher_state.cpp:365/379/394`，`HMAC` | 3 条 OpenSSL MAC confirmed | 文件 include 全部是 `botan/...`，含 `botan/internal/hmac.h` |
| Crypto++ | `drbg.h:603/625/646/661`，`HMAC_Update` | 4 条 OpenSSL MAC confirmed | 只 include 本地 `"cryptlib.h"`、`"secblock.h"`、`"hmac.h"`、`"sha.h"`，没有 `openssl/` |
| wolfSSL | OpenSSL 兼容层 | 99 条 C/C++ OpenSSL confirmed | 文件 include `wolfssl/...`，调用走 wolfSSL 实现 |

wolfSSL 的 99 条包括 36 条 HMAC 家族（`HMAC_Update` 23、`HMAC` 9、`HMAC_Init_ex` 4）和 63 条 EVP/SSL/RAND 等；它们不是“没有密码调用”，而是**库归属错误**。

根因链：

1. `_symbol_index` 只按函数名匹配；
2. `include_hints` 只写入 limitation，不参与确认/降级；
3. 没有类型解析或声明来源校验；
4. `parse_ok=true` 只表示所选语法树无 ERROR/missing，不证明符号来自 OpenSSL。

### 5.3 修复策略

在 `src/cryptaloom/detection/engine.py` 新增 `_library_conflict()`：

- 对 `library=openssl` 的规则，若 `include_hints` 以 `botan/`、`wolfssl/`、`mbedtls/`、`gmssl/`、`cryptopp/`、`nettle/`、`sodium`、`libressl/`、`boring` 开头，判定外部密码库冲突；
- 对 `HMAC`、`HMAC_Init_ex`、`HMAC_Update`、`HMAC_Final` 四个高度通用的 OpenSSL 符号，若文件没有 `openssl/` 头文件，也判定同名冲突；
- 若文件包含 OpenSSL 内部 `ssl_local.h`，视为本地 OpenSSL 证据，不降级；
- 冲突命中保留，降级为 `candidate`/C1，并追加“头文件指向其他密码库”或“符号与独立密码库的类/方法同名”的 limitation；
- 不改原始 excerpt 和行号，不直接丢弃线索。

### 5.4 修复效果

| 项目 | 修复前 confirmed | 修复后 confirmed | 撤销的 confirmed |
|---|---:|---:|---:|
| Botan | 23 | 20 | 3 |
| Crypto++ | 4 | 0 | 4 |
| wolfSSL | 119 | 20 | 99 |
| OpenSSL | 908 | 908 | 0 |
| Tongsuo | 787 | 787 | 0 |
| OpenSSH portable | 24 | 24 | 0 |
| GmSSL | 1,074 | 1,074 | 0 |
| **合计** | **2,939** | **2,833** | **106** |

修复后：

- Botan 的 3 条 C HMAC 是 candidate，20 条 confirmed 全部是 Python `hashlib`；
- Crypto++ 的 4 条全部是 candidate；
- wolfSSL 的 599 条 OpenSSL 规则命中中，579 条是 C candidate，20 条 confirmed 是 Python `hashlib`，**C/C++ 的 OpenSSL confirmed 为 0**；
- OpenSSL/Tongsuo/OpenSSH 的 confirmed 保持不变；OpenSSL `ssl/tls_depr.c` 的 3 条 `HMAC_Init_ex`/`HMAC_Update`/`HMAC_Final` 通过 `ssl_local.h` 本地证据保留。

这不是“消灭误报”，而是把没有库归属证据的 confirmed 降级为可人工复核的候选线索。对于安全工具，这比继续声称“已确认 OpenSSL 调用”更诚实。

## 6. 覆盖缺口与设计边界

- 基线时规则仍是 7 个规则包、112 条规则、191 个 symbols；C/C++ 扫描实际加载/评估约 80 条。Java/Go/Rust/JS/TS 只发现、不分析。
- 基线时 Mbed TLS 和 libsodium 的 0 命中不是解析问题，而是规则只覆盖 OpenSSL/GmSSL 符号；这属于**规则覆盖缺口**，不代表“没有密码调用”。该缺口已在 2026-11-22 的修复中补上。
- 只做声明/属性/命名空间归一化，不做通用宏展开：`#define SIGN sm2_sign` 后的 `SIGN()` 仍漏报。
- 没有类型解析：`p->sign()` 仍不能判断接收者类型，因此不能解决所有同名方法误报。
- 库归属冲突目前只识别 9 个外部前缀和 4 个歧义 OpenSSL 符号；其他同名符号仍可能漏网。
- 9 仓库矩阵尚未纳入固定 CI；当前固定回归仍只有 Poco，全量重跑成本明显更高。

## 7. 复现

```powershell
.\.venv\Scripts\python.exe scripts\benchmark_crypto_oss.py --skip-clone --output build\crypto-oss-matrix.json
.\.venv\Scripts\python.exe scripts\summarize_crypto_oss.py
```

仓库需要先浅克隆到 `release-test/crypto-oss/<key>`；没有本地仓库时去掉 `--skip-clone`。证据摘要已固化到
[`pilots/crypto-oss-20261122/summary.json`](pilots/crypto-oss-20261122/summary.json)。

## 8. 结论与下一步

本轮证明了两件事，也暴露了一个比覆盖率更重要的产品问题：

- 解析器对 Crypto++/Botan 的声明宏修复有效，整体真实 C/C++ 解析率从约 61.0% 提升到 68.9%；
- 基于裸符号名的库归属不可靠，106 条 confirmed 已被纠正为 candidate，独立库的 OpenSSL confirmed 已清零。

下一步优先级建议：

1. **先做 include/声明 provenance**：至少把直接 `openssl/` 头文件、外部密码库前缀和本地 `ssl_local.h` 纳入规则证据；再往上是 compile_commands/头文件依赖图。
2. **再做条件编译预处理**：针对 `#ifdef`/`#ifndef` 做保守分支保留与注释化，不追求完整 C 预处理器。
3. **补独立库规则包**：Mbed TLS、libsodium 先建最小 API 规则，避免 0 命中被误读为“无密码使用”。（2026-11-22 已新增 Mbed TLS / libsodium / wolfSSL 三个包，见 remediation 报告。）
4. **扩大固定回归**：Poco + OpenSSL + 一个独立 C++ 库 + 一个独立 C 库，按周/月跑，而不是把 9 仓库全量塞进每次 CI。
