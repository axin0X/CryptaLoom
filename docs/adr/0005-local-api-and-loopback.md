# ADR-0005：本地回环 API + 同构 CLI

> **2026-11-25 补充：** [ADR-0020](0020-local-api-guard-and-desktop-lifecycle.md) 在本文“回环默认值 + 无认证”的基础上增加 Host/Origin 请求守卫：非回环 Host 与跨站不安全方法返回 403，健康检查带 `service=cryptaloom`，并补齐数据库备份与活动扫描删除保护。本文关于“无 CORS 头等于任意网页不能读取”的简化表述以 ADR-0020 为准；CORS 只限制读取，不阻止跨站写请求。
>
> **打包补充（v1.1.7 起）：** wheel 已通过 `hatch_build.py` 包含 `cryptaloom/web`，不再只提供 API；源码树仍优先使用 `apps/web/dist`。§5 的历史描述保留为 v0.1 决策背景。

- 状态：Accepted（由 ADR-0020 补充）
- 日期：2026-11-20
- 相关：PROJECT_PLAN §9、§11.1；ADR-0004

## 背景

v0.1 要同时提供命令行和网页界面。两者看到的数据必须一致，且都必须满足 §11.1 的隐私边界：

- 工具默认不联网，不上传任何代码或元数据；
- 没有账号体系，也没有"远端服务"这个概念；
- 被扫描的代码可能包含未公开的算法实现，泄漏后果由用户承担。

一种常见做法是让 Web UI 直接读写数据库（同进程桌面壳）。另一种是做一个真正的服务端 + 客户端分离。

## 决策

**FastAPI 应用 + 只绑定回环地址的本地 HTTP 服务**，CLI 与 Web UI 共用同一套 service 层。

### 1. 只有一个能力实现，两个入口

`services/` 层（`ProjectService`、`ScanService`、`build_summary`）是唯一实现。`cli/main.py` 和 `api/app.py` 都只是薄适配器：

| 能力 | CLI | HTTP |
|---|---|---|
| 注册项目 | `cryptaloom project add <path>` | `POST /api/projects` |
| 扫描 | `cryptaloom scan <project_id>` | `POST /api/projects/{id}/scans` |
| 报告 | `cryptaloom report <scan_id>` | `GET /api/scans/{id}` |
| 清库 | `cryptaloom data clear --yes` | `POST /api/admin/clear-data` |

**API 不能比 CLI 多做事**。这条约束是可验证的：`tests/integration/test_api.py` 与 `tests/integration/test_cli.py` 覆盖同一组操作，任何一侧新增能力都会让另一侧显得不完整，从而在评审中被发现。

### 2. 默认绑定 `127.0.0.1`，公开绑定必须显式且告警

`serve` 的 `--host` 默认 `127.0.0.1`。用户改成 `0.0.0.0` 时，CLI 在启动前打印：

```
WARNING: binding to 0.0.0.0 exposes project metadata and scan results to the network.
CryptaLoom has no authentication. Use 127.0.0.1 unless you understand the risk.
```

不阻止，但必须说出来。`is_loopback()` 显式识别 `localhost`、`::1`、`[::1]`、`127.*` 与 `0:0:0:0:0:0:0:1`——不靠"字符串里有没有 127"这种巧合。

放弃的做法：加一个 token 认证。在没有账号体系、没有 TLS、没有用户模型的前提下，token 只会让"其实没有防线"这件事看起来像有防线。诚实的做法是默认不可达 + 明确告警。

### 3. 域异常 → HTTP 状态码的单一映射

`api/app.py` 用一组 `exception_handler` 把域异常翻译成状态码，路由里不写 `try/except`：

| 异常 | 状态码 | 含义 |
|---|---|---|
| `NotFoundError` | 404 | 项目 / 扫描不存在 |
| `ConflictError` | 409 | 路径已注册、扫描已终结、未知设置键 |
| `ConfigurationError` | 400 | 路径不存在、不是目录、设置值形状非法 |
| 其他 `CryptaLoomError` | 400 | 其余可预期的域错误 |
| `StorageError` | 500 | 数据库不可用 |

好处是 CLI 与 API 对同一个失败给出同一个**语义**（CLI 映射到 0/1/2/3/4 退出码），且新增路由不会忘记处理错误。

### 4. 崩溃恢复在启动时完成

`create_app()` 一建立就调用 `scan_service.recover_interrupted()`：上一次进程被杀掉留下的 `queued`/`running` 行被标记为 `failed` 并写明原因。UI 因此永远不会显示一个"永远跑不完的扫描"。

### 5. 静态资源：找到就挂，找不到就说清楚

`default_static_dir()` 在源码检出里找 `apps/web/dist`；wheel 安装没有这个目录，此时 API 单独运行，CLI 打印如何构建前端。不把前端构建产物塞进 Python wheel——那会让 Python 版本与前端版本互相绑死，且体积翻倍。

## 后果

**得到的好处**

- 一套逻辑，两个入口，不会漂移；
- 开发时 UI 通过 Vite 代理 `/api` 打到真实服务（`scripts/dev.sh` / `dev.ps1`），不是 mock；
- 生产/日常使用时 `cryptaloom serve` 同时提供 API 和已构建的 UI，单进程单端口；
- 服务可以被 curl 直接驱动，脚本化不需要额外工具。

**承担的成本**

- 需要处理端口占用（用户可 `--port`）；
- 无认证，因此必须坚持回环默认值——这是一条**不能靠代码自动保证**的纪律，只能靠告警 + 文档 + 评审；
- 前后端各有一套类型定义（`core/models.py` 与 `apps/web/src/types.ts`），需要人工同步；v0.2 若接口继续变复杂，再考虑从 OpenAPI 生成。

**明确不做的事**

- 不做多用户/多租户；
- 不做远程扫描（"扫一下这台机器上的代码"是把工具变成服务的分界线，不在本项目范围内）；
- 不引入前端状态管理库：四个页面 + `useAsync` 已经够用。

## 相关实现

- `src/cryptaloom/api/app.py`、`api/schemas.py`
- `src/cryptaloom/cli/main.py`（退出码约定见模块 docstring）
- `apps/web/vite.config.ts`（`/api` 代理）
- `tests/integration/test_api.py`、`tests/integration/test_cli.py`、`tests/e2e/test_cli_workflow.py`
