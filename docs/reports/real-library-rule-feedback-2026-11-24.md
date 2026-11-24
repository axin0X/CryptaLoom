# 真实密码库回灌：检测规则修正与 PyNaCl 覆盖（2026-11-24）

本报告记录一次以**真实第三方库**为输入的规则回灌：先用既有规则扫描 pyOpenSSL、paramiko、PyNaCl 三个仓库，逐条核对未知与漏报，再只修改**有证据、可泛化**的规则。所有扫描为只读静态分析，不执行目标项目代码。

## 1. 范围与方法

- 语料：`pyca/pyopenssl`（18 个 Python 文件）、`paramiko/paramiko`（70 个）、`pyca/pynacl`（56 个 Python 文件 + vendored libsodium C 源）。
- 工具：`scripts/benchmark_python_oss.py` 的 `ensure_clone` / `scan_project`；每个项目独立 data-dir，经生产 CLI 扫描，输出 `build/python-oss/*-scan.json`。
- 消费者样本：`release-test/python-oss-apps/pynacl-consumer/app.py`，用于验证 PyNaCl 公开类在真实调用形态下的命中（不是上游仓库，单独标注）。

## 2. 结果总表

| 项目 | findings | unknown findings | 主要结论 |
|---|---:|---:|---|
| pyOpenSSL | 15 | 7 | 缺口在 pyOpenSSL 自身 API；`PKey.sign/verify` 接收者类型不可静态证明，模块级函数收益有限，不新增规则 |
| paramiko | 55 | 22 | 逐条核对为诚实未知：算法由实参、后续使用或 `Cipher(...)` 参数决定，不强行消除 |
| PyNaCl | 250 | 27（algorithm 未知） | libsodium 口令哈希规则存在真实缺陷，已拆分；PyNaCl 高层 API 无规则，已新增 5 条 |

PyNaCl 最终算法分布：x25519 85、ed25519 39、chacha20 31、unknown 27、argon2i 26、argon2id 21、xsalsa20 12、not_applicable 7、sha256 1、sha512 1。其中 250 条绝大多数来自 vendored libsodium 的 C 规则命中，不是 PyNaCl 自身调用。

## 3. 发现的真实缺陷与修复

### 3.1 libsodium 口令哈希被错误归一

拆分前，`crypto.api.c.libsodium.argon2id_pwhash` 把 `crypto_pwhash`、`crypto_pwhash_str`、`crypto_pwhash_str_verify` 一律记为 `argon2id` + `algorithm: unknown`。这同时造成两类错误：

1. `src/libsodium/.../pwhash_argon2i.c` 中的调用被归到 argon2id 规则，算法身份错误；
2. `crypto_pwhash_argon2i`、`crypto_pwhash_argon2i_str`、`crypto_pwhash_argon2i_str_verify` 三个专用符号没有规则，漏报。

修复：libsodium 包 `1.2.0`，一条拆三条：

| 规则 | 符号 | 算法 |
|---|---|---|
| `argon2id_pwhash` | `crypto_pwhash_argon2id`、`_str`、`_str_verify`、`crypto_pwhash_str` | argon2id |
| `argon2i_pwhash` | `crypto_pwhash_argon2i`、`_str`、`_str_verify` | argon2i |
| `pwhash_generic` | `crypto_pwhash`、`crypto_pwhash_str_verify` | unknown，写明原因 |

### 3.2 `crypto_pwhash` 的 alg 参数可证明时不再记 unknown

`crypto_pwhash` 的第八个参数决定 Argon2 变体，静态有两种常见形态：宏 `crypto_pwhash_ALG_ARGON2ID13/ARGON2I13`，以及访问函数 `crypto_pwhash_alg_argon2id13()/crypto_pwhash_alg_argon2i13()`。evaluator 现按拼写识别这两种形态，命中即写 `argon2id`/`argon2i` 并附 semantic basis；变量、`crypto_pwhash_alg_default()` 保持 unknown（默认变体随 libsodium 版本变化，不猜）。

复扫结果：`crypto_pwhash` 10 条中 7 条得到明确变体（argon2i），3 条仍为 unknown；PyNaCl 语料的 algorithm unknown 从 34 降到 27，argon2i 从 19 升到 26。`crypto_pwhash_str_verify` 的算法编码在哈希字符串前缀里，24 条全部保持 unknown + needs review。

### 3.3 PyNaCl 公开 API 无规则

PyNaCl 仓库自身的 `tests/` 不在项目扫描范围，且库内部只定义类、不消费自己的公开构造器，因此扫描命中集中在 vendored libsodium。新增 `crypto.api.python.pynacl` `1.0.0`（5 条 / 9 符号）：`SecretBox`（xsalsa20/aead）、`SigningKey`/`SigningKey.generate`（ed25519）、`VerifyKey`（ed25519）、`PrivateKey`/`PrivateKey.generate`/`PublicKey`/`Box`（x25519/key_exchange）、`SealedBox`（x25519/public_key_encryption）。全部只匹配公开类构造，不匹配 `encrypt`/`sign` 等方法名（接收者类型无法证明）。

消费者样本扫描 9 条 finding，algorithm 全部明确、unknown 0，证明规则在真实调用形态（`from nacl.secret import SecretBox` 后构造）下可用。

## 4. 未采纳的改动与理由

- **pyOpenSSL 模块级 `sign`/`verify` 规则**：真实代码主要走 `PKey.sign/verify` 方法；模块级函数调用稀少，且无法证明 `pkey` 的类型与摘要语义。新增规则只会带来低收益和更多 unknown。
- **paramiko 的 22 条 unknown**：`ec_keygen` 的用途由后续使用决定，`serialization_load` 的算法在运行时才知，`Cipher(...)` 的算法/模式由实参决定，`padding` 构造不表达用途。这些是诚实未知，消除它们需要猜测。
- **`crypto_pwhash_str_verify` 的算法推断**：编码字符串的前缀需要运行时值；同文件跨调用关联属于数据流推断，超出当前证据边界。

## 5. 注册表与策略同步

- 规则注册表：11 包 / **264** 条 / **201** `api_detection` / **380** 符号 / **50** 算法 / **13** 库。
- 新算法登记：`argon2id`、`argon2i`（RFC 9106）、`xsalsa20`；新库登记：`pynacl`。
- PQC 策略 `cryptaloom.pqc.migration` `1.3.0`：`pqc.hash.extended` 显式纳入 Argon2id/Argon2i，`pqc.symmetric.chacha20` 显式纳入 XSalsa20；注册算法不会静默落入 `pqc.fallback.unknown`。
- 文档计数同步：README / README.en / docs 索引 / development / architecture / cli / rules-authoring / rules-coverage。

## 6. 回归证据

- `scripts/benchmark_detection.py --split all`：heldout confirmed 55/60（91.67%）、candidate-inclusive 60/60、precision 1.0、semantic 1.0、unknown 8/55（14.55%），与改动前基线逐项一致。
- 规则/语义/覆盖子集 1835 passed；全量 `pytest` **2969 passed / 2 skipped**（约 156 秒）。
- PyNaCl 复扫 findings 250；`argon2id` 21、`argon2i` 26、unknown 27。
- pyOpenSSL / paramiko 未改规则，findings 与 unknown 数不变，证明没有把新规则外溢到无关库。

## 7. 通用性约束

1. 只按**符号身份或可证明的实参常量**确定算法；变量、表达式、默认值一律 unknown。
2. 新增符号是库的公开 API 名称，不按仓库路径、文件名或变量名做特判。
3. 构造器只记 `configuration`，方向（sign/verify/encrypt/decrypt）必须由后续调用证明。
4. 不因“减少 unknown”而放宽证据门槛；benchmark 的 precision 与 semantic accuracy 必须保持 1.0。

## 8. 复现

```powershell
.\.venv\Scripts\python.exe -c "import sys; sys.path.insert(0,'scripts'); import benchmark_python_oss as b; b.scan_project(b.ensure_clone({'key':'pynacl','name':'PyNaCl','url':'https://github.com/pyca/pynacl'}))"
.\.venv\Scripts\python.exe scripts\benchmark_detection.py --split all --output build\bench-after.json
.\.venv\Scripts\python.exe -m pytest -q
```
