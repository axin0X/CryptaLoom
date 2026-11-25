# apps/web — CryptaLoom 本地工作台

当前版本为 v1.2.0 开发线，提供十个页面（总览 / 项目 / 扫描记录 / 设置 / 密码资产 / PQC 评估 / 国密评估 / 关系图 / 迁移计划 / 迁移验证）。所有数据来自本地 API，**没有 mock 数据、示例数据或占位图表**；历史报告、资产详情、PQC/Guomi 评估、扫描覆盖统计与关系图都能追溯到具体扫描或规则版本。

## 技术栈

| 项 | 说明 |
|---|---|
| React 19 + TypeScript | strict、`noUncheckedIndexedAccess`、`exactOptionalPropertyTypes` |
| Vite | dev/build；仅监听 `127.0.0.1` |
| Vitest + Testing Library | 组件测试（jsdom），用 stub `fetch` 驱动真实渲染 |
| Playwright | 15 条浏览器验收，真实 Python API、真实 SQLite fixture；可选的 1 条真实 Electron 验收 |
| ESLint（flat config）+ Prettier | 类型感知规则、格式统一 |

## 命令

```powershell
npm ci                 # 安装 workspace 依赖（在仓库根执行）
npm run dev            # 本地开发服务器 http://127.0.0.1:5173
npm run lint
npm run format:check
npm run typecheck
npm run test           # 37 个 Vitest 用例
npm run build          # tsc --noEmit && vite build -> apps/web/dist
```

开发时用 `scripts/dev.ps1` / `scripts/dev.sh`：同时启动 API（8765）与 Vite（5173），
`/api` 由 Vite 代理到真实服务——开发时连的就是真数据库。

浏览器验收在仓库根执行：

```powershell
npm run test:e2e:install   # 首次安装 Chromium
npm run test:e2e           # 15 条 Playwright；Electron 用例默认跳过
```

真实 Electron 验收需要本机 CLI 与 Electron：

```powershell
$env:CRYPTALOOM_E2E_ELECTRON = "1"
$env:CRYPTALOOM_E2E_CLI = (Resolve-Path ".\.venv\Scripts\cryptaloom.exe").Path
npm run test:e2e -- tests/e2e/electron.spec.ts
```

它启动 Electron 45 薄壳，断言 1320×880 窗口、页面 `cryptaloom-ui` 标记、健康检查、preload 桥与退出 IPC；仅在桌面环境运行，因此默认不进入常规 E2E。

## 结构

```text
src/
├── App.tsx                  # Provider 外壳 + hash 路由 + 顶栏/侧栏/项目上下文
├── project-scope.tsx        # ProjectScopeProvider，加载项目并持久化全局选择
├── project-scope-context.ts # Context、类型与 hooks（避免 Fast Refresh 警告）
├── api.ts                   # 类型化 fetch 客户端（ApiError、readJson、Blob 下载）
├── desktop.ts               # Electron preload 桥类型与访问器
├── types.ts                 # 与 API 契约对应的类型（含 Health.service）
├── hooks/
│   ├── useAsync.ts          # 加载/错误/重试状态
│   └── useDialogFocus.ts    # 弹窗/抽屉焦点陷阱、Escape、焦点恢复
├── pages/
│   ├── Dashboard.tsx        # 指标卡 + 语言分布 + 最近扫描 + 扫描范围
│   ├── Projects.tsx         # 添加/删除项目、原生目录选择、项目级扫描配置
│   ├── ScanHistory.tsx      # 运行列表 + 详情 + 条目表 + CBOM 面板
│   ├── Settings.tsx         # 主题、运行环境、默认配置、备份、清理、退出
│   ├── Assets.tsx           # 去重资产清单、分页大小、筛选、历史范围、报告导出
│   ├── Pqc.tsx              # 上下文输入、项目级 PQC 评估、候选/未知/来源
│   ├── Guomi.tsx            # 独立国密上下文与评估
│   ├── Migration.tsx        # 双目标比较、计划、人工决定
│   ├── Validation.tsx       # 工具能力、任务运行、证据与报告
│   └── Graph.tsx            # 有界关系图、缩放平移、聚焦邻域
├── components/
│   ├── AssetDrawer.tsx      # 资产详情、证据、复核、图上定位（含焦点管理）
│   ├── ScanConfigFields.tsx # 设置页与项目配置弹窗共享的扫描字段
│   ├── StageNotice.tsx      # 声明“尚未实现/未采集”的提示条
│   ├── StatusBadge.tsx      # 扫描状态徽章
│   └── StateBlock.tsx       # 加载 / 错误 / 空状态
├── main.tsx                 # 入口
├── styles.css               # 浅色/深色主题、响应式、无外部字体或 CDN
├── App.test.tsx             # 应用外壳与页面交互测试
├── pages/*.test.tsx         # 页面级测试
└── test/setup.ts
```

`public/theme-bootstrap.js` 在 React 挂载前读取 `localStorage['cryptaloom.theme']` 或系统偏好并写入 `data-theme`，避免刷新时浅色闪帧；`index.html` 同时带 `<meta name="cryptaloom-ui" content="1">`，供桌面壳校验页面身份。

## 约束（后续版本继续适用）

1. **禁止硬编码统计**：任何数字必须来自真实 API 查询，并显示统计范围；
2. 必须实现空状态、加载状态、错误状态与部分扫描状态；
3. 不得引入示例数据与真实数据混入的视图；fixture 项目必须有 `is_fixture` 标记与 `[FIXTURE]` 提示；
4. 图表必须可解释（数值 + 来源），不允许只给“风险分数”；
5. 本地服务默认绑定 `127.0.0.1`，远程访问需显式配置并提示风险；
6. 不引用任何外部资源（CDN、字体、图标服务）——页面必须离线可用；
7. v0.6 不在浏览器里渲染任意大图：首屏只取 400 节点/800 边，聚焦后取邻域；API 上限 2,000/5,000，报告/图服务仍可能有 4,000/8,000 上限。超过 4,000 节点的浏览器压力尚未验证，不能宣称无限规模可用；
8. 资产页没有“筛选后 CSV”；导出按钮生成的是所选扫描/项目的全量 JSON/HTML 报告；
9. PQC/Guomi 页面只展示引擎返回的候选与未知项，不自动选择参数集、不生成迁移完成状态，也不把证据强度转换成风险等级；
10. 1320×880 是桌面默认窗口；资产表按 986px 最小宽度保证不横向滚动，改变列结构时必须保留该 E2E 断言；
11. 所有弹窗/抽屉必须支持 Escape 关闭与焦点恢复；新增交互控件必须有可访问名称。
