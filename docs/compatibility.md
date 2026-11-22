# 兼容性与升级矩阵（v1.0 基线 + v1.1.0 Release 增量）

本页说明 v1.0 发行基线与 v1.1.0 Release 明确支持、明确不支持、以及“外壳可用但引擎受限”的组合。没有在表中列出的组合不因“理论上可以”而被视为已验证。v1.1.0 未改变 DB schema、API 路径或报告契约；新增字段均为附加式。

## 1. 运行时支持

| 组件 | 支持 | 说明 |
|---|---|---|
| Python CLI/API | CPython 3.11、3.12、3.13，x86-64 | CI 覆盖 3.11/3.13；Windows 与 Linux 都是正式目标 |
| Web UI | 由 `cryptaloom serve` 提供的同源页面 | 不需要单独 Node 运行时；浏览器只访问 `127.0.0.1` |
| Windows 10/11 x64 | 正式支持 | 已实测 per-user 安装、扫描、备份恢复、桌面壳启动与卸载（桌面壳安装包自 v1.1.1 起暂停发布，改用 CLI + `cryptaloom serve`） |
| Ubuntu 20.04+ / Debian 11+ x86-64 | 正式支持（CI 为 Ubuntu latest） | Linux 安装脚本由 CI 验证；Electron 包自 v1.1.1 起暂停构建 |
| Windows 7 SP1 x64 | **仅 Electron 外壳（历史包）** | Electron 22.3.27 是最后一个支持 Win7 的 Electron 大版本；官方 Python 引擎要求 3.11+，上游不为 Win7 提供支持。v1.1.1 起不再构建新的桌面安装包，本地保留的 1.0.0 包仍可启动外壳，但不构成完整产品兼容 |
| 更老的 Linux（glibc ≥ 2.17） | **仅 Electron 外壳** | Electron 22 的官方预编译二进制在旧发行版上可启动；CLI 仍要求 Python 3.11+，因此需要发行版提供可用 Python 或单独运行时 |
| macOS | 非正式目标 | 未纳入 CI，不承诺安装包 |

**不要把“外壳可启动”理解为“完整产品已兼容”。**桌面壳必须找到已安装的 CLI 才能扫描；找不到时窗口会显示明确错误和安装说明。

## 2. 版本兼容规则

- **Python 包**：当前 `__version__` 为 `1.1.0`，wheel 文件名与 `cryptaloom --version` 一致；tag `v1.1.0` 严格等于 `v` + `__version__`，Release 已发布。
- **Web 与 API**：Web 资源打包在同一个 wheel 内，必须与同版本 API 一起发布。不要把旧 `dist/` 复制到新 wheel。
- **规则包**：`min_engine_version` 高于当前引擎时拒绝加载；外部规则包与内置包使用同一套 Pydantic 校验和质量门。
- **SQLite**：v1.0 起使用 schema v8，v1.1.x 未变更。启动时执行前向迁移；数据库 schema 高于当前构建时拒绝打开。降级需要先备份，不能把新库直接交给旧版本。
- **GitHub Action**：`v1.1.0` tag 已发布，生产工作流固定到 `@v1.1.0` 或 commit SHA；`@main` 仅用于开发测试。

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

`restore` 会验证 SQLite 完整性、拒绝非 CryptaLoom 数据库、拒绝比当前构建更新的 schema，并在替换前自动创建 `pre-restore-<timestamp>.db`。详见 [CLI 指南](user-guide/cli.md#数据备份恢复与删除)。

## 4. 兼容性自动化证据

| 检查 | 位置 | 结果 |
|---|---|---|
| v7 数据库前向迁移到 v8，项目保留 | `tests/integration/test_v10_compatibility.py` | 通过 |
| v7 备份恢复到 v8 并再迁移 | 同上 | 通过 |
| 旧库升级后 API 可读取项目且版本/schema 正确 | 同上 | 通过 |
| Tauri→Electron 变更后 API 不再声明 CORS | `tests/integration/test_api.py` | 通过 |
| `min_engine_version` 过高拒绝加载 | `tests/unit/test_rule_loader.py` | 通过 |
| 外部规则包加载、缺失目录、重复 pack id 拒绝 | `tests/unit/test_rule_plugins.py` | 通过 |
| wheel 内含 Web UI | `distribution` CI job | 由 CI 每次执行 |
| Linux/Windows 安装脚本往返 | `distribution` CI job | 由 CI 每次执行 |

## 5. 已知不兼容

- Python 3.10 及以下不在支持范围；`pyproject.toml` 的 `requires-python` 会阻止安装。
- Electron 22 已停止上游安全维护。它是 Windows 7 兼容性的唯一选择；v1.0/v1.1.x 通过关闭 Node 集成、启用 sandbox/context isolation、限制导航、CSP 和同源回环加载降低攻击面，但不能消除 Chromium 本身的已知漏洞。现代 Windows/Linux 用户若不需要 Win7，应优先使用浏览器打开本地 Web UI。
- 32 位 Windows 未构建安装包；electron-builder 目标固定为 x64。
- 未签名的 Windows 安装包会触发 SmartScreen；v1.0 起不提供代码签名证书（v1.1.7 仍未签名）。
