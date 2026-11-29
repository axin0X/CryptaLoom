# 安全、隐私与能力边界

下表是 CryptaLoom 的默认安全取值，以及它给不出结论的场合。一条静态命中、一次通过的测试或一个被接受的任务，都不等于风险、合规或全系统安全。

## 1. 产品能力边界

CryptaLoom 是静态密码资产发现与迁移辅助工具，不是渗透测试、漏洞扫描或合规认证产品。

它能做的是：

- 识别源码中的密码 API 调用、参数、用途、证据强度；
- 建立依赖/资产图，追踪声明与调用；
- 生成 PQC/Guomi 两套独立评估与迁移计划；
- 在用户显式提供工具和输入时执行有限功能验证；
- 导出 JSON/HTML/SARIF 供审计与 CI 使用。

它不做的是：

- 因为发现 RSA/MD5/SHA-1 就断言系统“有漏洞”或“可被攻破”；
- 因为发现 SM2/SM3/SM4 就断言“满足国密合规”或“已通过认证”；
- 把静态命中、依赖声明、二进制特征或配置声明混为一谈；
- 把一次通过的功能测试说成全系统安全、迁移完成或运行时证明；
- 自动改码、自动轮换证书、自动启用混合方案；
- 把“没有发现”当成“没有使用密码学”。

## 2. 数据与隐私默认值

| 项目 | 默认 |
|---|---|
| 源码上传 | 无；全部本地处理 |
| 遥测 | 无 |
| API 绑定 | `127.0.0.1`；公开绑定会打印警告，仍需用户显式选择 |
| API 请求守卫 | `Host` 仅接受回环名；不安全方法拒绝非回环 `Origin` 与 `Sec-Fetch-Site: cross-site` |
| 扫描执行 | 不执行被扫描项目的代码、构建脚本或安装钩子 |
| C/C++ 跨 TU 后端 | 可选 libclang，默认不安装；只解析编译数据库给出的 TU，不构建/链接/运行；跨 TU 索引在独立 worker 进程中解析，每个 TU 独立 `Index`，native crash 不带走主扫描 |
| 外部工具 | 只在用户显式 `--probe-tools` / 验证运行时调用 |
| 网络 | 只允许回环；TLS 握手需要显式 `--authorize-network HOST:PORT` 或 API `network_authorized=true` |
| 日志 | 命令行 argv 和 stdout/stderr 摘要脱敏临时路径与密码；完整日志不入库 |
| 报告 | 包含相对路径、符号和脱敏参数；不包含源码片段全文 |
| Electron | sandbox/contextIsolation，无 Node 渲染器，只加载带 `cryptaloom-ui` 标记的回环页面 |

## 3. 日志与命令脱敏

`validation/adapters/runner.py` 对子进程 argv、stdout、stderr 都执行：

1. 临时目录替换为 `<temp>`；
2. 显式密码/密钥值替换为 `<redacted>`；
3. 超长输出截断，只保留摘要和 digest。

测试 `tests/unit/test_validation_runner.py` 让子进程同时把临时路径和 secret 打到 stdout/stderr，断言摘要中都不出现原文。**这只覆盖验证命令适配器，不代表所有未来日志都自动安全。**

## 4. 文件遍历与资源限制

- `max_depth` 默认 64；
- 单文件默认 2 MiB；
- 单次扫描条目上限 `MAX_ENTRIES_PER_SCAN`；
- 不跟随符号链接；权限错误、编码错误、超大文件、解析失败显式计入 skipped/partial；
- 扫描资源耗尽或取消时落为 `failed`/`cancelled`，不伪造 completed；
- 跨 TU libclang 索引默认最多 4 个 worker，少于 32 个 TU 串行，`--workers 1` 强制串行；每个 TU 仍受 `MAX_CURSORS_PER_TU` 限制，worker 异常只计 `translation_units_failed`；
- 600 文件合成项目的性能基线为串行 4.63 s / 91.8 MB 量级，改遍历逻辑时用 `scripts/benchmark_scan.py` 复测。

这些限制是可用性边界，不是安全沙箱。不要在未隔离的宿主上扫描不可信的大型仓库而不监控资源。

### 4.1 Java JAR 读取限制

`cryptaloom jar inspect` 只读 JAR，不加载 JVM、不执行 class、不落盘解压，也不读取私钥或密钥库。默认上限：archive 64 MiB、20,000 entries、总解压 256 MiB、单 entry 32 MiB、单 class 16 MiB、5,000 classes、压缩比 100、manifest 1 MiB；拒绝绝对路径/盘符/`..`/NUL、symlink、重复 entry、加密 entry 与异常压缩比。高压缩比拒绝整个 archive。字节码命中固定 C1 `BYTECODE_CALL`，不冒充源码 confirmed，也不进入 `scan`/图/报告。解析使用纯 Python `javainspect==1.1.0`，不需要本机 JDK，也不调用 `javap`；选型与威胁模型见 [ADR-0021](decisions.md#adr-0021)。

Maven/Gradle 只读 `pom.xml`、Gradle 声明与可读 lockfile；不执行构建、不下载依赖、不运行插件。Java 源码扫描同样不建跨函数调用图、不展开反射/动态代理。

## 5. 本地 API 与数据生命周期

- 服务只绑回环：`--host` 仅接受 `127.0.0.0/8`、`localhost`、`::1`，其他地址在启动前直接报错退出（退出码 `2`）；`Host` 必须是同一组回环名之一，缺失或外部 Host 返回 403，防 DNS rebinding 与端口误认；
- 无 CORS 响应头。**不要把它单独解释为完整读保护**：CORS 只阻止网页读取跨源响应，不阻止简单请求到达。写操作另由 `Origin` / `Sec-Fetch-Site` 守卫拦截；
- `GET`/`HEAD`/`OPTIONS` 不检查 `Origin`，保留只读与开发工具通路；非安全方法若带外部 `Origin`、`Origin: null` 或 `Sec-Fetch-Site: cross-site` 返回 403；无 `Origin` 的 CLI/curl/TestClient 请求通过；
- 无认证，因此只允许回环访问；远程使用只能走 SSH 隧道或反向代理，且反代必须连接回环地址并把 `Host` 改写成 `127.0.0.1`，否则请求仍会被 403。不要指望改 `--host` 获得远程访问；
- 请求体大小和并发由 uvicorn/Starlette 默认值约束，未做无限流式上传；
- 报告下载来自本地数据库，不加载远程 URL；
- `GET /api/admin/backup` 生成 SQLite 一致性快照供用户主动下载，临时文件在响应后删除；它不改变“无认证”前提，不能公开暴露；
- 清理全部数据不会自动备份；UI 明确提示先下载备份。运行中（`queued`/`running`）的项目删除、清理全部数据（API `clear-data` 与 CLI `data clear`）和备份恢复（API `restore` 与 CLI `data restore`）都返回 409/拒绝执行，不会在后台扫描写入时抽走数据库；CLI 维护命令先回收崩溃遗留的僵尸 `running` 记录，再判断是否仍有活动扫描。

## 6. Electron 桌面壳

已启用：

- `nodeIntegration=false`、`contextIsolation=true`、`sandbox=true`；
- Windows AppUserModelID 与桌面 `appId` 统一为 `io.cryptaloom.desktop`；
- preload 暴露只读 `apiBaseUrl`、平台和版本，以及受限的 `chooseDirectory()`、`quit()`；主进程只接受来自回环 HTTP 页面的调用帧；
- 健康检查解析 JSON，要求 HTTP 200、`status=ok`、`service=cryptaloom` 和非空 `version`；页面还必须包含 `<meta name="cryptaloom-ui" content="1">`，否则显示“Web UI 资源缺失或端口被占用”；
- 阻止窗口导航到非回环 origin；外部 `https` 链接交给系统浏览器；
- 注入 CSP，禁止 object/frame embedding；
- 只终止自己启动的后端进程树，复用已有服务时不杀；
- 不把后端 stderr 写入窗口；调试日志需 `CRYPTALOOM_DESKTOP_DEBUG=1`。

必须披露：

- Electron 运行时为 **45.5.0**（Chromium 156 / Node 24），上游安全维护至 **2027-04-27**；仓库在 `apps/desktop/package.json` 中固定该版本，升级 major 需重新验证桌面壳；
- 本地 API 的 Host/Origin 守卫、健康服务标识、备份与运行中项目删除保护记录在 [ADR-0020](decisions.md#adr-0020)；CORS 头缺失不再是完整读保护的同义词；
- **桌面端可本地运行与打包，安装包不随 Release 发布**（[ADR-0019](decisions.md#adr-0019)、[ADR-0023](decisions.md#adr-0023)）：`npm run start --workspace cryptaloom-desktop` 可运行；`npm run dist:win|dist:linux` 可本地产出自包含安装包，但产物不进入 Release。安装包的 `resources/backend` 是 PyInstaller 冻结的 CLI/API/Web/规则资源，主进程优先启动它；`CRYPTALOOM_BIN` 是显式外部覆盖。`release.yml` 的 `desktop` job 以 `if: false` 关闭，`ci.yml` 的 `desktop` job 只做源码语法检查与 `electron --version` 解析。本地构建同样未签名，需要披露；
- **桌面安装包的信任边界**：冻结后端与 Electron 壳同属一个 per-user 安装目录，没有额外签名校验；安装目录可被当前用户改写，因此不要把不受信任的文件放入 `resources/backend`。安装包未签名时，Windows SmartScreen 会显示未知发布者；`SHA256SUMS-desktop.txt` 只证明文件完整，不证明来源；
- `npm audit` 全量审计仍可能报告 Electron/构建链的中高危公告；升级到 45.5.0 已消除 Electron 22 的 EOL 公告，但不能保证审计为零；
- Chromium 的已知漏洞由上游补丁覆盖；用户应保持在 45.x 安全更新线上，或在 2027-04-27 前完成下一次 major 升级/移除决策；
- 官方 CLI 要求 Python 3.14，仅支持 Windows 10/11 x64 与 Ubuntu 22.04+/Debian 12+；自包含桌面安装包不要求本机 Python，但冻结的是同一 Python 3.14 运行时；Windows 7/8/8.1 与老 glibc 发行版不在支持范围；
- 已构建的历史安装包（1.0.0，Electron 22）未签名，Windows SmartScreen 可能警告；它们不属于当前支持范围，也不再更新。

## 7. GitHub Action

- 默认只上传报告 artifact，不上传源码；
- `data-dir` 必须放在 `runner.temp`；
- SARIF 全部为 `note`，消息明确静态识别；
- Action 以当前仓库代码安装 CLI，生产使用应固定 tag/SHA；
- 第三方 Action（checkout/setup-python/upload-artifact/codeql）仍受 GitHub 供应链安全约束。

## 8. 安全报告

漏洞请用仓库 Security 标签页的「Report a vulnerability」私下提交，不要开公开 Issue。报告中不要附带生产密钥、客户源码或未脱敏扫描输出。
