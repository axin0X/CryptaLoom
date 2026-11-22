# 规则版本与更新流程

本流程适用于内置规则包、外部规则包和 PQC/Guomi 策略规则。规则是产品契约的一部分，不是可以随手热更的文案。

## 1. 版本层级

| 层级 | 字段 | 何时递增 |
|---|---|---|
| 引擎 | `cryptaloom.__version__` | 规则加载器/匹配语义/报告契约变更，或常规版本发布 |
| 规则包 | `rule_pack_version` | 包内新增、删除、重命名规则，或质量门/依赖变化 |
| 单条规则 | `rule_version` | 该规则的符号、语义、证据要求或限制变化 |
| 数据库 | schema version | 持久化表/列/索引变化；v1.0 固定 v8 |

三者独立：修改一条规则通常递增 `rule_version` 和 `rule_pack_version`，不必然升级数据库。

## 2. 变更分类

### 2.1 修正（patch）

适用于错别字、引用 URL 更新、限制说明澄清，且**不改变匹配结果**。`rule_version` 可不变，`rule_pack_version` 递增 patch。

### 2.2 行为变更（minor）

适用于符号、语言、匹配方式、用途/操作、参数提取或证据要求变化。必须递增 `rule_version`，`rule_pack_version` 递增 minor，并增加/更新正例、负例、边界例。

### 2.3 删除或替换（major）

删除规则、改变 `rule_id`、合并规则或改变包 ID 属于 major。必须：

- 在 `CHANGELOG` 和规则包说明中列出旧→新映射；
- 至少保留一个版本的弃用说明；
- 不得静默删除后让历史扫描结果失去追溯；
- 若数据库/报告字段依赖规则 ID，先评估兼容性。

## 3. 提交清单

每个规则 PR 必须包含：

- [ ] 规则 YAML/JSON 和 `rule_version` 变更；
- [ ] 正例、负例、边界 fixture；
- [ ] 规则来源（标准/官方文档/源码位置）和核验日期；
- [ ] `limitations` 明确写出不能证明什么；
- [ ] 运行 `pytest tests/unit/test_rule_loader.py` 和相关检测测试；
- [ ] 更新 `docs/rules-coverage.md`（规则数量、符号数、包版本）；
- [ ] 更新 `CHANGELOG.md`；
- [ ] 若影响 PQC/Guomi 策略，更新对应策略文档和覆盖矩阵。

## 4. 质量门

内置与外部包共用：

- `api_detection` 必须有至少一个符号、正例、负例、边界例、证据要求和限制；
- `algorithm_registry` 不能带匹配符号；
- `library` 不能带匹配符号；
- `protocol`/`policy` 规则在当前引擎不支持，加载即失败；
- Python 规则禁止裸 `call`；
- 包内 `rule_id` 唯一，全局 `rule_id` 唯一；
- `min_engine_version` 不得高于当前引擎。

## 5. 发布与回滚

1. 规则变更随下一个版本发布，不从主分支直接覆盖用户安装；
2. 发布说明列出包版本、规则版本和迁移影响；
3. 用户可用 `cryptaloom rules list --verbose` 核对实际加载版本；
4. 回滚时恢复上一版本 wheel/规则包，不修改历史扫描记录；
5. 若规则变更导致误报，优先修正规则并增加负例，不要删除用户已经产生的报告。

## 6. 外部包

外部包作者独立维护版本；CryptaLoom 只负责加载和校验。不要在核心仓库中加入未经用户明确启用的外部目录；CI 不自动拉取网络规则包。
