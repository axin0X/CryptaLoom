# CryptaLoom v1.5 试用反馈模板

复制本文件，按实际内容填写。不要提交真实密钥、生产证书、客户源码或未脱敏扫描输出。能用合成 fixture 复现时，优先附最小复现，而不是整个仓库。

---

## 1. 元信息

| 项目 | 填写 |
|---|---|
| 反馈日期 | YYYY-MM-DD |
| CryptaLoom 版本 | `cryptaloom --version` 输出 |
| Python / 平台 | 例如 3.14.10 / Windows 11 x64；或 3.14.x / Ubuntu 24.04 |
| 安装方式 | 源码 venv / wheel / 安装脚本 / 桌面壳 |
| 数据目录 | 默认或自定义（不要贴含用户名的完整路径，可写 `<data-dir>`） |
| 项目类型 | Python / C / C++ / Java / 混合 / Demo |
| 扫描 ID（可选） | `scn_...`（仅在你愿意公开时填写） |

## 2. 反馈类别（单选）

- [ ] 安装/环境问题
- [ ] 检测问题（漏报/误报/未解析/规则未命中）
- [ ] 语义问题（算法/用途/操作/证据/unknown 判断）
- [ ] 报告问题（JSON/HTML/SARIF/CBOM/可读性）
- [ ] 功能建议

## 3. 问题描述

**一句话结论：**

```text
例如：Python 项目里调用 hashlib.md5 没有产生 finding。
```

**预期行为：**

```text

```

**实际行为：**

```text

```

## 4. 复现

**最小命令/步骤：**

```powershell

```

```bash

```

**最小合成复现（不要贴真实源码）：**

```text
文件路径：
关键片段（脱敏）：
```

**报告/截图（脱敏）：**

```text

```

## 5. 影响与严重度

- [ ] 阻塞：无法安装/无法启动/扫描直接失败
- [ ] 高：核心检测明显漏报或误报，影响结论
- [ ] 中：语义/报告字段错误，但有 workaround
- [ ] 低：文案、排序、体验或建议

**是否影响你做出迁移/审计决定：**

```text

```

## 6. 环境自检

请附上脱敏后的 `doctor` 摘要（至少保留版本、平台、data dir、schema、rule packs、optional tools）：

```text

```

## 7. 建议与补充

```text

```

---

### 维护者处理记录（反馈者无需填写）

| 项目 | 内容 |
|---|---|
| Triage 类别 | install / detection / semantic / report / feature |
| 是否可复现 | yes / no / needs-info |
| 关联规则/包 | `rule_id` / `rule_pack_id` |
| 关联扫描/报告 | `scn_...` / report path |
| 结论 | accepted / duplicate / by-design / needs-more-evidence / fixed |
| 修复版本/提交 |  |
| 隐私检查 | 已确认无密钥、客户源码、未脱敏输出 |
