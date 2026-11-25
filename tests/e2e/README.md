# tests/e2e — 端到端测试

唯一一层**以用户方式**驱动产品的测试：`python -m cryptaloom ...` 真实子进程、真实 HTTP 请求、
真实文件的落盘与删除。当前包含 **24 条 CLI E2E**、**15 条 Playwright 浏览器验收**，以及 1 条默认跳过的真实 Electron 验收（设置 `CRYPTALOOM_E2E_ELECTRON=1` 后启用）。

## 当前内容（v1.4；浏览器用例与 Java 前一致）

`test_cli_workflow.py`：

| 分组 | 内容 |
|---|---|
| 版本与自检 | `--version`、无参数打印帮助、未知命令退出码 2、`doctor` 报告真实数据目录 |
| 项目命令 | `add`/`list`/`remove` 往返、空库提示、重复路径 → 退出码 4、路径不存在 → 2 |
| 扫描与报告 | 真实计数（`files_scanned == 3`）、检测已装配（`assets.available == true`、`measured.findings_total == 0`）、文本/JSON/HTML/写文件报告形态、未知 id → 4 |
| 数据命令 | `path`、`clear` 无 `--yes` 被拒、`clear --yes`、`--purge-file` 真的删掉文件 |
| 服务 | 真实 `serve` 子进程：健康检查、经 HTTP 完成一次扫描、`/api/admin/shutdown` 优雅退出且退出码 0 |

这些用例刻意**不做覆盖率优化**：子进程的覆盖率不会回传父进程，那是 `tests/integration` 的职责。

## 为什么需要这一层

集成测试直接调用 `main()` 和 `create_app()`，即使入口点拼错、`[project.scripts]` 失效、
静态资源挂载路径写错，它们也可能全绿。E2E 恰好只验证这些：

- `python -m cryptaloom` 能跑起来（`__main__` shim 与 CLI 未分叉）；
- `serve` 能真正监听、能被 HTTP 打到、能优雅退出；
- 数据目录通过 `--data-dir` / `CRYPTALOOM_DATA_DIR` 生效，且不碰用户真实数据。

## 约定

- 每个用例使用独立临时数据目录，绝不读写开发者本机数据库；
- HTTP 客户端用 `http.client` 直连 `127.0.0.1`，忽略代理环境变量；
- 端口通过 `socket.bind(("127.0.0.1", 0))` 探测空闲端口，避免冲突；
- 子进程一律有超时；`serve` 在 `finally` 里终止，测试失败也不留僵尸进程；
- 只通过公开接口（CLI 参数、HTTP 路由）断言，不导入内部对象。

## 标记与运行

```bash
pytest tests/e2e -q              # 只跑端到端
pytest -m "not e2e" -q           # 跳过端到端（本地快速循环）
```

CI 全量运行（Windows + Linux × Python 3.14）。

## 平台说明

两个平台都跑。E2E 里唯一与平台相关的是路径与符号链接语义，其余逻辑跨平台一致；
若将来引入平台特定行为，必须在该平台上单独断言而不是跳过。

## v0.6 Playwright 真实浏览器验收

`v05.spec.ts` 不停留在 mock：运行器启动隔离的 FastAPI/SQLite 与 Vite 服务，夹具项目包含
25 个不同的 SHA-256 调用点，随后实际执行搜索、算法/操作筛选、分页、详情抽屉、批量复核、
JSON/HTML 下载、图过滤与局部展开、算法节点到资产清单的深链接、Dashboard 刷新，以及
PQC 上下文提交与逐资产评估。PQC 用例确认 SHA-256 的 `no_unconditional_replacement`、
HNDL 不适用、迁移状态仍为未开始，并从结果进入资产抽屉核对来源与 Guomi 未评估状态。
JSON 报告还会被重新解析，核对 25 条资产、accepted 状态和 PQC 评估；HTML 必须可离线打开且不含脚本。

`v12.spec.ts` 覆盖本轮收口：1320×880 下资产表不横向溢出、全局项目选择跨页面生效、
项目级扫描配置编辑、项目增删（含活动扫描冲突路径由集成测试覆盖）、设置页 SQLite 备份下载、
主题首帧、抽屉焦点陷阱/Escape/焦点恢复。

`electron.spec.ts` 默认 `test.skip`，仅在本机桌面环境设置 `CRYPTALOOM_E2E_ELECTRON=1` 后启动真实 Electron 45 薄壳，断言 1320×880 窗口、页面标记、健康服务标识、preload 桥与退出 IPC。托管/无头 CI 不启用。

```powershell
# Windows PowerShell；首次运行先下载浏览器
npm run test:e2e:install
npm run test:e2e
```

```bash
# Linux / macOS
npm run test:e2e:install
npm run test:e2e
```

运行器只操作临时目录，结束后清理它启动的进程；不会读写用户默认数据库。CI 在
Windows 与 Linux 上分别执行同一组浏览器用例，失败时上传截图、trace 和 HTML 报告。

## v1.0 起

- 真实开源样例项目的端到端扫描 + 报告导出；
- 更多浏览器与更大规模图的可交互性能验收。
