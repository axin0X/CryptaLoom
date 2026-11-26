# ADR-0022：v1.5 的 Electron 支持复核与 45.5.0 升级

| 项目 | 内容 |
|---|---|
| 状态 | Accepted |
| 日期 | 2026-11-26 |
| 决策 | **保留 CLI + Web + 可选 Electron 薄壳；Electron 从 45.4.1 升级到 45.5.0；核心产品继续不依赖 Electron** |
| 替代/补充 | 补充 ADR-0017、ADR-0019；不改变安装标识、用户数据目录或发布暂停状态 |

## 1. 背景与事实

v1.5.4 要求核对 Electron 当前维护状态、项目使用情况，并在“仅 CLI+Web”“升级 Electron”“移除桌面壳”之间做明确选择。

2026-11-26 核对结果：

- Electron **45** 于 2026-10-20 进入 stable，上游计划支持到 **2027-04-27**；当前 `npm view electron version` 为 **45.5.0**（2026-11-24 发布），属于同一受支持 major 的补丁版本。
- 仓库此前固定 **45.4.1**（2026-11-19 发布），仍在 45.x 支持线内，但不是该线最新补丁。
- 项目中的 Electron 只做三件事：启动已安装的本地 `cryptaloom serve`、健康检查后加载 `127.0.0.1` Web UI、提供受限目录选择/退出 IPC。扫描、规则、数据库、报告、评估、迁移与验证全部在 Python CLI/Web 服务中，**不依赖 Electron**。
- 桌面安装包仍不发布；本地构建为 unsigned；托管 CI/Release 的桌面 job 保持暂停。安装标识（`io.cryptaloom.desktop`、`CryptaLoom`、AppUserModelId`io.cryptaloom.desktop`）和用户数据目录未改变。

## 2. 方案比较

| 方案 | 好处 | 代价/风险 | 结论 |
|---|---|---|---|
| A. 仅保留 CLI + Web，移除 `apps/desktop` | 攻击面最小；不再维护 Chromium/Electron 供应链；CLI/Web 已完整可用 | 失去双击启动、原生目录选择与“关闭即清理”的桌面体验；已有桌面壳历史与文档需归档 | 暂不选。当前桌面壳是可选薄壳，维护成本可控；若未来成为负担再按 ADR 移除 |
| B. 保留 Electron，升级到 45.5.0 | 保持桌面体验；使用当前受支持 major 的最新补丁；同一 major 内升级，破坏面小 | 需要更新 lockfile 并重跑桌面壳验收；仍承担 Electron 供应链与 unsigned 安装包披露 | **选择**。补丁升级不改变 API、安装标识或用户数据目录 |
| C. 保持 45.4.1 不升级 | 零代码改动 | 仍在支持线内，但落后两个补丁；下一次安全更新仍要处理 | 不选。v1.5 是明确的维护复核点，应在还能低成本升级时对齐最新补丁 |

不选“移除桌面壳”的理由不是否认它的成本，而是当前没有证据表明它阻碍核心产品；CLI/Web 的独立运行能力已由常规测试覆盖。若 Electron 45 在 2027-04-27 前无法升级到下一个受支持 major，或桌面壳开始要求破坏安装标识/数据目录的变更，则重新评估移除。

## 3. 安全复核（升级后）

| 检查项 | 现状 | 结论 |
|---|---|---|
| `sandbox` | `webPreferences.sandbox: true` | 保持 |
| `contextIsolation` / `nodeIntegration` | `true` / `false`；渲染器只能通过 `contextBridge` 看到冻结的 `cryptaloomDesktop` | 保持 |
| CSP | 对回环响应注入 `default-src 'self'`、`script-src 'self'`、`connect-src 'self'`、`object-src 'none'`、`frame-ancestors 'none'`；状态页使用 `default-src 'none'` | 保持 |
| IPC | 仅 `choose-directory` 与 `quit`；处理前校验 `senderFrame.url` 必须是回环 HTTP 页面 | 保持 |
| 导航/新窗口 | `will-navigate` 只允许 `BASE_URL` 同源或本地状态页；`setWindowOpenHandler` 一律拒绝 Electron 新窗口，https 链接交给系统浏览器 | 保持 |
| 本地进程 | 只结束自己启动的 `serve` 子进程；Windows 用 `taskkill /T`，Unix 用 `SIGTERM`；单实例锁防止重复壳 | 保持 |
| 安装/数据 | 未改 `appId`、`productName`、AppUserModelId、安装目录或用户数据目录 | 无破坏性变更，无需另行询问 |

## 4. 实施与验证

- `apps/desktop/package.json` 固定 `electron: "45.5.0"`（精确版本，不使用 `^`）；`package-lock.json` 同步为官方 npm registry 的 45.5.0。
- `electron --version` 返回 `v45.5.0`；`node --check apps/desktop/main.js` 与 `preload.js` 通过。
- 真实 Electron E2E（Windows）**1 passed**：1320×880 窗口、`cryptaloom-ui` 页面标记、健康服务标识、preload 桥、设置页与退出 IPC。
- 未做：Linux GUI 实机启动、Windows/Linux 安装/升级/卸载矩阵、安装包签名。它们仍是发布闸门，不阻塞 CLI/Web。
- 桌面发布状态不变：`release.yml` 的 desktop job 保持关闭，不提交新 Release；安装包 unsigned。

## 5. 后续触发条件

1. 2027-04-27 前复核 Electron 46/47 等受支持 major；若无法升级，启动“移除桌面壳”评估。
2. 任何安装标识、用户数据目录、签名或自动更新变更必须先获得用户明确同意。
3. 桌面壳不得成为扫描/CLI/Web 的运行时依赖；核心功能测试不得要求 Electron。

## 6. 参考

- Electron 发布日程：<https://releases.electronjs.org/schedule>
- Electron 45.0.0 发布说明：<https://releases.electronjs.org/release/v45.0.0>
- npm `electron` 版本与发布时间：<https://www.npmjs.com/package/electron>
- 相关 ADR：[0013](0013-electron-desktop-shell.md)、[0015](0015-electron-runtime-eol-disposition.md)、[0017](0017-runtime-baseline-2026-11.md)、[0019](0019-desktop-shell-local-restored.md)、[0020](0020-local-api-guard-and-desktop-lifecycle.md)
