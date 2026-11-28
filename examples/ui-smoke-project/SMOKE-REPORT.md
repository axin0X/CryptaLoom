# Web UI 冒烟测试报告

用 `examples/ui-smoke-project` 这份多语言小语料，把 CryptaLoom Web 前端的 11 个页面 + 全局外壳全部走了一遍，每条用例同时覆盖通过路径与阻断路径。

## 运行环境

| 项 | 值 |
| --- | --- |
| 日期 | 2026-11-28 |
| 前端 | Vite 8.3.8，`http://127.0.0.1:5173` |
| 后端 | `tests/e2e/serve_ui_smoke.py` 启动的隔离服务，临时数据目录，端口 8765 |
| 浏览器驱动 | Playwright，Chromium，1 worker，serial |
| 语料基线 | 8 文件 / 69 资产（68 confirmed + 1 candidate）/ 20 needs_review / 17 unknown / 6 库 / 14 算法 |

## 结果

12 条用例，12 通过，0 失败，总耗时约 2.4 分钟。

```
node tests/e2e/run_playwright.mjs tests/e2e/ui-smoke.spec.ts
→ 12 passed (2.4m)
```

| # | 页面 | 通过路径 | 阻断路径 |
| --- | --- | --- | --- |
| 01 | 总览 | 跨项目汇总数字（两次扫描原始命中 138）、项目卡片、跳转 | 全局项目选择器在此页禁用，title 说明"不受此选择影响" |
| 02 | 项目 | 添加、编辑、配置、扫描、删除 | 路径不存在、路径是文件、重复根路径三种添加被拒并回显原因 |
| 03 | 资产 | 用途/操作/库/置信度/发现状态/复核/算法筛选、排序、分页、半选态、批量接受、抽屉、JSON 导出、深链还原 | 含 unknown 语义字段的资产被拒（`assets with unknown semantic fields must remain needs_review or be rejected`）；批量驳回需 `window.confirm`，取消不生效 |
| 04 | PQC | 七字段上下文、结论分布、分页、快照守卫恢复 | 翻页期间后台重扫 → "翻页期间资产快照发生变化"，需回第一页；接口 500 显示错误态 |
| 05 | 国密 | 四字段上下文、SM 结论分布、22 条标准目录（GB/T 39786-2021 等）、三级/四级证据映射 | 证据摘要限定在卡片内校验，避免与徽章重名；无证据时显示"未观察到证据" |
| 06 | 迁移计划 | 双目标比较、生成 474 任务计划、JSON 报告、单任务决策、证据解除与撤销、批量决策 | 短理由/空负责人在前端被拦；`accepted + not_applicable` 返回 422；批量写入未勾"确认覆盖"时按钮禁用 |
| 07 | 迁移验证 | 计划装载、工具探测（OpenSSL 3.5.0 可用 / GmSSL 缺失 1/4）、运行真实签名测试并保存证据、跨扫描比较 | `not_applicable` 任务无适用模板不可运行；同一扫描比较被拒（"不能是同一扫描"） |
| 08 | 关系图 | 151 节点 / 332 边、过滤、邻域展开、边证据、资产深链（需 reload 后挂载抽屉） | 无匹配节点时空态；未知资产深链不弹抽屉 |
| 09 | 规则 | 30 规则包 / 443 规则 / 362 API 规则 / 51 算法 / 590 符号、搜索 + 语言筛选、一致性校验通过 | 无匹配显示"没有符合筛选条件的规则"；校验接口 500 时展示 `rule pack exploded`，不伪装成功 |
| 10 | 扫描记录 | 覆盖统计（eligible 8 / parsed 8 / confirmed 68 / candidate 1 / unknown 17）、命中分页 50→19、JSON/HTML/SARIF/CBOM 四类导出、旧扫描删除 | 最新扫描删除按钮禁用并给出原因"先重新扫描，再删除旧记录"；删除需 confirm，取消不生效 |
| 11 | 设置 | 主题切换与 localStorage 持久化、最大目录深度保存、SQLite 备份下载（文件头 `SQLite format 3`）、备份恢复 | `max_depth: 0` → 400；`clear-data` 无 confirm → 400；非 SQLite 文件恢复 → 400 并回显 `pre-restore-*.db` 快照；清理/关闭服务取消后不执行 |
| 12 | 全局外壳 | 健康探测"本地服务在线"、主题、未知路由回退总览 | `/api/health` 500 → "本地服务离线"，恢复后刷新回到在线 |

## 复跑

```powershell
$env:CRYPTALOOM_E2E_FIXTURE='tests/e2e/serve_ui_smoke.py'
$env:CRYPTALOOM_E2E_PROJECT='[SMOKE] ui-smoke'
node tests/e2e/run_playwright.mjs tests/e2e/ui-smoke.spec.ts
```

截图落在 `build/ui-smoke-shots/`（21 张，按用例序号命名）。

## 调试中确认的页面事实

- 扫描状态在前端本地化为"已完成"，不是 `completed`。
- 总览"原始命中"是跨扫描累计，文案在长段落里，需整段正则匹配。
- 资产页操作筛选 `hash` 是 13 项，不是 17。
- 每次批量复核成功后选择会被清空，下一动作要重新勾选。
- 同一文档内改 hash 不会重挂载页面，资产深链需 `page.reload()`。
- 迁移计划摘要里"迁移任务"与"474"分属不同元素，用 `getByLabel('迁移计划摘要')` 的 `toContainText`。
- 验证任务数随所选 profile 变化（默认 465，双目标 TLS 1.3 + gmssl 为 474），因此断言按接口/摘要动态取数，不写死。
- 扫描条数会随前面用例触发的重扫变化，本用例改为从 `/api/scans/page` 的 `total` 取数。
