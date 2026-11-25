# ADR-0013：以 Electron 22 薄壳替代 Tauri 桌面端

> **部分被 [ADR-0015](0015-electron-runtime-eol-disposition.md) 与 [ADR-0017](0017-runtime-baseline-2026-11.md) 取代（2026-11-22）：** 本 ADR 中“固定 Electron 22.3.27 并由 CI 强制、持续构建 Windows/Linux 包”的结论已失效——CI 不再锁定 Electron 版本，运行时已升级到 **Electron 45.4.1**。薄壳的技术形态（同源加载、无 Node 渲染器、导航锁、CSP、进程所有权）仍然有效；打包发布曾于 v1.1.1 暂停，2026-11-24 由 [ADR-0019](0019-desktop-shell-local-restored.md) 恢复**本地运行与本地打包**，托管发布仍暂停（unsigned）。2026-11-25 的 [ADR-0020](0020-local-api-guard-and-desktop-lifecycle.md) 进一步补齐 AppUserModelID 对齐、健康检查服务标识、页面标记校验与受限目录/退出 IPC。

| 项目 | 内容 |
|---|---|
| 状态 | Accepted（部分被 ADR-0015 取代） |
| 日期 | 2026-11-22 |
| 决策者 | CryptaLoom maintainers |
| 相关阶段 | v1.0 |
| 影响范围 | `apps/desktop`、`apps/web/src/api.ts`、`api/app.py`、CI/release、安装文档、安全边界 |

## 背景

任务书 v1.0 原先要求 Tauri 桌面壳，最新任务书第 918 行改为「基于 Electron 构建轻量级 Web 应用桌面外壳」，并要求兼容 Windows 7 与 Linux 老版本。项目已有可独立运行的本地 FastAPI 服务与 React Web UI；桌面端只需要一个薄壳：启动 CLI 服务、等待健康检查、加载回环页面、退出时清理自己启动的进程。

约束：

- Windows 7 需要仍能启动的桌面外壳；但官方 Python 3.11+ 运行时本身不支持 Win7。
- 不把 Python 运行时、依赖或数据库内置进安装包，避免复制一套不受控的解释器供应链。
- UI 与 API 同源，桌面壳不应引入新的跨域面。
- 安装器必须 per-user、可改目录、卸载默认保留数据。
- 仓库已有 Tauri/Rust 代码，但没有持续维护 Rust 工具链的团队能力，也没有 v1.0 必须使用 Rust 的理由。

## 备选方案

| 方案 | 优点 | 缺点 | Windows/Linux 影响 |
|---|---|---|---|
| A. 保留 Tauri | 二进制小、Rust 安全 | 需要 Rust/Cargo/WebView2 工具链；Win7 WebView2 支持有限；团队维护成本高 | Windows 构建依赖 WebView2；Linux 需要 WebKitGTK 版本匹配 |
| B. Electron 22 薄壳 | 生态成熟；Chromium 自带；Win7 可启动；Node 构建链与 Web 前端一致 | 安装包大；Electron 22 已 EOL；内存占用高 | Windows NSIS 可直接构建；Linux AppImage/deb 覆盖老发行版但 glibc 仍有下限 |
| C. 纯浏览器 + 本地服务 | 零桌面依赖、最小体积 | 没有独立窗口、快捷方式、单实例和进程生命周期管理 | 两平台一致，但不满足“桌面外壳”交付 |
| D. Electron 最新版 | 安全公告覆盖更好 | 不支持 Win7，与明确兼容要求冲突 | Win10+ 可用，Win7 不可用 |

## 决策

选择 **B：Electron 22.3.27 薄壳**，并把“Win7 仅外壳兼容、完整功能仍需 Python 3.11+”作为公开限制。

具体边界：

- 桌面壳不内置 Python、不下载运行时；按 `CRYPTALOOM_BIN` → 平台 venv → PATH 查找已安装 CLI。
- 启动 `cryptaloom serve --port 8765`，健康检查通过后加载 `http://127.0.0.1:8765/`；已有实例复用时不再启动第二个后端。
- 单实例锁；退出只终止自己启动的进程树；不杀用户已有服务。
- `nodeIntegration=false`、`contextIsolation=true`、`sandbox=true`；禁止任意导航、拦截外链、设置 CSP；默认关闭硬件加速以兼容老 GPU。
- UI 与 API 同源，因此移除 API 的 CORS 中间件；API 仍默认只绑定 loopback。
- 删除 `apps/desktop/src-tauri`，避免两套桌面实现并存。

不选 A 的原因：Tauri 需要持续维护 Rust 与系统 WebView 兼容矩阵，Win7 的 WebView2 支持不可靠，且任务书已明确改为 Electron。不选 C 的原因：无法交付独立桌面窗口与进程生命周期。不选 D 的原因：直接违背 Win7 外壳兼容要求；Electron 22 的 EOL 风险通过限制、披露和后续新平台构建选项管理，而不是假装不存在。

## 后果

### 正面

- 桌面构建与 Web 构建共用 Node 工具链；Windows NSIS 与 Linux AppImage/deb 可从同一 `apps/desktop/package.json` 产出。
- 薄壳不复制后端逻辑；CLI/服务仍是唯一能力实现。
- 安全默认值（sandbox、contextIsolation、导航锁、CSP）可测试、可审计。
- Win7 至少可获得外壳启动路径，不必宣称完整功能支持。

### 负面 / 代价

- Electron 22.3.27 已 EOL，可能触发已知安全公告；安装包显著大于 Tauri。
- Win7 上若没有 Python 3.11+，桌面壳只能显示“CLI 未找到”的错误页，不能扫描。
- 老 Linux 发行版的 glibc/图形库仍可能低于 Electron 22 的下限；“支持老版本”不是无条件下保证。
- 安装包 unsigned；SHA256 只证明完整性，不证明发布者身份。
- Chromium 的进程模型比 Tauri 占用更多内存。

### 需要后续处理

- [x] 更新 `docs/compatibility.md`、`docs/user-guide/install.md`、`docs/security-boundaries.md`、`docs/release-process.md`
- [x] CI 校验 Electron 版本固定为 22.3.27，并构建 Windows/Linux 包
- [x] Windows 安装/启动/卸载实测；Linux 构建与安装脚本纳入 CI
- [ ] 评估 Win10+ 独立使用新版 Electron 的构建通道（不在 v1.0 承诺）
- [ ] 评估代码签名证书与供应链签名（不在 v1.0 承诺）

## 验证方式

- `npm run start --workspace cryptaloom-desktop` 在 Windows 实机启动，窗口标题、health 200、首页 200、关闭后后端退出。
- `npm run dist:win` 产出 NSIS，静默安装到 `%LOCALAPPDATA%\Programs\CryptaLoom Desktop`，用 `CRYPTALOOM_BIN` 指向 venv 后启动成功；卸载后目录为空。
- CI desktop job 校验 `main.js`/`preload.js` 语法、Electron 版本、Windows/Linux 构建产物存在。
- 兼容性与限制写入验收报告，不用“外壳可启动”替代“完整功能可用”。

## 参考

- `docs/archive/PROJECT_PLAN_V1.md` 第 912–933 行（v1.0，Electron 要求在第 918 行）
- `docs/release-process.md`
- `docs/security-boundaries.md`
- `apps/desktop/package.json`、`apps/desktop/main.js`
