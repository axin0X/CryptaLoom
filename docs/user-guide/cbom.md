# CBOM 导出（CycloneDX 1.7）

CryptaLoom 可以把扫描结果派生为 **CycloneDX 1.7 CBOM**（Cryptography Bill of Materials，
ECMA-424 第 2 版），供 Dependency-Track 等供应链/安全工具消费。内部 JSON 报告仍是唯一事实源；
CBOM 是只读派生输出，不修改数据库。字段契约见 [CBOM 字段映射](../architecture/cbom-mapping.md)，
版本决策见 [ADR-0018](../adr/0018-cbom-spec-version-and-mapping.md)。

- 目标规范：CycloneDX **1.7**；随包 Schema 固定在官方 tag **1.7.2**（2026-09-17）。
- 校验：**离线本地**校验，无需网络；Schema 文件随 wheel/sdist 分发。
- 扩展语义：证据强度、事实状态、复核状态、证据类型、限制、相对源码位置等标准没有的字段，
  全部保留在 `cryptaloom:` 命名空间的 `properties` 中；不读该命名空间的工具会忽略它们。
- 隐私：导出只含相对路径，不含项目绝对根路径、源码原文或密钥材料。

## CLI 导出

```powershell
# 先注册项目并扫描（已有项目可跳过）
cryptaloom project add C:\path\to\repo --name demo
cryptaloom scan run prj_xxxxxxxxxxxxxxxxxxxxxxxx

# 导出 CBOM 到文件（stdout 打印摘要与 warning 列表）
cryptaloom report scn_xxxxxxxxxxxxxxxxxxxxxxxx --format cbom --output demo.cbom.json

# 直接输出 BOM JSON 到 stdout（摘要走 stderr，便于管道）
cryptaloom report scn_xxxxxxxxxxxxxxxxxxxxxxxx --format cbom | Out-File -Encoding utf8 demo.cbom.json

# 限制导出命中数（与 JSON/SARIF 同一上限语义）
cryptaloom report scn_xxxxxxxxxxxxxxxxxxxxxxxx --format cbom --limit 5000 --output demo.cbom.json
```

导出摘要示例（stderr 或 `--output` 时的 stdout）：

```text
CBOM 1.7 (schema tag 1.7.2, validated): 12 cryptographic assets, 3 library components, completeness=complete, 4 warnings
  warning [security_level_not_derived] x1: classicalSecurityLevel / nistQuantumSecurityLevel 已省略……
```

`validated` 表示该文件已通过随包官方 Schema 校验。校验失败时 CLI 以非零退出码结束并打印
失败路径与原因（Schema 版本、导出器版本一并给出）。

## API 导出

```powershell
# 下载 BOM 文件（与 CLI 同一 adapter）
Invoke-WebRequest "http://127.0.0.1:8765/api/scans/scn_xxx/report?format=cbom" -OutFile demo.cbom.json

# 取导出信封：BOM + warnings + summary + schema 来源（Web UI 用）
Invoke-RestMethod "http://127.0.0.1:8765/api/scans/scn_xxx/cbom"
```

信封响应形状：

```json
{
  "bom": { "bomFormat": "CycloneDX", "specVersion": "1.7", "...": "..." },
  "warnings": [{ "code": "security_level_not_derived", "message": "...", "count": 1 }],
  "summary": {
    "spec_version": "1.7",
    "exporter_version": "1.2.0",
    "components_total": 16,
    "cryptographic_assets": 12,
    "library_components": 3,
    "dependencies": 2,
    "completeness": "complete",
    "warnings_total": 4,
    "warning_codes": ["..."],
    "reserved_asset_types_not_emitted": ["certificate", "protocol", "related-crypto-material"]
  },
  "schema": {
    "spec_version": "1.7",
    "schema_tag": "1.7.2",
    "source": "https://github.com/CycloneDX/specification/tree/1.7.2/schema",
    "sha256": { "bom-1.7.schema.json": "...", "cryptography-defs.schema.json": "..." }
  }
}
```

## Web UI 导出

扫描记录页 → 某次扫描「详情」→「CBOM 导出」按钮展开面板：

- **下载 CBOM 文件**：与 CLI 同一 adapter 的 `report?format=cbom` 下载链接。
- **导出摘要**：规范版本（CycloneDX 1.7）、官方 Schema tag（1.7.2，已本地校验）、导出器版本、
  密码资产数 / 库组件数 / 依赖数、完整性（完整 / 不完整 / 未知）、warning 条数。
- **warning 列表**：逐条显示 code、次数与说明（如安全级别未推导、曲线未命中官方枚举）。
- 面板所有数字来自 `GET /api/scans/{id}/cbom` 信封，UI 不硬编码统计；导出失败显示错误而非占位数字。

公开示例：[`examples/cbom-demo/`](../../examples/cbom-demo/README.md)（真实扫描导出的最小 CBOM，
`python scripts/export_cbom_demo.py` 可再生）。

## 完整性与范围

- `compositions[0].aggregate`：`complete`（completed 且未截断）/ `incomplete`（partial 或截断）/
  `unknown`（failed/cancelled/非终态）。详细扫描范围与统计在根组件 `cryptaloom:scope` /
  `cryptaloom:coverage_statistics` properties。
- candidate / unknown 资产照常导出并带 `cryptaloom:finding_status` 等标识，不隐藏不降级。
- 同一算法不同用途是不同组件，不合并；同一库多版本保留多个组件。
- certificate / protocol / related-crypto-material 三类 assetType 的映射规则已定义但 v1.2 不产出
  （扫描报告不含证书实体、协议端点与密钥材料），summary 会显式列出。

## 本地校验（Python）

```powershell
python -c "import json; from cryptaloom.cbom import validate_cbom; validate_cbom(json.load(open('demo.cbom.json', encoding='utf-8'))); print('OK: CycloneDX 1.7 (tag 1.7.2)')"
```

## 已知表达边界

见 [映射文档 §10 信息损失清单](../architecture/cbom-mapping.md)：安全级别/运行环境/认证级别
无原生数据（省略不猜测）；证据边不进 `dependencies`；PQC/Guomi verdict 无对应标准字段，
需要时消费内部 JSON 报告。
