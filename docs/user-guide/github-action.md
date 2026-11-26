# GitHub Action

> **当前状态（2026-11-26）：** `v1.3.1–v1.3.4` 因托管 GitHub Actions 额度耗尽**暂时跳过**；v1.4 Java 支持与 v1.5 开发者体验**不新增 Action 能力**。本文只描述现有 `v1.1.0` composite Action：安装当前仓库 Python 包、扫描并输出 JSON/HTML/SARIF artifact；**不声称**内置 SARIF 自动上传、PR 基线比较、密码资产差异或 v1.3 端到端示例已实现。恢复 v1.3 需项目所有者明确指令并先解决 Actions 额度。

CryptaLoom 提供一个 composite Action：在 runner 上安装当前 Action 仓库的 Python 包、扫描目标仓库，并输出 SARIF 2.1.0、完整 JSON 和自包含 HTML 三份报告。**默认不上传被扫描源码，只上传报告 artifact。** Action 名称、描述、输入/输出名与 artifact 目录均使用 CryptaLoom 拼写。

## 1. 最小工作流

```yaml
name: CryptaLoom
on: [push, pull_request]

permissions:
  contents: read

jobs:
  scan:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: axin0X/CryptaLoom@v1.1.0
        with:
          path: .
          output-dir: cryptaloom-artifacts
      - uses: actions/upload-artifact@v7
        with:
          name: cryptaloom-reports
          path: cryptaloom-artifacts/
```

> 仓库已发布 `v1.1.0` tag/Release；示例固定到 `@v1.1.0`。生产工作流建议进一步固定到 commit SHA，避免 tag 漂移；`@main` 仅用于开发测试。
>
> **可见性边界**：`axin0X/CryptaLoom` 当前是 **private 仓库**。`uses: axin0X/CryptaLoom@v1.1.0` 只能在同一仓库（等价写法 `uses: ./`）或获得该私有仓库访问授权的同账号/同企业仓库中使用；**外部仓库无法引用**。仓库公开后此限制自动解除。外部消费在公开前的替代方案：checkout 本仓库后以 `uses: ./` 运行，或直接安装 Release wheel 后调用 `scripts/ci_scan.py`（见 §5）。

`action.yml` 还提供这些输入：

| 输入 | 默认 | 说明 |
|---|---|---|
| `path` | `.` | 扫描根目录；`project add` 会记录该目录 |
| `output-dir` | `cryptaloom-artifacts` | 三份报告的输出目录 |
| `data-dir` | runner 临时目录 | SQLite 与备份位置；不要放在被扫描仓库内 |
| `name` | 目录名 | 项目显示名 |
| `python-version` | `3.14` | runner 上安装的 Python（要求 ≥3.14） |
| `upload-artifact` | `true` | 是否上传三份报告 |
| `fail-on-scan-failure` | `true` | 扫描状态为 `failed`/`cancelled` 时让步骤失败 |

输出：`project-id`、`scan-id`、`scan-status`、`sarif-path`、`json-path`、`html-path`。

## 2. SARIF 与代码扫描

SARIF 文件可直接交给 GitHub Code Scanning：

```yaml
permissions:
  contents: read
  security-events: write

steps:
  - uses: actions/checkout@v4
  - uses: axin0X/CryptaLoom@v1.1.0
    id: cryptaloom
    with:
      output-dir: cryptaloom-artifacts
  - uses: github/codeql-action/upload-sarif@v3
    with:
      sarif_file: cryptaloom-artifacts/cryptaloom.sarif
```

每条 SARIF 结果的 `level` 固定为 `note`，消息中明确写明“静态识别，不代表运行时执行、风险或合规”。不要把这些 note 改成 error 来制造并不存在的安全结论。

SARIF 的关键字段：

- `tool.driver.rules` 来自 finding 的 `rule_id`；
- `locations.physicalLocation.artifactLocation.uri` 使用仓库相对路径；
- `partialFingerprints["cryptaloomFinding/v1"]` 用于稳定去重；
- `properties` 保留 finding/scan/algorithm/status/evidence 等追溯字段；
- `invocations.executionSuccessful` 反映扫描是否完整；
- run 级 `properties.limitations` 和 `coverage` 说明静态分析与截断边界。

## 3. 扫描状态与退出码

| 扫描状态 | 含义 | Action 行为 |
|---|---|---|
| `completed` | 遍历与解析完成 | 默认继续 |
| `partial` | 有跳过/截断/解析失败 | 默认继续，但报告保留原因 |
| `failed` | 编排失败 | `fail-on-scan-failure=true`（默认）时失败 |
| `cancelled` | 协作取消 | 同上 |

`partial` 不阻止 CI，因为仓库中的生成代码、故意语法错误 fixture 或超大文件都可能造成不完整覆盖；把 partial 当成 completed 才会误导。需要严格门禁时，在后续步骤读取 `steps.cryptaloom.outputs.scan-status` 并显式判断。

## 4. 安全与隐私默认值

- Action 只上传 `output-dir`，不会上传源码树。
- `data-dir` 应放在 `runner.temp`，避免 SQLite 和备份进入 artifact。
- 运行时无遥测，所有报告在本机/runner 生成。
- Action 安装的是当前 Action 仓库版本，并以仓库内 `requirements-dev.txt` 作为 pip constraints，依赖闭包与 CI 锁定一致；生产工作流应固定 tag 或 SHA，不用 `@main`。
- 报告可能包含仓库相对路径、符号名和参数值（已脱敏敏感字面量）。不要把这些报告发布到公开 artifact，除非仓库本身允许。

## 5. 本地等价命令

Action 的扫描逻辑由 `scripts/ci_scan.py` 实现，可在本机复现：

```powershell
python scripts/ci_scan.py --path . --output-dir out --data-dir .\cc-data
```

```bash
python scripts/ci_scan.py --path . --output-dir out --data-dir ./cc-data
```

它接受扫描退出码 0 和 3；只有传入 `--fail-on-scan-failure` 时，`failed`/`cancelled` 才以非零退出。仓库的 `distribution` job 会真实执行该 helper 并校验三份工件；托管 CI 暂停期间需在本机复现同等检查。
