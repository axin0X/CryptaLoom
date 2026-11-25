# ADR-0020：本地 API 请求守卫、备份与桌面生命周期

- 状态：Accepted
- 日期：2026-11-25
- 相关：[ADR-0005](0005-local-api-and-loopback.md)、[ADR-0013](0013-electron-desktop-shell.md)、[ADR-0019](0019-desktop-shell-local-restored.md)
- 影响范围：`src/cryptaloom/api/`、`src/cryptaloom/storage/repositories.py`、`apps/web/`、`apps/desktop/`、集成/E2E 测试

## 背景

CryptaLoom 的本地 API 默认只绑定回环地址，且没有账号、Cookie 或 token。仅靠“无 CORS 响应头”和“只绑 127.0.0.1”不足以覆盖两类浏览器侧风险：

1. 跨站表单或简单 `POST` 可以发起状态改变请求（例如关闭服务、清理数据），CORS 只限制读取响应，不阻止请求到达；
2. DNS rebinding 可以让恶意页面以攻击者域名访问本机端口，并让浏览器把回环 API 误认为同源。

同时，数据清理前的备份、运行中项目的删除、桌面壳对“本地服务是否真的是 CryptaLoom”的判定，都是此前审计发现的薄弱点。Web 端还缺少跨页面的项目上下文，导致同一项目需要在多个页面重复选择。

## 决策

### 1. 统一 Host / Origin 请求守卫

`api/security.py` 的 `LocalRequestGuard` 在路由前执行：

- `Host` 必须是回环名（`127.0.0.1`、`localhost`、`[::1]`、`::1`）；缺失或非回环 `Host` 返回 403。IPv6 Host 的方括号与端口被显式解析，不靠字符串包含判断。
- `GET` / `HEAD` / `OPTIONS` 不检查 `Origin`，保留只读访问与开发工具的通路。
- 非安全方法若携带 `Origin`，只接受回环 origin（协议为 `http`/`https`，端口不限）；`Origin: null`、外部 origin 返回 403。`Sec-Fetch-Site: cross-site` 同样拒绝。
- 无 `Origin` 的 CLI、curl 与 `TestClient` 请求仍可通过；这不等于“没有认证”，公开绑定仍必须自行加认证和防火墙。

这样既不把本地开发端口（Vite 5173、Playwright 随机端口）误伤，也阻止跨站写请求和 DNS rebinding。GET 响应仍受浏览器同源策略保护；CORS 头依然不发送。

### 2. 健康检查带服务标识

`GET /api/health` 增加 `service: "cryptaloom"`（默认值兼容旧客户端）。桌面壳必须同时校验 HTTP 200、`status=ok`、`service=cryptaloom` 和非空 `version`，避免 8765 被其他服务占用时误判为本地 API。

### 3. 备份是一等数据生命周期能力

新增 `GET /api/admin/backup`：用 SQLite online backup 生成一致性快照，作为 `application/vnd.sqlite3` 下载；临时文件在响应完成后由后台任务删除。默认文件名 `cryptaloom-backup-YYYYMMDD-HHMMSS.sqlite3`。Web 设置页在清理数据前提供“下载数据备份”，并在确认文案中明确清理不会自动备份。

### 4. 运行中项目不能删除

`ProjectRepository.delete` 在事务内检查 `queued` / `running` 扫描；有活动扫描时抛 `ConflictError`，API 返回 409，避免删除项目后后台线程继续写入孤儿记录。项目删除仍允许删除没有活动扫描、只有已完成/失败历史记录的项目。

### 5. 桌面壳身份与受限 IPC

- Windows AppUserModelID 与 `apps/desktop/package.json` 的 `appId` 统一为 `io.cryptaloom.desktop`。
- Web 页面带 `<meta name="cryptaloom-ui" content="1">`；桌面壳加载前验证该标记，并继续校验健康检查，缺失/被占用时显示明确错误页。
- preload 在保留 `apiBaseUrl`、`platform`、`versions` 之外，增加 `chooseDirectory()` 与 `quit()`。主进程只接受来自回环 HTTP 页面的调用帧；目录选择使用原生目录对话框，退出走 `app.quit()`，不在渲染器暴露任意 IPC。
- 目录选择、项目级扫描配置编辑和退出桌面应用均通过已有 API/桌面桥完成，不新增可远程调用的 HTTP 管理面。

### 6. 项目上下文是应用级状态

Web 端新增 `ProjectScopeProvider`，顶栏“当前项目”与资产/PQC/Guomi/迁移/验证/图页面共享选择。选择写入 hash 的 `project` 查询参数，刷新/深链接可恢复；初始化时从 hash 读取，页面仍保留自身的项目选择作为无 Provider/测试环境的回退。

语义边界：

- 资产页严格使用全局选择；“全部项目”就是全部项目，不擅自挑选一个项目。
- 评估/迁移/验证/图页在全局为空时回退到页面本地选择或第一个项目；这与“所有页面共享同一个项目”的强绑定不同，UI 不把它表述为已强制统一。
- 顶栏切换不清理关系图的局部 focus，图页只负责自己的项目选择；这是当前接受的 UX 边界。

## 后果

**得到的好处**

- 跨站写请求、DNS rebinding 与端口误判都有明确的拒绝路径和测试；
- 清理数据前有可下载的一致性备份，运行中项目不会被删除；
- 桌面壳对 UI/服务身份有双重校验，目录选择与退出不再依赖用户手填路径或杀进程；
- 项目上下文在页面间可预期地复用，刷新和深链接不丢失。

**承担的成本**

- `Host` 守卫对反向代理/自定义域名不友好：这类部署必须把 Host 规范为回环名或自行扩展允许集合，本项目仍不推荐公开绑定。
- 备份会短暂占用磁盘空间；大库下载耗时由 SQLite backup 和 HTTP 传输决定。
- 全局项目选择是前端上下文，不是数据库级“当前项目”；API 仍按显式 `project_id` 操作，不能把 UI 状态当作授权边界。
- 关系图在顶栏切换后保留 focus 是已知边界，后续若统一“全局为空=无项目”需要单独调整页面契约。

**明确不做的事**

- 不加 token、Cookie 或内置账号体系来“模拟认证”；
- 不让备份端点在未授权情况下变成远程数据库导出；
- 不把桌面目录选择/退出做成可被任意网页调用的 HTTP 路由；
- 不通过全局选择隐式改变项目归属或扫描目标。

## 相关实现

- `src/cryptaloom/api/security.py`、`api/app.py`、`api/schemas.py`
- `src/cryptaloom/storage/repositories.py`
- `apps/web/src/project-scope.tsx`、`project-scope-context.ts`、`App.tsx`
- `apps/desktop/main.js`、`preload.js`、`apps/web/index.html`
- `tests/integration/test_api.py`、`tests/e2e/v12.spec.ts`、`tests/e2e/electron.spec.ts`
