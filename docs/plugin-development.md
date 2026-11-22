# 插件（外部规则包）开发指南

CryptaLoom 的“插件”是**数据型规则包**，不是可执行 Python 插件。外部包不能注册新代码、不能执行命令、不能修改服务层；它只能声明额外的检测规则，并与内置规则一起通过 Pydantic 模型、质量门和重复 ID 校验。

## 1. 加载方式

```powershell
$env:CRYPTALOOM_RULE_PACKS = "D:\rules\team-pack;D:\rules\vendor-pack"
cryptaloom rules list --verbose
```

```bash
export CRYPTALOOM_RULE_PACKS="$HOME/rules/team-pack:$HOME/rules/vendor-pack"
cryptaloom rules list --verbose
```

变量值是操作系统路径分隔符分隔的目录列表（Windows `;`，Linux `:`）。每个目录下的所有 `.yaml`、`.yml`、`.json` 文件都会被当作独立 pack 加载。

加载顺序：内置包先加载，外部包按文件名排序后追加。CLI、API、`rules list`、`doctor` 和扫描使用同一个 `build_runtime_registry()`。

## 2. 失败语义

以下任一情况会**启动失败**，不会部分应用：

- 目录不存在或为空；
- YAML/JSON 语法错误或不符合规则包 Schema；
- `min_engine_version` 高于当前 `cryptaloom --version`；
- 外部包与内置包 `rule_pack_id` 相同；
- 两个包声明同一 `rule_id`；
- `api_detection` 规则缺符号、正例、负例、边界例、证据要求、限制或引用；
- `algorithm_registry`/`library` 规则缺对应 payload，或把符号塞进登记规则。

CLI 会以 `error: ...` 和配置错误退出码退出；`serve` 会在绑定端口前失败。这样可以避免“部分规则生效”导致不可复现的扫描结果。

## 3. 最小外部包

```yaml
rule_pack_id: example.python.sha256
rule_pack_version: 1.0.0
description: Example external pack
min_engine_version: 1.0.0

rules:
  - rule_id: example.python.sha256.constructor
    rule_version: 1
    rule_type: api_detection
    language: python
    library: hashlib
    symbols:
      - hashlib.sha256
    match_kind: qualified_call
    semantic:
      algorithm: sha256
      usage: message_digest
      operation: hash_construction
      operation_type: hash
    confidence_requirement: C2
    evidence_requirements:
      - AST_CALL
    limitations:
      - A call to hashlib.sha256 does not prove the digest protects a security decision.
    references:
      - identifier: Python docs
        title: hashlib
        url: https://docs.python.org/3/library/hashlib.html
    tests:
      positive:
        - fixtures/positive.py
      negative:
        - fixtures/negative.py
      boundary:
        - fixtures/boundary.py
```

`tests` 中的路径是相对于 pack 作者的测试仓库；运行时模型只要求声明非空，不会执行或读取这些文件。发布外部包前，作者必须自己运行正例、负例和边界测试。

## 4. 标识符与版本

- `rule_pack_id` 只能是小写字母开头的 `a-z0-9._-` 组合；
- `rule_pack_version` 必须是 `X.Y.Z`；
- `rule_id` 必须全局唯一，建议 `<vendor>.<language>.<algorithm>.<api>`；
- `rule_version` 是整数，规则语义或匹配范围变化时递增；
- `min_engine_version` 只能声明**实际依赖**的最低引擎版本，不要一律写 `99.0.0` 来“锁死”。

## 5. 匹配契约

- Python 检测只允许 `qualified_call`；裸方法名会匹配任意对象，模型会拒绝。
- C/C++ 默认 `call`，需要限定全名时显式写 `qualified_call`。
- 符号必须精确，不能用前缀、正则或模糊匹配。
- 语义必须诚实地写 `unknown`；不要把“构造器”推断成“签名/加密”或“已安全使用”。
- 每条规则必须写明它**不能证明**什么。

## 6. 开发与验证流程

1. 在独立目录创建 pack，并写正例/负例/边界 fixture；
2. 用 `cryptaloom rules list --verbose` 确认规则被加载；
3. 在测试项目上扫描，检查 finding 的位置、参数、证据和限制；
4. 运行内置规则质量测试或自己的 fixture 测试；
5. 在 PR/发布说明中记录 pack id、版本、新增/变更规则、来源和验证日期；
6. 发布时保留旧包，按版本升级；不要直接覆盖已发布版本。

可参考 `tests/unit/test_rule_plugins.py` 中的加载与失败测试。CI 不自动发现外部目录；外部包的测试必须由作者提供。

## 7. 安全边界

- 外部包是数据，不是代码；如果某个需求必须写 Python 逻辑，应该走核心仓库的代码评审和 ADR，而不是插件。
- 不提供远程下载、插件市场或自动更新；用户必须显式设置目录。
- 规则包中的 URL、标题和描述会进入报告，不能包含密钥、客户名或未公开漏洞细节。
- 外部包的发现仍然是静态识别，不产生风险评分、合规结论或运行时证明。
