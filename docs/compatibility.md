# 兼容性与升级矩阵

本页说明 1.3.2（2026-11-29 以 `v1.3.2` 发布）与上一版 1.2.1 的支持、不支持，以及「外壳可用但引擎受限」的组合。没有在表中列出的组合不因「理论上可以」而被视为已验证。`v1.3.2` 相对 `v1.2.1` 新增 C/C++ 跨翻译单元调用图、图上限与截断披露修复，并把 `serve --host` 收紧为仅回环；数据库仍为 schema v9。`v1.2.1` 相对 1.2.0 增加了扫描分页/删除、项目编辑、规则校验、备份恢复、批量决策与证据解除；1.2.0 已带 Java 规则与 JAR 检查、CBOM 导出、国密标准目录与证据映射。下表按当前源码树列出。

## 1. 运行时支持

| 组件 | 支持 | 说明 |
|---|---|---|
| Python CLI/API | **CPython 3.14**，x86-64 | `requires-python = ">=3.14"`；Windows/Linux 均已实测 3.14。3.15 暂未纳入支持矩阵（`tree-sitter` 尚无 cp315 wheel，源码安装需 C/C++ 工具链） |
| Web UI | 由 `cryptaloom serve` 提供的同源页面 | 不需要单独 Node 运行时；浏览器只访问 `127.0.0.1` |
| 源码构建工具链 | **Node.js 26 LTS**、npm 11 | `.nvmrc` = 26；仅 `npm ci` / Vite / Vitest / Playwright / Electron 构建需要 |
| Windows | **Windows 10/11 x64** | CLI 已实测 per-user 安装、扫描、备份恢复；自包含 NSIS 已实测静默安装、内置后端启动与卸载 |
| Linux | **Ubuntu 22.04+ / Debian 12+ x86-64** | 2026-11-26 已在 Ubuntu 22.04.5 x86_64 完成源码安装、完整测试与 Electron Xvfb 冒烟；Linux 安装脚本的升级/卸载矩阵未完成。自包含 AppImage/deb 需在 Linux 上构建 |
| Electron 桌面端 | **45.5.0**（Chromium 156 / Node 24），自包含后端 | 上游支持至 2027-04-27。可本地运行与本地打包（ADR-0019/ADR-0023）；安装包不随 Release 发布，未签名，Linux 安装矩阵未做 |
| C/C++ 跨 TU 后端（可选） | libclang 18.1 | 需安装 `cryptaloom[clang]`，且扫描根或 `build/` 下有 `compile_commands.json`；缺失时跨 TU 调用保持 unresolved，不退回同名匹配。跨 TU 索引默认按 TU 多进程解析（最多 4 个进程，`--workers 1` 串行）。桌面冻结后端默认不含该库 |
| macOS | 非正式目标 | 未纳入 CI，不承诺安装包 |

**不要把“外壳可启动”理解为“完整产品已兼容”。** 当前桌面安装包自带冻结后端，安装后即可扫描；只有源码运行或 `CRYPTALOOM_BIN` 显式覆盖时才依赖外部 CLI。内置后端缺失或版本不匹配时，窗口会显示明确错误和安装说明。

## 2. 版本兼容规则

- **Python 包**：源码树 `__version__ = "1.3.2"`，已发布 Release 为 `v1.3.2`（2026-11-29）；上一版为 `v1.2.1`。Java 规则包的 `min_engine_version` 固定 `1.2.0`，旧引擎会拒绝加载。桌面安装包已按 1.3.2 重建（2026-11-29，未签名，`release-desktop/CryptaLoom-1.3.2-win-x64.exe`），随包后端 1.3.2；桌面冻结后端默认不含 libclang，跨 TU 能力需另行打包可选库。
- **Java 运行时**：CryptaLoom **不需要安装 JDK** 即可扫描 Java 源码和 JAR；JAR 字节码由纯 Python `javainspect==1.1.0` 解析，不加载 JVM、不执行 JAR。JDK 24 编译的 class 文件已实测可读；其他 class 版本按字节码库能力为准，解析失败会记录 warning/error 而不中断其他 entry。选型与边界见 [ADR-0021](decisions.md#adr-0021)。
- **Web 与 API**：Web 资源打包在同一个 wheel 内，必须与同版本 API 一起发布。不要把旧 `dist/` 复制到新 wheel。
- **规则包**：`min_engine_version` 高于当前引擎时拒绝加载；外部规则包与内置包使用同一套 Pydantic 校验和质量门。
- **SQLite**：当前源码树与已发布 `v1.3.2`、`v1.2.1` 均为 schema v9，新增 `migration_blocker_closures`；`v1.2.0` 是 v8。启动时执行前向迁移；数据库 schema 高于当前构建时拒绝打开。降级需要先备份，不能把新库直接交给旧版本。
- **GitHub Action**：`v1.3.2` tag 已发布，生产工作流固定到 `@v1.3.2` 或 commit SHA；`@main` 只用于开发测试。按 tag 运行时 Action 只调用该 tag 里的能力。SARIF 自动上传、PR 基线比较与资产差异尚未实现。

## 3. 数据库升级与降级

升级前建议先备份：

```powershell
cryptaloom data backup --output .\cryptaloom-before-upgrade.db
```

```bash
cryptaloom data backup --output ./cryptaloom-before-upgrade.db
```

升级后首次启动会自动迁移，`doctor` 会显示 schema 版本。若必须回退到旧版本：

1. 停止旧/新进程；
2. 保留当前数据库副本；
3. 用升级前的备份执行 `cryptaloom data restore <backup> --yes`；
4. 再启动旧版本。

`restore` 会验证 SQLite 完整性、拒绝非 CryptaLoom 数据库、拒绝比当前构建更新的 schema，并在替换前自动创建 `pre-restore-<timestamp>.db`。详见 [CLI 指南](user-guide/cli.md) 的 `data` 一节。

## 4. 兼容性自动化证据

| 检查 | 位置 | 结果 |
|---|---|---|
| v7 数据库前向迁移到 v8，项目保留 | `tests/integration/test_target_comparison.py` | 通过 |
| v7 备份恢复到 v8 并再迁移 | 同上 | 通过 |
| 旧库升级后 API 可读取项目且版本/schema 正确 | 同上 | 通过 |
| 本地 API 请求守卫（非回环 Host / 跨站不安全方法 → 403，回环开发 Origin 放行） | `tests/integration/test_api.py` | 通过 |
| SQLite 备份下载与活动扫描删除保护 | `tests/integration/test_api.py` | 通过 |
| Tauri→Electron 变更后 API 不声明 CORS，且由 Host/Origin 守卫补足写保护 | `tests/integration/test_api.py` | 通过 |
| `min_engine_version` 过高拒绝加载 | `tests/unit/test_rule_loader.py` | 通过 |
| 外部规则包加载、缺失目录、重复 pack id 拒绝 | `tests/unit/test_rule_plugins.py` | 通过 |
| wheel 内含 Web UI | `distribution` CI job | CI 未启用；本地 wheel 已实测包含 `cryptaloom/web` |
| Linux/Windows 安装脚本往返 | `distribution` CI job | CI 未启用；Windows 已实测 per-user 安装；Linux 安装脚本升级/卸载矩阵未完成 |
| Python 3.14 × Windows/Linux 全量测试 | `python` CI job | CI 未启用；本地 Windows **4,603 passed / 2 skipped**、覆盖率 **85.70%**（2026-11-29，`pytest --cov --cov-fail-under=85`，723.59 s）；Linux **4,600 passed / 5 skipped**、覆盖率 **85.69%**（2026-11-29，Ubuntu 22.04.5 / CPython 3.14.10，同一命令 349.58 s，跳过 3 个 Windows 路径语义、1 个未设 `CRYPTALOOM_POCO_DIR` 的 Poco 回归、1 个 OpenSSL 未提供 ML-DSA-65），见[开发指南](development/README.md) |
| Node 26 LTS 下的 Web/Playwright/Electron 语法检查 | `web` / `playwright` / `desktop` CI job | CI 未启用；本地 Vitest 9 文件 **56 用例**通过，Playwright **37 例**全跑通过（2026-11-29，Node 26.13.1：Web 核心/质量 17 + UI 冒烟 12 + Electron 8）；ESLint、`tsc --noEmit` 与 Vite 构建同版本通过 |
| Java 源码扫描、Maven/Gradle 依赖与 API/报告端到端 | `tests/integration/test_java_e2e.py`、`tests/unit/test_java_*` | 通过 |
| 受控 JAR 元数据/字节码与恶意 archive 负例 | `tests/unit/test_java_jar.py` | 通过（8 用例） |

> GitHub Actions 目前未启用，表中标注 CI 的检查以本地 `scripts/check.ps1` / `check.sh`、全量 pytest 和手工兼容验证为准。

## 5. Java 支持边界

| 能力 | 支持 | 不支持 / 限制 |
|---|---|---|
| Java 源码 | package/import、类型、方法、参数、局部变量、对象创建、方法调用、字符串常量 | 不建跨函数调用图；反射/动态代理/复杂别名不建模 |
| JCA/JCE | Signature、Cipher、MessageDigest、Mac、KeyAgreement、KeyPairGenerator、KeyFactory、SecretKeyFactory、SecureRandom | 动态算法保持 unknown；`Cipher` 方向需同变量 `init` 证明 |
| Provider/BC | Provider 注册/查询、BC/PQC Provider 构造、SM2Signer、SM3Digest、SM4Engine、AESEngine | 仅凭依赖存在不生成 confirmed 资产；自定义 Provider 无法确认时 unknown |
| Maven/Gradle | `pom.xml`、`build.gradle(.kts)`、`gradle.lockfile`/`*.lockfile` | 不执行构建、不下载依赖、不运行插件；Gradle `project(...)`、文件依赖与 version catalog 未建模 |
| JAR | `cryptaloom jar inspect`：Manifest、`pom.properties`、class 字节码常见 JCA/BC 调用 | 不进入 `scan` walker/API/报告；不加载/执行/解压；字节码命中固定 C1 `BYTECODE_CALL`，无源码行号 |

## 6. 已知不兼容

- **Python 3.13 及以下**不在支持范围；`pyproject.toml` 的 `requires-python` 会阻止安装。需要继续使用旧解释器的用户应停留在 `v1.1.0` Release。
- **Python 3.15** 暂不纳入支持矩阵：`tree-sitter==0.26.1` 未发布 cp315 wheel，Windows 上会回退到源码编译并要求 MSVC Build Tools；`requires-python >=3.14` 不会主动阻止安装，但该组合未经 CI 验证。待上游发布 cp315 wheel 后再评估。
- **Node 22 及以下**不再作为源码构建基线；`.nvmrc` 固定 26，`package.json` 声明 `engines.node >= 26`。安装 wheel 的用户不受影响。
- **Windows 7/8/8.1** 不再支持。Electron 45 与 CPython 3.14 均不在这些系统上提供运行时；早期 Electron 22 安装包不属于当前支持范围。
- **老 Linux（glibc < 2.35 左右）** 不再支持。Electron 45 与支持矩阵的目标发行版为 Ubuntu 22.04+ / Debian 12+；早期 Electron 22 包不再更新。
- **Electron 22–44** 不在支持范围；桌面壳只声明 Electron 45.5.0。Electron 45 于 2027-04-27 结束上游支持，届时需要再次升级或移除。
- 32 位 Windows 未构建安装包；electron-builder 目标固定为 x64。
- 未签名的 Windows 安装包会触发 SmartScreen；当前不提供代码签名证书（1.3.2 仍未签名）。
