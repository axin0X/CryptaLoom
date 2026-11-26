# Contributing to CryptaLoom

感谢参与。本项目对**结论可信度**的要求高于对功能数量的要求：一个可解释的小功能，胜过十个无法追溯的检测规则。

> **命名约定：** 仓库名、Python 包名、CLI、数据库与数据目录、`CRYPTALOOM_*` 环境变量统一使用 CryptaLoom；提交时请保持这些标识一致。

> 当前主线**完成 v1.2.0 开发线**（运行时基线 3.14/26/45.5.0、CBOM 标准化输出、v1.2 质量加固、2026-11-24 检测校准）并完成 **v1.4 Java 支持**（AST/JCA/BC、Maven/Gradle、受控 JAR、独立 benchmark）与 **v1.5 开发者体验**（首次五分钟、官方 Demo、规则校验 CLI、Electron 45.5.0 复核、试用模板）。v1.5 不改变 `__version__`（仍为 `1.2.0`），未发布。发行版本为 `1.1.0`，tag/Release `v1.1.0` 已发布；`v1.2.0` 尚未发布，`v1.3.1–v1.3.4` 因托管 CI 额度耗尽**暂时跳过**；`v1.4` 与 `v1.5` 已完成。Electron 桌面壳的本地运行与本地打包已于 2026-11-24 恢复（[ADR-0019](docs/adr/0019-desktop-shell-local-restored.md)），但托管 CI 与 Release 的打包发布仍暂停，不提交新的 Release。工具能登记项目、执行真实静态扫描、建立资产图、运行独立的 PQC/Guomi 评估、生成双目标迁移计划、在受控条件下记录验证证据，并支持 wheel/安装脚本/GitHub Action/SARIF、外部规则包和数据库备份恢复。**静态资产不等于运行时执行，PQC/Guomi 候选不等于替换指令，单次验证不等于系统安全，计划接受不等于迁移完成，Guomi 候选不等于合规认证。** 请不要提交「看起来能检测」但实际没有证据链的实现，也不要在任何输出中暗示已迁移、已通过合规认证或传统算法当前已被攻破。

---

## 1. 开始之前

1. 阅读 [`docs/development/README.md`](docs/development/README.md)（当前进度、运行时基线、验证门禁与质量证据）；
2. 阅读 [`docs/archive/PROJECT_PLAN_V1.md`](docs/archive/PROJECT_PLAN_V1.md)（历史基准）与 [`docs/PROJECT_PLAN_V2.md`](docs/PROJECT_PLAN_V2.md)（当前阶段）；
3. 阅读 [`docs/README.md`](docs/README.md)（按角色选文档入口）与 [`docs/detection-boundaries.md`](docs/detection-boundaries.md)（可以说什麼）；
4. 按 [`docs/development/environment.md`](docs/development/environment.md) 搭建环境；
5. 查看 [`docs/adr/`](docs/adr/) 了解已定的技术决策，避免重复讨论。

## 2. 环境与命令

完整工具链、脚本开关、执行策略与故障排查见 [`docs/development/environment.md`](docs/development/environment.md)。最短路径：

```powershell
.\scripts\bootstrap.ps1
.\scripts\check.ps1
```

```bash
bash scripts/bootstrap.sh
bash scripts/check.sh
```

提交前必须全绿：ruff（lint + format）、mypy strict、pytest（覆盖率 ≥85%）、ESLint、Prettier、tsc、Vitest、Vite build。具体命令与逐项说明只在环境文档维护。

## 3. 开发规则（强制）

### 3.1 范围

- 一次只做一个已批准阶段/里程碑，不得在 PR 中夹带后续阶段功能；
- 若发现必要的前置依赖，用最小接口或新 ADR 记录，而不是顺手实现；
- 不新增第二套后端语言或替换核心框架，除非先有 ADR。

### 3.2 数据与结论

- 每个发现必须带：证据类型、来源与位置、`scope`、规则 ID 与版本、置信度、发现状态、限制；
- 无法判断时输出 `unknown` / `candidate` / `needs_review`；
- 不得用示例数据、硬编码数字或演示 fixture 冒充真实结果；
- 不得将「发现算法」表述为「存在风险」，也不得将「测试通过」表述为「系统安全」。

### 3.3 规则

- 每条规则必须有正例、负例和边界例；
- `api_detection` 规则缺 `symbols` / 正例 / 负例 / 边界例 / 证据要求时，构造即失败（不要绕过）；
- 规则来源必须可核查；不能核实时不得声明为权威标准；
- 规则版本变更要递增 `rule_version` 并说明原因；
- 提交前运行 `python -m cryptaloom rules validate --fixtures-root .`，并跑 `pytest tests/integration/test_rule_coverage.py`；`rules validate` 只校验声明、质量门、ID 冲突和夹具存在，行为命中仍由测试证明。

### 3.4 跨平台

跨平台编码约定以 [`docs/development/environment.md`](docs/development/environment.md#7-跨平台约定开发时需遵守) §7 为准。PR 中至少确认：路径用 `pathlib`；外部命令用参数数组、`shell=False`；文本 I/O 显式 `encoding="utf-8"`、写入 `newline="\n"`；不新增 WSL/Docker/Git Bash/管理员权限硬依赖；新增行为同时考虑 Windows 与 Linux。

### 3.5 安全与隐私

- 不执行被扫描项目的代码、构建脚本或安装钩子；
- 不在日志、测试、fixture、报告中写入真实密钥、口令、Token、生产证书或客户源码；
- 本地服务默认只绑定 `127.0.0.1`；
- 文件遍历必须有大小、深度、数量上限，并记录截断状态；
- 验证命令的 argv/stdout/stderr 必须先脱敏（临时目录、secret）再截断入库；
- Electron 保持 `sandbox=true`、`contextIsolation=true`、`nodeIntegration=false`，不得为方便而关闭；外部链接与导航必须拦截。

### 3.6 规则包与插件

- 新规则从 [`docs/rules-quickstart.md`](docs/rules-quickstart.md) 与 [`rules/_examples/minimal-python-pack`](rules/_examples/minimal-python-pack/) 的完整模板开始；
- 内置规则改动按 [`docs/rules-authoring.md`](docs/rules-authoring.md#5-版本与评审流程) 的四层版本（引擎/规则包/单规则/数据库）分类；
- 每条规则必须有正例、负例、边界例；`api_detection` 缺 `symbols`/正例/负例/边界例/证据要求时构造失败；
- 规则来源必须可核查；不能核实时不得声明为权威标准；
- 规则版本变更递增 `rule_version` 并说明原因；规则包变更同步 `pack_version`/`min_engine_version`；
- 外部规则包通过 `CRYPTALOOM_RULE_PACKS` 加载，必须复用现有 Pydantic/质量门/重复 ID 校验，不得另开绕过路径；
- 新增或修改规则 pack 后运行 `python -m cryptaloom rules validate --fixtures-root .`、`pytest tests/unit/test_rule_plugins.py tests/integration/test_rule_coverage.py`，并在 PR 中给出命中/未命中样例；
- 规则包发布前按 [`docs/rules-authoring.md`](docs/rules-authoring.md#5-版本与评审流程) 的质量门与回滚步骤执行。

### 3.7 分发与桌面

发布闸门、产物清单与桌面壳边界以 [`docs/release-process.md`](docs/release-process.md) 为准。贡献者必须遵守：

- 桌面壳本地运行/本地打包已恢复，但产物写入 `release-desktop/`（gitignore），不得提交入库；
- **托管打包发布维持暂停**：不要恢复 `release.yml` 的 desktop job、不要依赖它发布，也不要提交新 Release，除非用户明确指令并解决 CI 额度；
- Electron 固定 **45.5.0**；升级 major 必须先更新兼容矩阵/ADR 并做本地实机启动验证；
- 安装包 **unsigned**，`SHA256SUMS` 只描述完整性，不得暗示已签名；
- 桌面壳不得内置或下载 Python 运行时；CLI 发现顺序为 `CRYPTALOOM_BIN` → 平台 venv → PATH；
- 安装/卸载脚本必须支持隔离 HOME/`LOCALAPPDATA` 的往返，`purge` 只能删除校验过的安装根；新发布产物必须进入 `release.yml` 并由 `scripts/checksums.py` 生成校验和。

## 4. 提交流程

1. Fork / 建分支：`feat/<stage>-<slug>`、`fix/<slug>`、`docs/<slug>`；
2. 小步提交，提交信息用祈使句，例如 `add evidence digest normalisation`；
3. 补充或更新测试；规则变更同时更新 fixture 与 `docs/rules-authoring.md`；
4. 更新 `CHANGELOG.md` 的 `Unreleased` 段；
5. 开 PR，填写模板中的检查清单，说明 Windows 实测情况与 Linux CI 依赖；
6. 评审关注点：证据链完整性、误报边界、跨平台差异、隐私默认值。

## 5. 文档要求

- 命令示例必须先给 PowerShell，再给 Bash；
- 不得只给 Linux 命令而让 Windows 用户自行转换；
- 文档与代码不一致视为缺陷，需在同一 PR 修复；
- 新增能力必须同时更新：README 能力表、对应 docs 页面、CHANGELOG。

## 6. 报告问题

- 缺陷与需求用 Issue 模板；
- 安全问题按 [`SECURITY.md`](SECURITY.md) 私下报告，**不要**开公开 Issue；
- 报告时请勿附带真实密钥、证书或客户源码；必要时用合成 fixture 复现。

## 7. 行为准则

参与本项目即表示同意遵守 [`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md)。

## 8. 许可证

贡献内容按 [Apache-2.0](LICENSE) 授权。
