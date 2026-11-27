# 发布与分发

## 1. 交付物

| 产物 | 内容 | 适用场景 |
|---|---|---|
| `cryptaloom-<version>-py3-none-any.whl` | CLI、API、规则包、构建好的 Web 资源 | 服务器、开发机、CI、脚本化使用 |
| `cryptaloom-<version>.tar.gz` | sdist，含 Web 源码，安装时需 Node 构建 | 发行版打包、审计 |
| `install-scripts.zip` | Windows / Linux per-user 安装与卸载脚本 | 不想用 pip 的用户 |
| `SHA256SUMS` | 上述产物的校验和，只证明完整性 | —— |

wheel 是能力主体。桌面安装包不随 Release 发布：`release.yml` 的 desktop job 关闭，本地可自行构建（见 §4）。三者版本号必须与 `pyproject.toml` 的 `__version__` 一致。

## 2. 发布前检查

1. `scripts/check.ps1`（Linux 用 `check.sh`）全绿：ruff、mypy、pytest 覆盖率 ≥85%、ESLint、tsc、Vitest、Vite build；
2. 在 Linux 上跑一次全量 pytest，确认 POSIX 路径与权限相关用例通过；
3. `scripts/check_docs_links.py --anchors` 通过，文档与产物清单一致；
4. `CHANGELOG.md` 写好对应版本段，`main` 上的未发布改动留在 `Unreleased`；
5. wheel 装进干净 venv，跑 `cryptaloom doctor` 与官方 Demo 扫描。

GitHub Actions 目前未启用，以上检查都在本机执行。发布说明里如实写「未由 CI 验证」，不要在没有实际运行的情况下声称 CI 通过。

## 3. 版本与标签

- 版本号遵循语义化版本，`__version__` 是唯一来源；
- tag 形如 `v1.2.0`，与包版本一致；标签创建后不再移动；
- 当前已发布的是 `v1.1.0`。`main` 上的 1.2.0 工作尚未发布，是否发版按实际内容决定；
- 发布后在 Release 页附产物与 `SHA256SUMS`，写明支持的平台和已知限制。

## 4. 桌面壳

Electron 45.5.0 薄壳可以本地运行（`npm run start --workspace cryptaloom-desktop`）和本地打包（`npm run dist:win` / `dist:linux`），产物写入 `release-desktop/`，已 gitignore。

这些包未签名，Windows SmartScreen 会提示未知发布者；校验和只说明文件完整。它们不作为发布物，也不承诺安装矩阵。要恢复托管打包，先解决 CI 执行额度，再补签名与安装/卸载回归。

## 5. 回滚

发布后遇到阻断问题：把 Release 标为 pre-release，在说明里指出问题版本，修好后发补丁版本。已下发的 wheel 不撤（PyPI 与镜像无法保证撤回），在新版本里说明。桌面安装包不发布，无需回滚。
