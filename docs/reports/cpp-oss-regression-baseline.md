# C++ OSS 回归基线（Poco 1.15.4）

> 首次托管执行：2026-11-23（Asia/Shanghai），GitHub Actions run
> [45046799574](https://github.com/axin0X/CryptaLoom/actions/runs/45046799574)，
> workflow `.github/workflows/cpp-oss-regression.yml`（`workflow_dispatch`，ref `main`，commit `9f04b6e`）。
> 此前该 workflow 从未有托管执行记录；本文件是首个可复核的托管基线。

## 语料与 pin

- 仓库：`pocoproject/poco`，commit `97157f4fa4dc2cb4918153c7d76aa958676af230`（tag `poco-1.15.4-release`）。
- runner：`ubuntu-latest`，Python 3.14；`--depth 1` clone 指定 commit。
- 引擎：`cryptaloom 1.2.0` 开发线（commit `9f04b6e`），默认扫描参数。

## 实测结果

| 指标 | 实测 | 门槛 | 结果 |
|---|---:|---:|---|
| analyzed（.cpp/.cc/.cxx/.h 分析总数） | **7628** | ≥ 7600 | ✓ |
| parsed（tree-sitter 成功解析） | **7287** | ≥ 7000 | ✓ |
| failed | **341** | ≤ 600 | ✓ |
| parse coverage ratio | **0.9553** | ≥ 0.90 | ✓ |
| crypto findings | **53** | ≥ 50 | ✓ |
| `Crypto/src/DigestEngine.cpp` 命中 `openssl.digest` | 命中 | 必须 | ✓ |

- pytest：`1 passed in 62.57s`（整个 job 约 1 分 40 秒，含 clone 与安装）。
- 日志行（可复核）：`poco parse coverage: parsed=7287 analyzed=7628 failed=341 ratio=0.9553 findings=53`。
- 已知无关告警：`setup-python` 缓存保存与并发 CI job 竞争（`Unable to reserve cache`），不影响结果。

## 口径说明

- 这是**解析覆盖率与最低召回 sanity check**，不是人工标注的 precision/recall benchmark；
  findings 数为引擎在真实大型 C++ 库上的检出下限，不代表全部密码学使用点。
- 与合成语料 benchmark（`benchmarks/README.md`，dev recall 102/118、heldout 42/60）互补：
  前者证明真实项目上的解析稳定性，后者给出标注口径的召回/精度。
- 后续每次归档新基线时更新本表并保留历史行；阈值调整必须同步修改
  `tests/integration/test_cpp_oss_regression.py` 与本文件。

## 历史

| 日期 | run | commit | parsed | analyzed | failed | ratio | findings |
|---|---|---|---:|---:|---:|---:|---:|
| 2026-11-23 | [45046799574](https://github.com/axin0X/CryptaLoom/actions/runs/45046799574) | 9f04b6e | 7287 | 7628 | 341 | 0.9553 | 53 |
