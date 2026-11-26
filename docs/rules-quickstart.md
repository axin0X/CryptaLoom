# 规则开发快速开始（10 分钟）

| 项目 | 内容 |
|---|---|
| 适用读者 | 想给 CryptaLoom 增加一条检测规则的外部贡献者 |
| 工作模板 | [`rules/_examples/minimal-python-pack`](../rules/_examples/minimal-python-pack/) |
| 完整契约 | [rules-authoring.md](rules-authoring.md)（字段、质量门、版本、外部包） |
| Schema | [`rules/_schema/rule-pack.schema.json`](../rules/_schema/rule-pack.schema.json) |
| 校验命令 | `cryptaloom rules validate` |

规则是**数据，不是可执行插件**：它只能声明符号、语义、证据要求和夹具，不能注册新检测器、执行命令或修改服务层。当前不提供插件市场、账号系统或远程自动更新。

---

## 1. 复制最小模板

```powershell
Copy-Item -Recurse rules\_examples\minimal-python-pack $env:TEMP\my-first-pack
```

```bash
cp -r rules/_examples/minimal-python-pack /tmp/my-first-pack
```

模板包含：

```text
rule-pack.yaml
fixtures/positive.py
fixtures/negative.py
fixtures/boundary.py
```

先不要改符号，直接验证它。预期输出：

```text
validated 1 rule packs (1 rules: 1 api_detection, 0 algorithms, 0 libraries)
```

## 2. 选一条真实 API，写最小规则

一条 `api_detection` 规则至少要有这些字段：

```yaml
rule_pack_id: example.python.hashlib_sha256      # 全库唯一，a-z0-9._-
rule_pack_version: 1.0.0                         # 语义化版本
description: 一句话说明这个包识别什么
min_engine_version: 1.2.0                        # 不能高于当前引擎
rules:
  - rule_id: example.python.hashlib_sha256.constructor  # 全库唯一，建议含包前缀
    rule_version: 1
    rule_type: api_detection
    language: python
    library: hashlib
    symbols: [hashlib.sha256]                    # 完整限定名，禁止通配/正则
    match_kind: qualified_call                   # Python 必须用这个
    semantic:
      algorithm: sha256
      usage: message_digest
      operation: hash_construction
      operation_type: hash
    confidence_requirement: C2
    evidence_requirements: [AST_CALL]
    limitations:
      - "构造 sha256 对象不等于摘要已计算或用于安全决策。"
      - "未解析 update() 的字节内容，也未区分同名自研函数。"
    references:
      - identifier: python-hashlib
        title: "Python docs: hashlib"
        version: "3.14"
        url: "https://docs.python.org/3/library/hashlib.html"
    tests:
      positive: [rules/_examples/minimal-python-pack/fixtures/positive.py]
      negative: [rules/_examples/minimal-python-pack/fixtures/negative.py]
      boundary: [rules/_examples/minimal-python-pack/fixtures/boundary.py]
    enabled: true
```

### 字段速查

| 字段 | 要求 |
|---|---|
| `rule_id` | 全局唯一；小写点分；建议 `crypto./vendor.<语言>.<库>.<用途>` |
| `rule_type` | `api_detection` / `algorithm_registry` / `library`；`protocol`/`policy` 当前不支持 |
| `language` + `match_kind` | Python=`qualified_call`；C/C++=`call`；C++ 类型引用=`type_reference`；Java=`java_method` |
| `symbols` | 精确符号，不含括号；Python 用完整限定名，Java 用 `Type.method` |
| `semantic.algorithm` | 符号锁定算法时写具体值；由参数决定但不可证明写 `unknown`；不选择算法写 `not_applicable` |
| `semantic.usage` / `operation_type` | 方向未定写 `unknown`；构造参数对象写 `configuration`；不要从变量名猜 |
| `confidence_requirement` + `evidence_requirements` | C2 至少 `AST_CALL`；C3 必须有 `DATA_FLOW` 且检测器能证明局部绑定 |
| `limitations` | 至少一条，写“不能证明什么”，不能只抄模板句 |
| `references` | 至少一条可核查来源（官方文档、标准编号、上游头文件） |
| `tests.positive/negative/boundary` | 三项都非空；正例覆盖每个符号；负例整文件零命中 |

注册表规则（`algorithm_registry` / `library`）不需要夹具，但必须带 `algorithm_entry` / `library_entry`，且不能声明 `symbols`。

## 3. 写三个夹具

### 正例

必须真实调用每个符号，且能被当前语言匹配器解析：

```python
import hashlib


def digest_demo(payload: bytes) -> bytes:
    return hashlib.sha256(payload).digest()
```

### 负例

整文件必须零命中。至少覆盖注释、字符串、同名自研函数和“只导入不调用”：

```python
"""Mentions hashlib.sha256 but does not call it."""


def sha256(value: str) -> str:
    return value[::-1]


DOCUMENTATION = "hashlib.sha256() would be called here."
MESSAGE = sha256("not a digest")
```

### 边界例

边界例不是“另一个正例”，而是记录当前能力**做不到**的形态，例如：

```python
import hashlib


def dynamic_constructor():
    return getattr(hashlib, "sha256")  # 动态取属性，不升级为构造调用
```

边界文件可以产生零命中；如果会产生命中，必须在规则评审中解释每个命中来自哪条证据。

## 4. 本地验证

### 规则结构、质量门、ID 冲突

```powershell
.\.venv\Scripts\python.exe -m cryptaloom rules validate `
  rules\_examples\minimal-python-pack\rule-pack.yaml
```

```bash
.venv/bin/python -m cryptaloom rules validate \
  rules/_examples/minimal-python-pack/rule-pack.yaml
```

`rules validate` 会做与运行时相同的 Pydantic 解析、质量门和全局 `rule_id` / `rule_pack_id` 冲突检查。没有传路径时校验内置 30 个包。

### 夹具文件是否真的存在

```powershell
.\.venv\Scripts\python.exe -m cryptaloom rules validate `
  rules\_examples\minimal-python-pack\rule-pack.yaml --fixtures-root .
```

```bash
.venv/bin/python -m cryptaloom rules validate \
  rules/_examples/minimal-python-pack/rule-pack.yaml --fixtures-root .
```

`--fixtures-root` 会把 `tests.*` 中的相对路径按该目录解析；任一文件缺失即失败。外部包如果夹具不在仓库根下，传入自己的根目录。

### 行为验证

```powershell
.\.venv\Scripts\python.exe -m pytest tests\integration\test_rule_coverage.py -q
.\.venv\Scripts\python.exe -m pytest tests\integration\test_semantic_rules.py -q
```

```bash
.venv/bin/python -m pytest tests/integration/test_rule_coverage.py tests/integration/test_semantic_rules.py -q
```

`rules validate` 只证明声明完整、可加载、无冲突；它**不运行检测器**。正例是否命中、负例是否零命中、边界的命中数是否符合登记，由 `test_rule_coverage.py` 证明。提交前必须两类都跑。

### 机器可读输出

```powershell
.\.venv\Scripts\python.exe -m cryptaloom rules validate --json
```

返回 `valid`、候选包数/规则数、错误列表；校验失败退出码为 `2`。

## 5. 常见拒绝与修正

| 报错/现象 | 原因 | 修正 |
|---|---|---|
| `must declare at least one symbol` | 检测规则没写 `symbols` | 补精确符号 |
| `must reference a boundary fixture` | 缺边界例 | 补 `tests.boundary` |
| `must declare match_kind` | 没写匹配契约 | 按语言补 |
| `must cite at least one reference` | 没来源 | 补官方文档/标准 |
| `must state what they cannot prove` | 缺限制 | 写清不能证明什么 |
| `python rules must use qualified_call` | Python 用了 `call` | 改成完整限定名 |
| `c/c++ rules must use call matching` | C/C++ 用了 `qualified_call` | 改成裸函数名 + `call` |
| `defined in both` | `rule_id` 重复 | 换唯一 ID |
| `positive fixture not found` | 夹具路径不存在 | 改路径或补文件 |
| `pack requires engine >=` | `min_engine_version` 过高 | 降低或升级引擎 |

缺失必要测试的规则**无法通过验证**：删掉 `tests.boundary`、把 `tests.positive` 设为空，或声明一个不存在的夹具路径，`rules validate` 都会拒绝。

## 6. 版本、兼容与弃用

| 层级 | 何时变更 |
|---|---|
| `rule_pack_version` | 包内新增/删除/重命名规则，或质量门/依赖变化 |
| `rule_version` | 该规则的符号、语义、证据要求或限制变化 |
| `min_engine_version` | 规则实际依赖的最低引擎版本；不要写 `99.0.0` 锁死 |
| 引擎版本 | 加载器、匹配语义或报告契约变化 |

- **新增**：新 `rule_id`，`rule_version: 1`，补三类夹具，提升包 minor。
- **修正**：不改变匹配结果时可保留 `rule_version`，提升包 patch。
- **行为变更**：提升 `rule_version` 和包 minor，更新三类夹具。
- **停用**：`enabled: false` 并保留历史；不删除。
- **删除/替换**：在 `CHANGELOG` 和包说明写出旧→新映射，至少保留一个版本的弃用说明，不能静默删除。

外部包同样走 `load_rule_pack` 与 `RuleRegistry` 校验；与内置包 ID 冲突、`min_engine_version` 过高、缺质量门字段都会**启动失败**，不会部分生效。

## 7. 提交与评审

提交前：

- [ ] 规则 YAML、`rule_version`、`rule_pack_version` 已更新；
- [ ] 正例覆盖每个符号，负例整文件零命中，边界例记录限制；
- [ ] `rules validate --fixtures-root .` 通过；
- [ ] `test_rule_coverage.py` 与 `test_semantic_rules.py` 通过；
- [ ] 更新 `docs/rules-coverage.md` 与 `CHANGELOG.md`；
- [ ] `limitations` 写清不能证明什么，`references` 可核查；
- [ ] 没有把静态识别宣传成运行时证明或完整覆盖。

提交说明使用 `feat(rules): ...` / `fix(rules): ...`，并在 PR 描述中写：规则 ID、包版本、来源、验证日期、夹具路径、已知边界。Issue/PR 模板见 [.github](../.github/)。
