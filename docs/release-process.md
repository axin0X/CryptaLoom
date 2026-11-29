# 发布与分发

## 1. 交付物

| 产物 | 内容 | 适用场景 |
|---|---|---|
| `cryptaloom-<version>-py3-none-any.whl` | CLI、API、规则包、构建好的 Web 资源 | 服务器、开发机、CI、脚本化使用 |
| `cryptaloom-<version>.tar.gz` | sdist，含 Web 源码，安装时需 Node 构建 | 发行版打包、审计 |
| `install-scripts.zip` | Windows / Linux per-user 安装与卸载脚本 | 不想用 pip 的用户 |
| `SHA256SUMS` | 上述产物的校验和，只证明完整性 | —— |

wheel 是能力主体。桌面安装包不随 Release 发布：`release.yml` 的 desktop job 关闭，本地可自行构建（见 §4）。三者版本号必须与 `pyproject.toml` 的 `__version__` 一致。

本地构建的桌面安装包为 `CryptaLoom-<version>-win-x64.exe` / `-linux-x86_64.AppImage` / `-linux-amd64.deb`，内含冻结的 CLI、API、Web UI 与规则包，并附带 `SHA256SUMS-desktop.txt` 与 `desktop-build.json`。它不是 Release 产物，也不应上传到 Release。

## 2. 发布前检查

1. `scripts/check.ps1`（Linux 用 `check.sh`）全绿：ruff、mypy、pytest 覆盖率 ≥85%、ESLint、tsc、Vitest、Vite build；
2. 在 Linux 上跑一次全量 pytest，确认 POSIX 路径与权限相关用例通过；
3. `scripts/check_docs_links.py --anchors` 通过，文档与产物清单一致；
4. `CHANGELOG.md` 写好对应版本段，`main` 上的未发布改动留在 `Unreleased`；
5. wheel 装进干净 venv，跑 `cryptaloom doctor` 与官方 Demo 扫描；
6. 如交付桌面安装包，再跑一次 `npm run dist:win` / `dist:linux`，并对安装后的应用做启动、内置后端健康检查和卸载回归；安装包未签名时要在说明里明说。

GitHub Actions 目前未启用，以上检查都在本机执行。发布说明里如实写「未由 CI 验证」，不要在没有实际运行的情况下声称 CI 通过。

## 3. 版本与标签

- 版本号遵循语义化版本，`__version__` 是唯一来源；
- tag 形如 `v1.2.0`，与包版本一致；标签创建后不再移动；
- 已发布：`v1.1.0`（2026-11-22）、`v1.2.0`（2026-11-27）、`v1.2.1`（2026-11-28）、`v1.3.2`（2026-11-29）；`v1.3.2` tag 与当前源码树一致；
- 发布后在 Release 页附产物与 `SHA256SUMS`，写明支持的平台和已知限制。

## 4. 桌面安装包

Electron 45.5.0 桌面安装包是**自包含**的：构建脚本先用 Vite 产出 Web UI，再用 PyInstaller 把 CLI、API、Web UI、规则包、CBOM Schema 与 benchmark 状态冻结到 `build/desktop-backend`，最后交给 electron-builder 复制到安装包的 `resources/backend`。安装后不再依赖本机的 Python、CLI 或 `PATH`；桌面主进程优先使用随包后端，`CRYPTALOOM_BIN` 只作为外部 CLI 的显式覆盖。冻结后端默认不含可选 libclang，C/C++ 跨 TU 能力需要另行把该库打进后端或用外部 CLI 覆盖。

在仓库根目录执行（`.venv` 需先 `pip install -e ".[desktop-build]"`，Node.js 26 已安装）：

```powershell
npm run backend:build --workspace cryptaloom-desktop   # 只产出冻结后端
npm run pack --workspace cryptaloom-desktop            # 产出 unpacked 目录
npm run dist:win --workspace cryptaloom-desktop         # NSIS
npm run dist:linux --workspace cryptaloom-desktop       # AppImage + deb
```

产物写入 `release-desktop/`，已 gitignore。`dist:win|dist:linux` 会额外写出 `SHA256SUMS-desktop.txt` 和 `desktop-build.json`；前者是安装包与 blockmap 的校验和，后者记录冻结后端版本、文件数、源码提交与签名配置状态。

这些包未签名，Windows SmartScreen 会提示未知发布者；校验和只说明文件完整，不证明来源。设置 `CSC_LINK` / `CSC_KEY_PASSWORD`（或 electron-builder 支持的证书环境变量）后，electron-builder 会自动签名主程序与安装包；没有证书时构建脚本会明确打印 “unsigned build”。它们不作为发布物，也不承诺双平台安装矩阵。要恢复托管打包，先解决 CI 执行额度，再补签名与安装/卸载回归。PyInstaller 不能交叉编译：Windows 包必须在 Windows 上构建，Linux 包必须在 Linux 上构建。

## 5. 回滚

发布后遇到阻断问题：把 Release 标为 pre-release，在说明里指出问题版本，修好后发补丁版本。已下发的 wheel 不撤（PyPI 与镜像无法保证撤回），在新版本里说明。桌面安装包不发布，无需回滚。
