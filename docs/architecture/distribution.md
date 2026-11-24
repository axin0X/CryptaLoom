# 发布形态与桌面壳架构（v1.0 基线；v1.1.0 Release；v1.2.0 开发线未发布；v1.3 暂缓）

> 当前发行版本为 `1.1.0`；tag/Release `v1.1.0` 已发布，wheel 为 `cryptaloom-1.1.0`。`main` 为 `v1.2.0` 开发线，尚未发布；`v1.3.1–v1.3.4` 因托管 CI 额度耗尽暂时跳过，当前停在 v1.4 之前。桌面壳的本地运行与本地打包已于 2026-11-24 恢复（[ADR-0019](../adr/0019-desktop-shell-local-restored.md)），但托管 CI 与 Release 的打包发布仍暂停：Release 仍不含桌面安装包，也不提交新 Release。

## 1. 三种交付物

| 交付物 | 内容 | 适用场景 |
|---|---|---|
| Python wheel | CLI、API、规则包、编译后的 Web UI、安装脚本 | 服务器、开发机、CI、需要脚本化操作的用户 |
| Electron 安装包 | 仅桌面外壳和 Chromium 运行时 | 希望双击启动本地 UI 的用户 |
| 源码仓库 | 全部实现、测试、构建脚本 | 贡献者与需要审计的用户 |

wheel 是能力主体。Electron 包不是第二套后端，它只负责窗口、进程生命周期和本地 URL 加载。v1.1.0 Release 还附带源码包 `cryptaloom-1.1.0.tar.gz`（sdist）与安装脚本压缩包 `cryptaloom-1.1.0-install-scripts.zip`；后者保留 `install/windows`、`install/linux` 目录结构。桌面安装包不随 Release 发布，但开发者可在本地构建（`npm run dist:win|dist:linux --workspace cryptaloom-desktop`）。

## 2. wheel 资产路径

构建时 `hatch_build.py` 把 `apps/web/dist` 强制包含为 `cryptaloom/web`。运行时 `default_static_dir()` 先找源码树 `apps/web/dist`，再找安装包内 `cryptaloom/web`，并要求存在 `index.html`。这避免发布一个只有 API、打开后 404 的 wheel。

`scripts/package.py` 的输出：

```text
release/
  cryptaloom-1.1.0-py3-none-any.whl
  install/windows/{install.ps1,uninstall.ps1}
  install/linux/{install.sh,uninstall.sh}
  SHA256SUMS
```

wheel 不包含开发依赖、测试 fixture 或本地数据库。

## 3. Electron 外壳

```text
┌─────────────────────────────────────────┐
│ Electron 45 main process                │
│  - single-instance lock                 │
│  - find CLI (env/common/PATH)           │
│  - spawn `cryptaloom serve`          │
│  - poll http://127.0.0.1:8765/api/health│
│  - load http://127.0.0.1:8765/          │
│  - kill owned backend on quit           │
├─────────────────────────────────────────┤
│ renderer (sandbox, contextIsolation)    │
│  - no Node integration                  │
│  - UI/assets served by local CLI        │
│  - API same-origin; no CORS middleware  │
└─────────────────────────────────────────┘
```

关键决策：

- **同源加载**：UI 从 CLI 的 loopback 服务加载，API 与页面同源。API 因此完全移除 CORS 中间件，恶意网站无法读取 `127.0.0.1` 响应。
- **无 Node 渲染器**：`nodeIntegration=false`、`contextIsolation=true`、`sandbox=true`。preload 只暴露只读的 `apiBaseUrl`、平台和版本。
- **导航锁定**：只允许回环 origin 与本地状态页；外部 `https` 链接交给系统浏览器，不在窗口内导航。
- **CSP**：本地 HTTP 响应注入 `default-src 'self'`、`object-src 'none'`、`frame-ancestors 'none'`。
- **进程所有权**：只终止自己 spawn 的子进程树；复用已有服务时退出不杀它。
- **平台基线**：Electron 45.4.1（Chromium 156 / Node 24）只支持 Windows 10/11 x64 与 Ubuntu 22.04+/Debian 12+ 一类现代 glibc 发行版；Windows 7/8/8.1 与更老的 Linux 已移出支持范围。**桌面壳本地运行与本地打包已恢复**（[ADR-0019](../adr/0019-desktop-shell-local-restored.md)）：`npm run start` 可实机运行，`npm run dist:win|dist:linux` 可本地产出安装包；托管 `ci.yml` 只做语法检查，`release.yml` 的 desktop job 保持关闭，不发布桌面包。安装包 unsigned，SmartScreen 可能提示未知发布者；CLI 与本地 Web 继续维护。

若 UI 资源缺失（例如安装了不含 Web 的旧 wheel），外壳显示明确错误页，而不是空窗口。若找不到 CLI，外壳提示安装命令与 `CRYPTALOOM_BIN`。

## 4. 安装脚本边界

Windows 脚本创建 per-user venv、安装 wheel、生成 `bin\cryptaloom.cmd`，可选写用户 PATH。Linux 脚本创建 `~/.local/opt/cryptaloom/venv`，并符号链接到 `~/.local/bin/cryptaloom`。两者都：

- 不请求管理员权限；
- 不修改系统级 PATH；
- 卸载默认保留数据；
- 只在显式 `-PurgeData`/`--purge-data` 时删除数据，并校验目标路径。

Electron NSIS 安装目录故意命名为 `CryptaLoom Desktop`，避免和 CLI 的 `CryptaLoom` 目录互相覆盖。

## 5. 为什么没有内置 Python 运行时

v1.0 的桌面壳不捆绑 Python。内置 Python 会把安装包增加数十 MB，并让桌面安装包承担解释器与依赖的补丁责任。当前方案明确要求先安装 CLI，避免产生“桌面壳安装成功但引擎不可用”的隐性失败。

当前基线要求 **Python 3.14**（Windows 10/11 x64、Ubuntu 22.04+/Debian 12+）。Windows 7/8/8.1 与老 glibc 发行版不再支持；兼容矩阵把“外壳可启动”和“引擎可运行”分开描述，不做合并宣传。

## 6. 构建命令

```powershell
python scripts\package.py --output-dir release
npm run dist:win --workspace cryptaloom-desktop
```

```bash
python scripts/package.py --output-dir release
npm run dist:linux --workspace cryptaloom-desktop
```

Electron 构建必须在目标操作系统上执行；Windows 不能产出可用的 Linux AppImage/deb，反之亦然。产物写入仓库根下的 `release-desktop/`（已被 gitignore）：Windows 为 `CryptaLoom-<version>-win-x64.exe`（NSIS），Linux 为 `CryptaLoom-<version>-linux-<arch>.AppImage` 与 `.deb`。按 ADR-0019，这些产物**仅供本地自用与演示**，不进入 Release，也不由托管 CI 构建；若将来恢复发布，再并入 `release-assets/` 与 `SHA256SUMS`。
