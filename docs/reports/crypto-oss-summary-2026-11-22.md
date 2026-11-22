# 多密码库检测结果汇总（2026-11-22，P0/P1 修复后）

数据来源：9 个固定 commit 的真实 C/C++ 密码/TLS 仓库 v7 复扫。
权威详细报告：[`crypto-oss-remediation-2026-11-22.md`](crypto-oss-remediation-2026-11-22.md)。
证据快照：[`pilots/crypto-oss-20261122/summary.json`](pilots/crypto-oss-20261122/summary.json)。
本文是**一页汇总**，不替代逐条人工审计。

## 1. 一句话结论

P0 库归属已从“裸符号/头文件前缀猜测”收紧为**同库正向证据门**：没有本库公开头文件、本库源码树或有效传递 include 证据的 C/C++ 命中一律 candidate/C1。P1 解析率从 **69.4% 提升到 78.54%**（独立探针 68.9% → **78.19%**），并补齐 Mbed TLS、libsodium、wolfSSL 三个独立 C 规则包。修复后 9,562 个分析文件、10,695 条线索，confirmed 3,413、candidate 7,282。

但要明确：这仍是**头文件级 provenance**，不是声明级 provenance；78.19% 也不是“真实 C/C++ 普遍可用”。9 个基础密码库只能做解析器对抗语料，不能代表后量子/国密迁移的客户现场。

## 2. 总表

| 指标 | 修复前 | v7 修复后 |
|---|---:|---:|
| 扫描分析 / 解析成功 / 失败 | 9,562 / 6,632 / 2,927 | **9,562 / 7,510 / 2,052** |
| 扫描解析率 | 69.4% | **78.54%** |
| 独立探针解析率 | 68.9% | **78.19%** |
| findings | 6,315 | **10,695** |
| confirmed | 2,833 | **3,413** |
| candidate | 3,482 | **7,282** |
| 条件编译放宽恢复文件 | 0 | **1,388** |

| 项目 | 分析 | 解析 | 失败 | 解析率 | findings | confirmed | candidate |
|---|---:|---:|---:|---:|---:|---:|---:|
| OpenSSL | 2,203 | 1,644 | 559 | 74.6% | 2,464 | 908 | 1,556 |
| Tongsuo | 2,188 | 1,635 | 553 | 74.7% | 2,067 | 787 | 1,280 |
| GmSSL | 381 | 354 | 27 | 92.9% | 1,146 | 1,074 | 72 |
| Mbed TLS | 150 | 108 | 42 | 72.0% | 45 | 12 | 33 |
| wolfSSL | 1,619 | 1,110 | 509 | 68.6% | 4,812 | 504 | 4,308 |
| Botan | 1,651 | 1,517 | 134 | 91.9% | 28 | 20 | 8 |
| Crypto++ | 464 | 338 | 126 | 72.8% | 4 | 0 | 4 |
| libsodium | 456 | 397 | 59 | 87.1% | 87 | 84 | 3 |
| OpenSSH portable | 450 | 407 | 43 | 90.4% | 42 | 24 | 18 |
| **合计** | **9,562** | **7,510** | **2,052** | **78.54%** | **10,695** | **3,413** | **7,282** |

## 3. P0：库归属证据门

| 证据 | `semantic_basis` | 状态上限 |
|---|---|---|
| 本库公开头文件 | `attribution:<library>:public_header` | 可 confirmed |
| 有界引号 include 链指向本库公开头 | `attribution:<library>:public_header` | 可 confirmed |
| 本库源码树实现路径 | `attribution:<library>:project_internal_header` | 可 confirmed |
| 其他库头文件 / 无正向证据 | `attribution:<library>:symbol_only` | 强制 candidate/C1 |

覆盖 OpenSSL、GmSSL、Mbed TLS、libsodium、wolfSSL 五个已登记 C 库。传递 include 只向下解析一层、限制在扫描根内、拒绝绝对路径与 `..`，遇到公开密码头即停止，避免把 wolfSSL 的 OpenSSL 兼容分支当作外库证据。

效果：

- libsodium 自有规则 confirmed 从 13 提升到 **84**；`test/default/*.c` 经 `cmptest.h → sodium.h` 获得正向证据。剩余 3 条在 `cmptest.h` 自身，文件有语法错误，保持 candidate。
- Mbed TLS 12 confirmed；33 条 candidate 主要是放宽解析/C1。
- wolfSSL 484 confirmed（含 12 条新增），3,729 条 candidate 多为兼容层或 C1。
- Botan 的 libsodium 兼容 API 仍 5 条 candidate；wolfSSL 的 OpenSSL 兼容层仍 579 条 `library=openssl` candidate；OpenSSH 的 libsodium 符号仍 14 条 candidate。
- 旧规则 confirmed 仍为 **2,833**，没有把历史误报重新升级。

## 4. P1：解析与规则包

**解析**：常规解析报错时屏蔽 `#if/#ifdef/#ifndef/#elif/#else/#endif` 行后重解析，只在错误数严格减少时采用；1,388 个文件恢复。`#if 0` 仍丢弃，恢复解析命中强制 candidate/C1。

**规则**：新增 `crypto.api.c.mbedtls`（7 条 / 20 符号）、`crypto.api.c.libsodium`（8 / 18）、`crypto.api.c.wolfssl`（8 / 28），共 23 条 / 66 符号、9 个新夹具。全库 **10 包 / 138 条 = 103 检测 + 24 算法 + 11 库、257 个符号**，C 检测包 5 个。

## 5. 剩余边界

| 扩展名 | 文件 | 失败 | 失败率 |
|---|---:|---:|---:|
| `.c` | 5,053 | 1,407 | 27.8% |
| `.h` | 3,122 | 532 | 17.0% |
| `.cpp` | 1,246 | 121 | 9.7% |
| `.cc` | 24 | 0 | 0.0% |

- 仍有 2,060 个探针文件失败；`other` 1,549、`leading_macro_call` 348、`preprocessor` 161。
- 头文件证据只证明“声明可能来自该库”，不解析函数声明签名、不读 `compile_commands.json`、不证明链接实现。
- 宏别名、函数指针、接收者类型、跨文件声明仍会漏报或误归因。
- 10,695 条是静态线索，不是密码使用完整清单，也不是漏洞数。

## 6. 能声明 / 不能声明

**可以声明：**

- 9 个真实密码/TLS 仓库上，解析率 78.54%，独立探针 78.19%；条件编译恢复解析贡献 1,388 个文件。
- 五个已登记 C 库的 confirmed 都要求同库正向头文件或源码树证据；`symbol_only` 不再 confirmed。
- 三个独立库规则包已接入并通过夹具；新包 confirmed 580 条。

**不可以声明：**

- “库归属已做到声明级 provenance”；目前只到头文件级。
- “真实 C/C++ 项目普遍可用”；`.c` 仍有 27.8% 失败。
- “confirmed 就是漏洞”或“10,695 条就是全部密码使用”。
- “基础密码库矩阵完成了 PQC/国密迁移验收”；它只是解析器/归属对抗语料，下一步必须测密码学应用项目。

## 7. 复现

```powershell
.\.venv\Scripts\python.exe scripts\benchmark_crypto_oss.py --skip-clone --reuse-data --output build\crypto-oss-matrix-v7.json
.\.venv\Scripts\python.exe scripts\summarize_crypto_oss.py build\crypto-oss-matrix-v7.json
```

验证：全量 pytest **1,926 passed / 2 skipped**，ruff/mypy 通过；CI run `44994697752`（commit `eb49e7e`）成功。详细提交序列见 remediation 报告 §10。
