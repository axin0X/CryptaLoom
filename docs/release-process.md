# 发布、交付与桌面壳（v1.1.0 已发布；v1.2.0 开发线未发布；v1.3 暂缓，v1.4/v1.5 已完成）

> 当前状态：最新已发布 tag/Release 为 `v1.1.0`；`main` 开发线 `__version__ = "1.2.0"` 尚未发布。`v1.3.1–v1.3.4` 因托管 GitHub Actions 额度耗尽**暂时跳过**；v1.4.1–v1.4.8 与 v1.5.1–v1.5.5 已完成；v1.5 不改变 `__version__`（仍为 `1.2.0`），不形成 1.3.x 或 1.5.x 版本线。本流程已于 2026-11-22 对 v1.1.0 执行；下面的 `<version>` 为占位符，供后续版本复用。**没有用户明确指令，不得为 v1.2.0 创建 tag、运行 Release workflow 或修改现有 v1.1.0 Release；也不得恢复或触发已暂停的 CI。** 本文合并了原「发布形态与桌面壳」文档的交付形态与桌面壳内容；发布闸门与产物发布以本文为单一入口。

## 1. 三种交付物

| 交付物 | 内容 | 适用场景 |
|---|---|---|
| Python wheel | CLI、API、规则包、编译后的 Web UI、安装脚本 | 服务器、开发机、CI、需要脚本化操作的用户 |
| Electron 安装包 | 仅桌面外壳和 Chromium 运行时 | 希望双击启动本地 UI 的用户 |
| 源码仓库 | 全部实现、测试、构建脚本 | 贡献者与需要审计的用户 |

wheel 是能力主体。Electron 包不是第二套后端，它只负责窗口、进程生命周期和本地 URL 加载。v1.1.0 Release 还附带源码包 `cryptaloom-1.1.0.tar.gz`（sdist）与安装脚本压缩包 `cryptaloom-1.1.0-install-scripts.zip`；后者保留 `install/windows`、`install/linux` 目录结构。桌面安装包不随 Release 发布，但开发者可在本地构建（`npm run dist:win|dist:linux --workspace cryptaloom-desktop`）。

## 2. 发布前闸门

发布负责人必须逐项确认：

- [ ] `src/cryptaloom/__init__.py`、根/Web/Desktop `package.json` 版本一致；
- [ ] `CHANGELOG.md` 有对应版本的 `[<version>]` 段（未发布变更保留在 `[Unreleased]`），`scripts/release_notes.py` 能提取；
- [ ] Python 全量测试、Ruff（lint + format）、mypy、覆盖率闸门（≥85%）通过；当前本地证据：Windows 4,505 passed / 2 skipped、85.86%，Linux 4,502 passed / 5 skipped、85.84%；
- [ ] Web lint/format/typecheck/Vitest（**38**）/build 通过；
- [ ] Playwright 15 条通过；Windows 真实 Electron E2E 1 条通过，Linux 在 Xvfb 下补充启动/退出冒烟（不是仓库内自动化 spec）；
- [ ] `distribution` 与 `desktop` CI job 通过（`desktop` 当前仅做语法/运行时解析检查）；**当前托管 CI 因额度耗尽暂停，此项不能执行，以本地门禁替代并明确记录“未由 CI 验证”**；
- [ ] 检测 benchmark 在 development 与 heldout 上复跑，结果归档到 `docs/reports/benchmarks/`；
- [ ] 真实 OSS 试点报告已更新；
- [ ] 安全边界、兼容矩阵、安装文档与实际产物一致；
- [ ] 工作区无未跟踪构建产物或临时数据库。

## 3. 版本与标签

1. 更新 `__version__`、根/Web/Desktop `package.json` 与 CHANGELOG；
2. 提交 `release: v<version>`；
3. 创建 tag：

```bash
git tag -a v<version> -m "CryptaLoom v<version>"
git push origin v<version>
```

tag 必须严格等于 `v` + `__version__`。`release.yml` 会在发布前校验，不一致直接失败。当前 `__version__` 为 `1.2.0`；最新已发布 tag 为 `v1.1.0`。**v1.2.0 尚未发布；没有用户明确指令，不得创建 tag、运行 Release workflow 或修改现有 v1.1.0 Release。`v1.3.1–v1.3.4` 暂缓，不因跳过 v1.3 而创建 1.3.x tag；v1.4 与 v1.5 已完成，也不创建 1.5.x tag/Release。**

## 4. 构建产物与打包

| Job | 产出 |
|---|---|
| `python-dist` | wheel、sdist、Windows/Linux 安装脚本、`SHA256SUMS` |
| `desktop` Windows | **不发布（ADR-0019）**：历史 1.0.0 为 `CryptaLoom-<version>-win-x64.exe`（NSIS，Electron 22）；当前 Electron 45.5.0 可由开发者本地构建，仅供自用/演示 |
| `desktop` Linux | **不发布（ADR-0019）**：历史 1.0.0 为 AppImage、deb（Electron 22）；当前 Electron 45.5.0 可由开发者本地构建，仅供自用/演示 |
| `publish` | GitHub Release、release notes、wheel/sdist/安装脚本 zip 与顶层 `SHA256SUMS`（安装脚本保留 `install/...` 目录结构） |

桌面壳的托管打包发布自 v1.1.1 起**暂停**，v1.2.0 维持（[ADR-0019](adr/0019-desktop-shell-local-restored.md)）：`release.yml` 的 `desktop` job 以 `if: ${{ false }}` 关闭，`publish` 也不依赖它；`ci.yml` 的 `desktop` job 只做源码语法检查与运行时解析检查，不构建安装包。本地开发可用 `npm run start --workspace cryptaloom-desktop` 运行、`npm run dist:win|dist:linux` 打包，但产物**不进入 Release**。恢复托管发布需用户明确指令、解决 CI 额度并完成签名/校验和策略。

wheel 必须包含 `cryptaloom/web/index.html` 和 assets；发布 workflow 的 `distribution` job 在打包后解压 wheel 校验，否则发布失败。当前托管 CI 暂停，恢复后才执行该校验；本地打包仍需做同等检查。构建时 `hatch_build.py` 把 `apps/web/dist` 强制包含为 `cryptaloom/web`。运行时 `default_static_dir()` 先找源码树 `apps/web/dist`，再找安装包内 `cryptaloom/web`，并要求存在 `index.html`；这避免发布一个只有 API、打开后 404 的 wheel。

`scripts/package.py` 的输出：

```text
release/
  cryptaloom-<version>-py3-none-any.whl
  cryptaloom-<version>.tar.gz
  cryptaloom-<version>-install-scripts.zip
  install/windows/{install.ps1,uninstall.ps1}
  install/linux/{install.sh,uninstall.sh}
  SHA256SUMS
```

wheel 不包含开发依赖、测试 fixture 或本地数据库。

## 5. 安装脚本边界

Windows 脚本创建 per-user venv、安装 wheel、生成 `bin\cryptaloom.cmd`，可选写用户 PATH。Linux 脚本创建 `~/.local/opt/cryptaloom/venv`，并符号链接到 `~/.local/bin/cryptaloom`。两者都：

- 不请求管理员权限；
- 不修改系统级 PATH；
- 卸载默认保留数据；
- 只在显式 `-PurgeData`/`--purge-data` 时删除数据，并校验目标路径。

Electron NSIS 安装目录故意命名为 `CryptaLoom Desktop`，避免和 CLI 的 `CryptaLoom` 目录互相覆盖。

## 6. Electron 桌面壳

```text
┌─────────────────────────────────────────┐
│ Electron 45 main process                │
│  - single-instance lock                 │
│  - find CLI (env/common/PATH)           │
│  - spawn `cryptaloom serve`             │
│  - poll /api/health: status/service/ver │
│  - verify <meta name="cryptaloom-ui">   │
│  - load http://127.0.0.1:8765/          │
│  - kill owned backend on quit           │
├─────────────────────────────────────────┤
│ renderer (sandbox, contextIsolation)    │
│  - no Node integration                  │
│  - UI/assets served by local CLI        │
│  - API same-origin; no CORS middleware  │
│  - Host/Origin guard on mutations       │
└─────────────────────────────────────────┘
```

关键决策：

- **同源加载**：UI 从 CLI 的 loopback 服务加载，API 与页面同源。API 不发送 CORS 头，但这只限制跨源读取；写请求由 Host/Origin 守卫拦截，非回环 Host、外部 Origin 或 `Sec-Fetch-Site: cross-site` 返回 403（[ADR-0020](adr/0020-local-api-guard-and-desktop-lifecycle.md)）。
- **无 Node 渲染器**：`nodeIntegration=false`、`contextIsolation=true`、`sandbox=true`。preload 只暴露只读的 `apiBaseUrl`、平台和版本，以及受限的 `chooseDirectory()`/`quit()`；主进程只接受回环页面帧调用。
- **启动契约**：健康检查解析 JSON，要求 HTTP 200、`status=ok`、`service=cryptaloom` 与非空 `version`；加载后校验页面 `<meta name="cryptaloom-ui">`，避免端口被其他服务占用时误展示。
- **导航锁定**：只允许回环 origin 与本地状态页；外部 `https` 链接交给系统浏览器，不在窗口内导航。
- **CSP**：本地 HTTP 响应注入 `default-src 'self'`、`object-src 'none'`、`frame-ancestors 'none'`。
- **进程所有权**：只终止自己 spawn 的子进程树；复用已有服务时退出不杀它。
- **平台基线**：Electron 45.5.0（Chromium 156 / Node 24）只支持 Windows 10/11 x64 与 Ubuntu 22.04+/Debian 12+ 一类现代 glibc 发行版；Windows 7/8/8.1 与更老的 Linux 已移出支持范围。**桌面壳本地运行与本地打包已恢复**（[ADR-0019](adr/0019-desktop-shell-local-restored.md)）：`npm run start` 可实机运行，`npm run dist:win|dist:linux` 可本地产出安装包；托管 `ci.yml` 只做语法检查，`release.yml` 的 desktop job 保持关闭，不发布桌面包。安装包 unsigned，SmartScreen 可能提示未知发布者；CLI 与本地 Web 继续维护。

若 UI 资源缺失（例如安装了不含 Web 的旧 wheel），或 8765 被其他服务占用、页面没有 `cryptaloom-ui` 标记，外壳显示“Web UI 资源缺失或端口被占用”，而不是空窗口或错误页面。若找不到 CLI，外壳提示安装命令与 `CRYPTALOOM_BIN`。

**为什么没有内置 Python 运行时**：v1.0 的桌面壳不捆绑 Python。内置 Python 会把安装包增加数十 MB，并让桌面安装包承担解释器与依赖的补丁责任。当前方案明确要求先安装 CLI，避免产生“桌面壳安装成功但引擎不可用”的隐性失败。

构建命令：

```powershell
python scripts\package.py --output-dir release
npm run dist:win --workspace cryptaloom-desktop
```

```bash
python scripts/package.py --output-dir release
npm run dist:linux --workspace cryptaloom-desktop
```

Electron 构建必须在目标操作系统上执行；Windows 不能产出可用的 Linux AppImage/deb，反之亦然。产物写入仓库根下的 `release-desktop/`（已被 gitignore）：Windows 为 `CryptaLoom-<version>-win-x64.exe`（NSIS），Linux 为 `CryptaLoom-<version>-linux-<arch>.AppImage` 与 `.deb`。按 ADR-0019，这些产物**仅供本地自用与演示**，不进入 Release，也不由托管 CI 构建；若将来恢复发布，再并入 `release-assets/` 与 `SHA256SUMS`。

## 7. 发布后验证

1. 从 Release 重新下载 wheel 和安装脚本（桌面安装包不随 Release 发布）；
2. 在干净的 Windows 用户目录执行安装、`doctor`、扫描 fixture、导出 JSON/HTML/SARIF；
3. 在干净 Linux HOME 执行安装脚本、`cryptaloom --version`、卸载；
4. 用本地 `npm run start --workspace cryptaloom-desktop`（或本地构建的安装包）验证桌面壳能连接本地服务、关闭后后端退出；这不作为发布产物验收；
5. 核对 `SHA256SUMS`；
6. 用 `uses: axin0X/CryptaLoom@v<version>` 在一个测试仓库运行 Action；发布前只能用 `@main` 做测试，不能当作稳定引用。

## 8. 回滚

- 删除错误 Release 或标记为 pre-release，不覆盖已发布 tag；
- 修复后发新 patch 版本；不要强制移动已公开 tag；
- 若数据库 schema 已升级，回退需恢复发布前备份；
- 在 CHANGELOG 记录回滚原因和受影响产物。

## 9. 签名与供应链

v1.0 起不提供 Windows 代码签名证书，安装包为 unsigned；至 v1.1.0 仍未引入签名。SHA256 校验只能证明下载完整，不能证明发布者身份。后续若引入签名，应新增 ADR，并同步 CI 密钥管理方案；不得把校验和宣传成代码签名。
