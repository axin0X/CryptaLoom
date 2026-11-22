# 真实开源试点：latchset/jwcrypto 1.6.1

日期：2026-11-22
工具版本：CryptaLoom 1.0.0（schema v8，规则包见下表）
性质：只读静态扫描；没有执行项目代码、测试或构建脚本。

## 1. 对象与获取方式

| 项 | 值 |
|---|---|
| 项目 | [latchset/jwcrypto](https://github.com/latchset/jwcrypto) |
| 版本 | 1.6.1（`jwcrypto/version.py`） |
| 提交 | `f957dd83bd9847476a237d8f0397c14cc41fbc44` |
| 提交日期 | 2025-11-03 |
| 许可证 | LGPL-3.0-or-later |
| 获取 | `git clone --depth 1 https://github.com/latchset/jwcrypto.git` |
| 扫描路径 | 克隆根目录 |
| 规则包 | 扫描时版本：`crypto.algorithms 1.2.0`、`crypto.api.c.gmssl 1.2.0`、`crypto.api.c.openssl 1.1.0`、`crypto.api.python.cryptography 1.1.0`、`crypto.api.python.pycryptodome 1.0.0`、`crypto.api.python.stdlib 1.0.0`、`crypto.libraries 1.1.0`；扫描时内置 10 包 / 138 条，v1.1.7 当前为 10 包 / 143 条 |

选择理由：这是一个使用 `cryptography` 实现 JOSE 标准的真实 Python 库，代码量适中，包含签名、验签、公钥加密、KDF、随机数和对称加密入口，适合检验误报/漏报边界，不需要执行不可信代码。

## 2. 扫描范围

| 指标 | 值 |
|---|---|
| 状态 | `completed` |
| 扫描文件 | 18 |
| 进入解析 | 12（全部成功） |
| 扫描字节 | 448,984 |
| 排除目录 | `.git` |
| ignored 文件 | 19（按项目 `.gitignore`/规则） |
| 跳过/解析失败 | 0 |
| 警告 | `setup.py` 不解析，因为执行它会运行项目代码；依赖应声明在数据型清单中 |
| 图 | 78 节点 / 228 边，未截断 |
| 规则 | 扫描时 39 条适用规则被求值，规则库共 80 条；v1.1.7 当前内置规则库为 143 条（扫描时为 138 条） |

扫描没有把 `setup.py` 的 `install_requires` 当作证据，这是有意为之：CryptaLoom 不执行 setup.py。未解析的依赖声明不计入“已使用”，也不伪造依赖图。

## 3. 发现分布

共 **45 条静态命中 / 45 个去重资产**。命中是调用点，不是 45 个漏洞、风险或合规问题。

| 规则 | 命中 |
|---|---|
| `crypto.api.python.cryptography.hash_sha256` | 14 |
| `crypto.api.python.cryptography.hash_sha384` | 9 |
| `crypto.api.python.cryptography.cipher` | 6 |
| `crypto.api.python.cryptography.padding_pkcs1v15` | 4 |
| `crypto.api.python.cryptography.padding_pss` | 3 |
| `crypto.api.python.cryptography.padding_oaep` | 2 |
| `crypto.api.python.cryptography.ecdsa` | 2 |
| `crypto.api.python.cryptography.rsa_keygen` | 2 |
| `crypto.api.python.random.source` | 2 |
| `crypto.api.python.cryptography.ecdh` | 1 |

用途分布：message_digest 23、unknown 12、digital_signature 5、random 2、public_key_encryption 2、key_exchange 1。算法标签：sha256 14、rsa 11、sha384 9、unknown 6、ec 3、not_applicable 2。

`unknown` 保留为 unknown，没有因为文件叫 `jwa.py` 或变量名像密钥就推断用途。

## 4. PQC 评估

上下文：数据保密 10 年、迁移 3 年、部署协议 TLS 1.3；`migration_status=not_started`，不是迁移完成。

| verdict | 数量 |
|---|---|
| `migration_recommended` | 8 |
| `needs_review` | 12 |
| `no_unconditional_replacement` | 25 |

候选：ML-DSA 5、SLH-DSA 5、ML-KEM 3。曝光：quantum_vulnerable 8、unknown 12、not_primary_pqc_target 25。

这些是规则驱动的候选/复审提示，不包含参数集选择、协议改造或性能结论；`migration_recommended` 不等于“必须替换”，也不等于“替换后安全”。

## 5. Guomi 评估

上下文：TLCP 1.1、目标运行时 GmSSL；`compliance_claimed=false`。

| verdict | 数量 |
|---|---|
| `guomi_candidate` | 31 |
| `needs_review` | 12 |
| `not_applicable` | 2 |

候选：SM3 23、SM2 8、SM9 8。曝光：traditional_algorithm 31、unknown 12、not_guomi_target 2。

Guomi 与 PQC 是独立 profile，不能把 Guomi candidate 当成国密合规证据；本试点没有传入 SM2 证书或 TLCP 配置，也没有探测本机 GmSSL/Tongsuo/OpenSSL。

## 6. 报告与证据

- [完整 HTML 报告](pilots/jwcrypto-1.0.0/report.html)（自包含、无脚本）
- [SARIF 2.1.0](pilots/jwcrypto-1.0.0/report.sarif)
- [扫描 JSON](pilots/jwcrypto-1.0.0/scan.json)
- [PQC JSON](pilots/jwcrypto-1.0.0/pqc.json)
- [Guomi JSON](pilots/jwcrypto-1.0.0/guomi.json)

命令：

```powershell
cryptaloom --data-dir .\pilot-data project add .\jwcrypto --name jwcrypto --json
cryptaloom --data-dir .\pilot-data scan <project_id> --json --quiet --workers 4
cryptaloom --data-dir .\pilot-data assess pqc <project_id> --json --data-years 10 --migration-years 3 --protocol "TLS 1.3"
cryptaloom --data-dir .\pilot-data assess guomi <project_id> --json --protocol "TLCP 1.1" --target-runtime gmssl
cryptaloom --data-dir .\pilot-data report <scan_id> --format html --output report.html
```

## 7. 已知限制

- 只扫描 Python；jwcrypto 没有 C/C++ 源码，C 规则未使用。
- 静态分析无法证明运行时实际执行；所有结果都是 `confirmed_static`/C2 级别调用点。
- 只识别本版本规则库覆盖的 API；未覆盖的 JOSE 算法封装、动态分派或第三方后端可能漏报。
- 不执行项目测试，不验证 JOSE 互操作、密钥生命周期、证书信任或协议握手。
- 45 个资产不代表 45 个独立密码用途；同一文件多个调用点会分别计数。
- PQC/Guomi 结论依赖所填上下文；上下文缺失会保留 unknown，不能把默认输出当作组织决策。
- 报告未包含源码片段，只有相对路径、符号、参数与证据摘要；因此不能替代人工代码审计。
