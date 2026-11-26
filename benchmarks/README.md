# Detection benchmark（v1.1.3；v1.4 增加 Java）

本目录是 CryptaLoom 检测引擎的**人工标注基准集**，用于度量 Python / C / C++ / Java 密码 API 检测的查全、查准、语义分类与库归属质量。它是 v1.1.4（C/C++ 解析）、v1.1.5（语义分类）、v1.1.7（规则回归）、v1.4.6（Java）的改进依据与验收标尺。Java 指标独立展示，不并入 Python/C/C++ 的平均桶。

## 1. 目录结构

```text
benchmarks/
  samples/
    development/{python,c,cpp,java}/   # 调优分区：允许据此改规则/解析/语义
    heldout/{python,c,cpp,java}/       # 验收分区：只在验收时运行，不据此调参
  annotations/
    development/{python,c,cpp,java}.json
    heldout/{python,c,cpp,java}.json
```

- **development** 与 **heldout** 是两个不相交的样本集合。改进行为只能参考 development 的失败样本；heldout 用于防止"对着测试调参"。
- 当前全部样本为**合成代码**（`origin.kind = synthetic`，Apache-2.0，维护者编写），不来自真实项目，因此 `source_commit` 为 `null`。引入真实项目片段时必须填写仓库、commit、许可证与文件路径。
- 复核状态为 **`single_review`（单人复核）**。这是当前诚实的标注质量上限；在升级为双人复核之前，不得把本基准的指标宣称为"经独立验证的准确率"。

### 1.1 真实 Java 语料（非标注，不计 precision/recall）

`benchmarks/corpus/real-java.json` 另行登记 5 个固定版本的 Maven Central 源码 jar（Tink、Nimbus JOSE+JWT、Shiro crypto-cipher、bcprov、Spring Security Crypto），源码缓存 `benchmarks/corpus-cache/java/` 已在 `.gitignore`。它只测真实项目上的 parse coverage、finding yield、unknown 分布与前后 diff，**不是人工标注基准**，不能计算 precision/recall：

```powershell
.\.venv\Scripts\python.exe scripts\fetch_java_real_corpus.py
.\.venv\Scripts\python.exe scripts\benchmark_java_real.py --output docs\reports\benchmarks\java-real-after.json
```

当前结果见 [`docs/reports/java-real-corpus-2026-11-25.md`](../docs/reports/history.md#report-java-real-corpus-2026-11-25)：872 → 1,120 findings（+248），0 删除，0 candidate，parse coverage 100%，新增命中抽样 40/40。常量传播单独消融在这批语料上为 0 增量，报告已如实记录。

## 2. 标注格式

每个 `annotations/<split>/<lang>.json`：

```json
{
  "benchmark_schema": "cryptaloom.detection-benchmark/v1",
  "split": "development",
  "language": "python",
  "review": "single_review",
  "samples": [
    {
      "sample_id": "d-py-stdlib",
      "path": "samples/development/python/d_py_stdlib.py",
      "language": "python",
      "origin": {"kind": "synthetic", "author": "...", "license": "Apache-2.0", "source_commit": null, "note": "..."},
      "callsites": [
        {
          "site_id": "dpy-std-sha256",
          "line": 14,
          "anchor": "hashlib.sha256(payload)",
          "occurrence": 1,
          "match_symbol": "sha256",
          "expected": "crypto",
          "kind": "positive",
          "truth": {"usage": "message_digest", "library": "hashlib", "algorithm": "sha256"},
          "usage_determinable": true,
          "library_determinable": true,
          "rationale": "hashlib.sha256 computes a SHA-256 digest"
        }
      ]
    }
  ]
}
```

字段约定：

- `expected`：`crypto`（应检出的密码调用）、`non_crypto`（诱饵，检出即误报）、`out_of_scope`（密码相关但不属于检测目标的辅助调用，如上下文分配、密钥访问器、曲线参数对象；不计入 TP/FP）。
- `kind`：`positive` / `negative` / `boundary`。boundary 覆盖别名导入、动态分发、宏别名、函数指针、条件编译、语法错误、混合库等。
- `truth.usage` 使用 `UsageType` 枚举值；`truth.library` 是**真实声明库**（不是规则当前输出的库）。
- `usage_determinable=false` 表示该调用点的用途在静态上确实不可判定（如 `AES.new` 构造、`Cipher` 构造），真值记 `unknown`，不参与语义准确率分母。
- `anchor` + `occurrence` 用于把行号钉死在源码上；校验器会检查 anchor 确实落在 `line` 行，样本改动后必须重新核对。
- **真值来自 API 语义知识，不得由当前规则输出反推。**

### 用途判定约定

- `usage` 描述调用点的密码学目的。产品 `UsageType` 在 v1.4 前没有 `key_generation`；v1.4 已加入 `key_generation`，Java `KeyPairGenerator.generateKeyPair` 等可记该用途。`library_initialization` / `password_hashing` / `password_verification` 仍属于 operation 轴概念；上下文初始化/口令哈希与校验调用统一记 `usage_determinable=false`、`truth.usage=unknown`；若算法本身只有一个目的（如 X25519→`key_exchange`、Ed25519→`digital_signature`），仍按算法目的记，并在 rationale 说明。
- 带密钥参数的 BLAKE2（`blake2b(payload, key=key)`）是 MAC 构造，记 `mac`，不是 `message_digest`。
- 方向可由方法名/上下文证明时（`.encryptor()`、`sm4_set_encrypt_key`、传给 `.sign` 的 PKCS1v15），`usage_determinable=true`。

## 3. 指标定义

运行器对每个 (split, language) 及聚合桶输出下列指标，**每个比率都带分子/分母**：

| 指标 | 定义 |
|---|---|
| parse coverage | 成功解析的支持文件 / 支持文件（严格解析与放宽解析分开计数） |
| confirmed recall | 有 confirmed 命中的 crypto 调用点 / crypto 调用点总数 |
| candidate-inclusive recall | 有任意命中的 crypto 调用点 / crypto 调用点总数 |
| confirmed precision | 落在 crypto 调用点上的 confirmed 预测 / confirmed 预测总数 |
| candidate rate | candidate 预测 / 全部预测 |
| semantic accuracy | 用途判对的可评估命中点 / 可评估命中点（`usage_determinable` 且真值非 unknown） |
| library attribution accuracy | 库判对的可评估命中点 / 可评估命中点 |
| `confirmed unknown rate` | confirmed 命中中 usage=unknown 的比例（附原因分解） |
| Java provider attribution | Provider/BC 命中中 Provider 归属正确的可评估点 / 可评估点（仅 Java 桶） |

规则：

- 一个 crypto 调用点可被多条规则命中；取**最优预测**（confirmed 优先，其次置信度）参与语义/库评估。
- **candidate 不自动等于误报**：落在诱饵/未标注位置的 candidate 单独计为 `candidate_false_positives`，不进入 confirmed precision 分母。
- 未匹配到任何标注点的预测计为误报（说明标注缺口或真实误报），在 `false_positives` 中列出。
- 输出还包含 `usage_confusion`（用途混淆矩阵）、`missed_sites`、`semantic_errors`、`library_errors`，供 v1.1.4/v1.1.5 定位失败样本。

## 4. 运行

```powershell
# 两个分区都跑，结果写入 docs/reports/benchmarks/detection-latest.json
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/run_detection_benchmark.ps1

# 只跑验收分区
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/run_detection_benchmark.ps1 -Split heldout

# 直接调用 Python 入口
.\.venv\Scripts\python.exe scripts\benchmark_detection.py --split all --output bench.json

# Java 独立桶（development + heldout）
.\.venv\Scripts\python.exe scripts\benchmark_java.py --output docs\reports\benchmarks\java-latest.json
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\run_java_benchmark.ps1
bash scripts/run_java_benchmark.sh
```

Java benchmark 使用 schema `cryptaloom.java-detection-benchmark/v1`，当前归档见 `docs/reports/benchmarks/java-latest.json` 与 [`docs/reports/v1.4-summary.md`](../docs/reports/history.md#report-v1.4-summary)。样本仍是合成、`single_review`，每个分区 1 个 Java 文件；满分只说明该批语料行为，不外推为 Java 生态总体准确率。

运行器是**度量入口，不是 pass/fail 门禁**；它串行分析每个标注文件（确定性），不写数据库、不执行样本代码。

## 5. 基线

首份基线见 `docs/reports/v1.1.3-detection-benchmark-baseline.md` 与 `docs/reports/benchmarks/v1.1.3-baseline.json`。基线中的失败样本清单是 v1.1.4 / v1.1.5 的输入；v1.1.4 与 v1.1.5 的复跑结果分别归档为 `v1.1.4-after.json`、`v1.1.5-after.json`。v1.1.7 只改报告层、未改检测规则。收口时已用当前 HEAD 复跑 `--split all`，归档为 `v1.1.7-after.json`；结果与 `v1.1.5-after.json` 完全一致（dev 102/118、heldout 42/60），确认报告层改动未改变检测行为。后续引用仍应以最新归档为准。

**报告内嵌快照**：JSON/HTML/SARIF 报告的 `coverage.benchmark` 与 Web UI（`GET /api/benchmark`）展示的 benchmark 覆盖状态来自打包快照 `src/cryptaloom/detection/benchmark_status.json`。它是最新归档运行的**带标签快照**，不是每次扫描的实时测量。每次归档新的 benchmark 结果后，必须运行 `python scripts/update_benchmark_status.py --archive docs/reports/benchmarks/<新归档>.json` 重新生成快照；`tests/unit/test_benchmark_status.py` 会校验快照与归档逐项一致，快照过期会让 CI 失败。

## 6. 真值维护

- 运行器会校验 `benchmark_schema`、split/language、sample 路径、`site_id` 唯一性、行号范围与 `anchor` 是否落在声明行；改样本后行号变化会让运行失败，必须人工重新核对。
- 真值由人工维护，仓库**没有**附带“从规则输出生成真值”的脚本；标注只能依据 API 文档与密码学语义，不能由当前检测结果反推。
- 新增/修改规则时，先补正例、负例与边界例，再跑 `--split development` 调参；heldout 只在阶段验收时运行，若据 heldout 改规则，必须记录并重新划分。
