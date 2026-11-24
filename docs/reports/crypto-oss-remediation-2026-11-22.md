# P0/P1 修复复扫：库归属证据门、条件编译恢复与独立库规则包

> 本文合并原「一页汇总」报告，作为本轮 P0/P1 修复的唯一入口；修复前的 69.4% 基线见
> [`crypto-oss-matrix-2026-11-22.md`](crypto-oss-matrix-2026-11-22.md)。证据快照：[`pilots/crypto-oss-20261122/summary.json`](pilots/crypto-oss-20261122/summary.json)。

日期：2026-11-22
测试对象：CryptaLoom `1.0.0` 工作区；9 个真实密码/TLS 仓库，固定 commit。
矩阵：`build/crypto-oss-matrix-v7.json`。

## 0. 一页结论

P0 库归属已从“裸符号/头文件前缀猜测”收紧为**同库正向证据门**：没有本库公开头文件、本库源码树或有效传递 include 证据的 C/C++ 命中一律 candidate/C1。P1 解析率从 **69.4% 提升到 78.54%**（独立探针 68.9% → **78.19%**），并补齐 Mbed TLS、libsodium、wolfSSL 三个独立 C 规则包。修复后 9,562 个分析文件、10,695 条线索，confirmed 3,413、candidate 7,282；新增 confirmed 580 条全部来自三个新包。

**可以声明：** 9 个真实密码/TLS 仓库上，解析率 78.54%，独立探针 78.19%；条件编译恢复解析贡献 1,388 个文件；五个已登记 C 库的 confirmed 都要求同库正向头文件或源码树证据。

**不可以声明：** 库归属已做到声明级 provenance；真实 C/C++ 项目普遍可用（`.c` 仍有 27.8% 失败）；confirmed 就是漏洞；10,695 条就是全部密码使用；基础密码库矩阵完成了 PQC/国密迁移验收。它只是解析器/归属对抗语料，下一步必须测密码学应用项目。

## 1. 结果摘要

| 指标 | 修复前 | v7 修复后 | 变化 |
|---|---:|---:|---:|
| 扫描分析文件 | 9,562 | 9,562 | — |
| 扫描解析成功 | 6,632（69.4%） | **7,510（78.54%）** | **+9.1 pp** |
| 扫描解析失败 | 2,927 | **2,052** | **−875** |
| 独立探针解析率 | 68.9% | **78.19%** | **+9.3 pp** |
| 独立探针失败 | 2,938 / 9,445 | **2,060 / 9,445** | **−878** |
| findings | 6,315 | **10,695** | **+4,380** |
| confirmed_static | 2,833 | **3,413** | **+580** |
| candidate | 3,482 | **7,282** | **+3,800** |
| 条件编译放宽恢复文件 | 0 | **1,388** | 新增 |

新增的 confirmed 全部来自三个新规则包：libsodium 84、Mbed TLS 12、wolfSSL 484，合计 **580**。旧规则的 confirmed 仍为 **2,833**，没有把旧误报重新升级为 confirmed。

## 2. 九个仓库总表（v7）

| 项目 | 类型 | 分析 | 解析 | 失败 | 解析率 | findings | confirmed | candidate | 放宽文件 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| OpenSSL | OpenSSL 系 | 2,203 | 1,644 | 559 | 74.6% | 2,464 | 908 | 1,556 | 297 |
| Tongsuo | OpenSSL 兼容/国密 | 2,188 | 1,635 | 553 | 74.7% | 2,067 | 787 | 1,280 | 372 |
| GmSSL | 国密独立实现 | 381 | 354 | 27 | 92.9% | 1,146 | 1,074 | 72 | 88 |
| Mbed TLS | 独立 C 密码库 | 150 | 108 | 42 | 72.0% | 45 | 12 | 33 | 46 |
| wolfSSL | 独立 C 密码库 | 1,619 | 1,110 | 509 | 68.6% | 4,812 | 504 | 4,308 | 383 |
| Botan | 独立 C++ 密码库 | 1,651 | 1,517 | 134 | 91.9% | 28 | 20 | 8 | 39 |
| Crypto++ | 独立 C++ 密码库 | 464 | 338 | 126 | 72.8% | 4 | 0 | 4 | 41 |
| libsodium | 独立 C 密码库 | 456 | 397 | 59 | 87.1% | 87 | 84 | 3 | 87 |
| OpenSSH portable | OpenSSL 消费方 | 450 | 407 | 43 | 90.4% | 42 | 24 | 18 | 35 |
| **合计** | **9 仓库** | **9,562** | **7,510** | **2,052** | **78.54%** | **10,695** | **3,413** | **7,282** | **1,388** |

独立探针口径：9,445 个源文件，失败 **2,060**，解析率 **78.19%**。探针与扫描口径只差 0.35 pp，说明剩余失败主要在语法覆盖，不在扫描器漏文件。

## 3. P0：库归属从裸符号改为正向证据门

### 3.1 规则

对全部已登记 C/C++ 密码库（`openssl`、`gmssl`、`mbedtls`、`libsodium`、`wolfssl`）统一应用同一套证据门：

| 证据 | `semantic_basis` | 结果 |
|---|---|---|
| 本库公开头文件前缀 | `attribution:<library>:public_header` | 可按规则上限 confirmed |
| 有界引号 include 链最终指向本库公开头文件 | `attribution:<library>:public_header` | 同上 |
| 本库源码树路径 | `attribution:<library>:project_internal_header` | 同上 |
| 其他密码库头文件，或没有任何正向证据 | `attribution:<library>:symbol_only` | 强制 candidate/C1 |

公开头文件前缀是 `openssl/`、`gmssl/`、`mbedtls/`、`sodium`、`wolfssl/`、`wolfcrypt/`；本库源码树路径只认实现目录（OpenSSL `crypto/`、`ssl/`、`providers/`，libsodium `src/libsodium/`，Mbed TLS `library/`、`tf-psa-crypto/`，wolfSSL `wolfcrypt/src/`、`wolfssl/src/`），不把泛化 `test/`、`src/` 当作任意项目的本库证据。

有界 include 解析只跟随引号 include 一层，限制在扫描根内，拒绝绝对路径与 `..`；遇到公开密码头本身即停止展开，避免把 `wolfssl/ssl.h` 的 `WOLFSSL_OPENSSL_EXTRA` 兼容分支误当成“该文件也依赖 OpenSSL”。这让 libsodium 测试的 `cmptest.h → sodium.h` 成为正向证据，同时不污染 wolfSSL 自身文件。

### 3.2 效果

| 项目 / 库 | 修复前 confirmed | v7 confirmed | 说明 |
|---|---:|---:|---|
| libsodium 自有规则 | 13 | **84** | `test/default/*.c` 通过 `cmptest.h` 传递包含公开头；剩余 3 条在 `cmptest.h` 自身，文件有语法错误，保持 candidate |
| Mbed TLS 自有规则 | 12 | **12** | `programs/fuzz`、`programs/ssl` 多数已有 `mbedtls/` 公开头；33 条 candidate 主要因放宽解析/C1 |
| wolfSSL 自有规则 | 472 | **484** | 含 `mqx`、`tests/unit-mcdc` 等 12 条新增正向证据；其余 3,729 条 candidate 多为兼容层或 C1 |
| Botan 的 libsodium 兼容 API | 5 candidate | **5 candidate** | 只有 `botan/types.h`，没有 `sodium` 公开头，仍不确认 |
| wolfSSL 的 OpenSSL 兼容层 | 579 candidate | **579 candidate** | 仍是 `library=openssl` candidate，不冒充 OpenSSL confirmed |
| OpenSSH 的 libsodium 符号 | 14 candidate | **14 candidate** | 消费方项目没有 libsodium 声明来源 |

这不是完整的声明级 provenance：仍不解析头文件函数声明签名、不读 `compile_commands.json`、不证明链接实现。它解决的是“只凭同名符号就确认某个库”的误报路径；候选状态的命中必须人工或后续编译信息才能升级。

## 4. P1：条件编译恢复解析

常规解析有 ERROR/missing 时，检测器把 `#if`、`#ifdef`、`#ifndef`、`#elif`、`#else`、`#endif` 行替换为等长空格后重解析一次。替换保留行号与列号，两个分支的调用都进入 AST：

- 只在错误数严格减少时采用恢复树，不会用更差的树替换原始结果；
- `#if 0` 仍按三值常量求值丢弃，不会因屏蔽指令而复活；
- 恢复解析的每个 hit 带 `preprocessor_relaxed=true`，引擎强制 `candidate`/C1，并写明“无法确认该分支会被编译”；
- 1,388 个文件走该路径，是解析率提升的主要来源之一。

## 5. P1：三个独立 C 密码库规则包

| 规则包 | 规则 | 符号 | 覆盖 |
|---|---:|---:|---|
| `crypto.api.c.mbedtls` | 7 | 20 | SHA-256/512、AES-GCM 加/解、ECDSA 签名、TLS 配置、CTR-DRBG |
| `crypto.api.c.libsodium` | 8 | 18 | ChaCha20-Poly1305、XChaCha20-Poly1305、Ed25519 签/验、Argon2id、`sodium_init` |
| `crypto.api.c.wolfssl` | 8 | 28 | TLS 上下文/握手/记录 IO、SHA-256、AES-GCM 加/解、Ed25519 签/验 |

每个包都有 positive/negative/boundary 三组 C 夹具，共 9 个新文件；C 夹具总数 34。全库规则统计为 **10 包 / 138 条 = 103 检测 + 24 算法 + 11 库、257 个检测符号**。

## 6. 剩余失败与边界

按扩展名：

| 扩展名 | 文件 | 失败 | 失败率 |
|---|---:|---:|---:|
| `.c` | 5,053 | 1,407 | 27.8% |
| `.h` | 3,122 | 532 | 17.0% |
| `.cpp` | 1,246 | 121 | 9.7% |
| `.cc` | 24 | 0 | 0.0% |

首错类别：`other` 1,549、`leading_macro_call` 348、`preprocessor` 161、显式 operator 调用/声明各 1。高频首错 token：`static` 347、`}` 125、`/*` 88、`#ifdef` 72、`int` 56。

这些数字说明：

- 78.19% 不是“真实 C/C++ 普遍可用”；仍有 2,060 个探针文件失败，`.c` 失败率 27.8%。
- 条件编译放宽只解决“语法可读”，不解决“分支是否参与编译”；所有此类命中都是 candidate。
- 宏别名、函数指针、类型依赖的接收者、跨文件声明签名仍可能漏报或误归因。
- 10,695 条是当前规则和语法覆盖下的静态线索，不是密码使用完整清单，也不是漏洞数。

## 7. 产品定位

这 9 个仓库主要是密码学基础库，只能作为解析器和库归属的对抗语料，**不能代表后量子/国密迁移的客户现场**。真正的迁移验收对象应是密码学应用项目：业务代码、TLS 配置、证书链、依赖清单、SDK/CLI 与政企应用。本轮修复的是扫描能力，不等于完成应用项目迁移验收。

## 8. 复现

```powershell
.\.venv\Scripts\python.exe scripts\benchmark_crypto_oss.py --skip-clone --reuse-data --output build\crypto-oss-matrix-v7.json
.\.venv\Scripts\python.exe scripts\summarize_crypto_oss.py build\crypto-oss-matrix-v7.json
```

## 9. v7 扫描 ID

| 仓库 | scan_id |
|---|---|
| OpenSSL | `scn_bcf2128347674e5390a683cb` |
| Tongsuo | `scn_aae3e02856944a6091420f87` |
| GmSSL | `scn_20e39ee5dee4419ab1370043` |
| Mbed TLS | `scn_4793946f0f8f497a89949289` |
| wolfSSL | `scn_f824a5c4d9614ad8ad694f06` |
| Botan | `scn_f38d8a06c230409292598d97` |
| Crypto++ | `scn_fffb8ed7c947422b885b7d10` |
| libsodium | `scn_eefa0406dd9f4dc1ac86a7d5` |
| OpenSSH portable | `scn_800b1502bdf041c19fe5cfc3` |

## 10. 验证与提交

- 全量 pytest：**1,926 passed / 2 skipped**；`ruff check`、`ruff format --check`、`mypy` 全部通过。
- 代码提交：`bcb7b11`（P0/P1 主修复）、`8e711e2`（`crypto.libraries` 升至 1.2.0）、`e1ae2d8`（传递 include 集成测试与 v7 证据）、`eb49e7e`（报告索引）。
- 远端 CI：run `44994697752`（commit `eb49e7e`）成功；中间 run `44993934744`（`8e711e2`）成功。
- v7 矩阵是最终交付数据；`v6`/`v5`/`v4` 是调试中间版本，不用于验收。
