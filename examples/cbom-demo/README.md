# CBOM 公开 demo fixture

最小、自包含、可公开分发的 CBOM 示例（Apache-2.0，与仓库同许可）。

- `src/`：三个自编写的小 Python 文件——SHA-256 摘要、AES-GCM 加密（内联
  `AESGCM(key).encrypt(...)` 链：v1.2 质量加固后构造与加密方向分别命中）、EC 密钥生成
  （后者用途按设计为 `unknown`，演示未知用途资产如何保留标识导出）。
- `demo.cbom.json`：由 `scripts/export_cbom_demo.py` 对 `src/` 做**真实扫描**后导出的
  CycloneDX 1.7 CBOM，已通过随包官方 Schema（tag 1.7.2）本地校验。不是手写示例，
  不含硬编码统计。

## 重新生成

```powershell
python scripts/export_cbom_demo.py
```

脚本使用一次性临时数据目录，不触碰用户真实数据。修改 demo 源码或适配器后应重跑并提交新文件。

## 验证

```powershell
python -c "import json; from cryptaloom.cbom import validate_cbom; validate_cbom(json.load(open('examples/cbom-demo/demo.cbom.json', encoding='utf-8'))); print('OK')"
```

互操作回归见 `tests/integration/test_cbom_interop.py`：真实扫描导出通过官方 Schema、
证据扩展（`cryptaloom:` properties）逐项保留、且产物是含 `cryptoProperties` 的 CBOM
而非普通 SBOM。字段契约见 `docs/architecture/cbom-mapping.md`。
