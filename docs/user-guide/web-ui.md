# 网页界面使用指南

> **适用范围。** 本页对应 1.3.2 源码树（2026-11-29 已随 `v1.3.2` 发布），扫描分页/删除、项目编辑、规则校验、备份恢复、桌面壳修复与跨 TU 标记均已包含。Java 源码命中出现在资产与报告页，JAR 字节码检查只在 CLI `jar inspect`，不进 Web。

界面由本地 API 提供，默认地址 **http://127.0.0.1:8765/**。它不是云端应用：所有数据在
本机数据库里，Web 页面本身不发起任何外部请求，也没有遥测；桌面壳的版本检查是独立的外部请求（见[安装指南](install.md#desktop-install)）。

> **当前版本的一条硬规则**：页面所有数字都来自本机 SQLite 中的真实扫描、findings、图和去重资产。
> 原始命中与跨扫描去重资产分开统计；命中不代表运行时执行，`confidence` 是证据强度而非风险等级。
> PQC 评估按资产用途和可选上下文生成候选，但候选不是替换指令、不自动选择参数集，
> `migration_status` 始终为 `not_started`。Guomi 是独立 profile：固定
> `compliance_claimed=false`，SM2 按用途拆分，候选必须人工决定。迁移计划并列保留两套
> verdict，混合方案只生成评审任务、不能自动启用；计划接受/拒绝只是人工决定记录，不是迁移完成。
> 验证页从计划派生任务，展示真实工具能力、固定模板、命令与输入版本；单个测试通过只适用
> 于记录的环境和用例，证据升级还需要完整迁移后扫描证明目标资产已迁移。
>
> 资产页支持搜索、七类筛选、排序、分页、批量复核、详情和报告导出；PQC 与 Guomi 页分别支持独立上下文与
> 项目级评估；迁移计划页支持双目标比较、任务 DAG、人工决定与报告下载；迁移验证页支持工具探测、任务运行、
> 证据查看、跨扫描比较与 JSON 报告；扫描记录页支持记录分页、详情条目/命中分页、SARIF 下载与旧记录删除；
> 规则页支持规则包/规则清单与运行时一致性校验；图页支持类型/关系过滤与局部展开。
> `depends_on` 只表示清单声明，不能显示成“已使用”；协议过滤没有数据时明确说明运行时证据尚未采集。
> 证书、TLCP 静态配置与外部工具探测目前只在 CLI 显式提供。

---

## 两种启动方式

### 日常使用（单端口，界面已构建）

```bash
cd apps/web && npm run build     # 只需一次，或前端代码变更后
cryptaloom serve              # http://127.0.0.1:8765/
```

`serve` 会先找源码树 `apps/web/dist`，再找 wheel 内嵌的 `cryptaloom/web`；两者都不存在时只提供 API 并在控制台说明。wheel 已包含 Web 资源，源码构建仍优先生效。

### 开发（热更新）

```bash
bash scripts/dev.sh          # Linux/macOS
.\scripts\dev.ps1            # Windows
```

同时启动 API（8765）与 Vite（5173）。打开 **http://127.0.0.1:5173/**，`/api` 请求由
Vite 代理到真实服务——开发时连的就是真数据库，不是 mock。

`--api-only` 只起 API；`--web-only` 只起前端。

---

## 页面结构

侧边栏按“工作台 / 资产与评估 / 迁移与验证 / 系统”分组，共十一页；路由仍是 hash 形式（`#/projects`），因此深链接在静态文件服务下直接可用，不需要服务端重写规则。

顶栏显示当前分组、面包屑、**“当前项目”全局选择器**、本地服务在线状态和主题切换。全局选择写入 hash 的 `project` 查询参数，刷新与深链接可恢复；选择后资产、PQC、Guomi、迁移计划、迁移验证和图页面默认跟随。选择“全部项目 / 各页面分别选择”时，资产页展示全部项目，评估类页面保留自己的项目选择（全局为空时回退页面本地选择或第一个项目，并在表单内显式提示正在使用回退项目）。总览页汇总全部项目、不受该选择影响，选择器在总览页禁用并说明原因。带 `?project=` 的资产深链接（如从评估页“查看资产”跳转）会在进入资产页时把该项目写入全局选择，列表与抽屉落在同一项目。

在线状态每 15 秒请求一次 `/api/health`，要求 HTTP 200、`status=ok` 且 `service` 为 `cryptaloom`（旧服务无该字段时兼容为空）；侧栏与顶栏分别显示绿色在线、红色离线或检查中，不再静态显示“本地工作区”。

### 1. 总览（`#/dashboard`）

四张指标卡 + 四个分布面板（按算法、用途、操作、密码库）：

| 指标 | 来源 | 说明 |
|---|---|---|
| 扫描项目 | `COUNT(projects)` | 已登记目录数；fixture 项目带 `FIXTURE` 标记 |
| 当前资产（最新检测扫描） | `crypto_assets` 当前清单 | 最近一次检测扫描仍存在的资产，不等于 findings 行数 |
| 历史资产 / 全部记录 | `historical_total` / `stale_total` | 删除源码后不再计入当前资产，可通过显式范围查看 |
| 待复核 | `crypto_assets.review_status=needs_review` | 含 unknown 的资产不能被直接接受 |
| 最近扫描 | `scans.recent[0]` | 来自 `/api/summary`，显示状态、开始时间（UTC）与扫描 ID；无扫描时明确为空 |

- **分布**：按算法、用途、操作和密码库查询真实资产；空结果显示“暂无资产统计”，不填示例数据。
- **统计范围**：展示累计扫描文件/字节，并明确这是跨全部扫描的工作量，不是去重项目文件数。
- **检测与扫描记录**：单独展示原始命中、confirmed/candidate/degraded；与去重资产不混用。
- **迁移状态**：PQC 与 Guomi 评估在独立页面运行，各自有独立规则包；迁移计划与迁移验证（含前后扫描证据）都在同一套项目数据上运行。总览不自动轮询，点击“刷新”重新查询数据库。

### 2. 资产（`#/assets`）

- 项目选择、文本搜索，以及算法/用途/操作/库/置信度/发现状态/复核状态筛选；支持白名单排序、升降序和分页。每页可选 10/25/50/100 项，默认 10 项。
- 表格为 8 列：勾选、算法/用途、文件/模块、密码库、PQC、Guomi、发现/复核、操作；PQC 列显示规则结论、暴露分类与候选算法，Guomi 列显示独立结论、暴露、SM2 用途与国密候选。
- 1320×880 桌面窗口下资产表按 986px 宽度排布，实测内容列不出现横向滚动；更窄窗口仍可能出现列内换行，但不改变字段语义。
- 勾选后可批量接受、驳回或标记待复核；批量驳回与标记待复核会先弹出确认，说明将覆盖所选资产已有的人工复核结论；非法的 unknown 状态转换由 API 返回冲突，不会静默成功。表头全选框在本页部分勾选时显示半选态。
- 支持“当前资产 / 当前 + 历史”范围切换；历史资产保留证据与复核决定，但默认统计只算当前。
- “详情”抽屉按“结论—证据—上下文—限制—PQC 迁移评估—国密适配评估”展示参数、规则包/规则/版本、脱敏摘要、候选前提与影响、风险因素、unknown、人工复核和来源；PQC 抽屉明确标注使用**默认空上下文**，不继承 PQC 页面填写的业务上下文。协议显示“未采集”，不把依赖清单当作协议证据。Guomi 抽屉固定显示 `compliance_claimed=false` 与 SM2 用途。抽屉打开时焦点进入首个控件，Tab/Shift+Tab 循环，Escape 关闭并把焦点还给触发按钮。
- 切换项目会关闭旧项目抽屉；切换排序或升降序会回到第一页；批量复核失败会显示错误且不产生未处理的 Promise 拒绝。
- 从图节点打开时使用 `#/assets?project=...&asset=...` 精确定位；复核失败会显示在固定抽屉内。
- “导出 JSON/HTML”导出的是**当前项目最新扫描的完整报告**（含全量资产清单），不是当前筛选结果的 CSV；筛选后 CSV 尚未提供。若最新扫描是 `failed`/`cancelled`，报告会明确标注资产来自项目当前权威基线，而不是该扫描的快照。

### 3. PQC 评估（`#/pqc`）

- 选择项目并填写可选上下文：数据保密年限、迁移周期、部署协议、性能约束、签名/公钥/密文尺寸上限；留空不会填默认值。
- 点击“运行评估”调用真实 `POST /api/projects/{id}/assessments/pqc?limit=50&offset=0`，显示规则包版本、上下文来源与摘要、完整结论分布和分页后的逐资产结果；切换项目会清空旧评估。每页响应携带资产快照指纹 `snapshot_digest`；翻页时若指纹变化（期间有新扫描写入），页面显式警告“当前页与先前页来自不同快照”，并提供“重新加载第一页”。
- 每行展示规则、暴露分类、候选算法与标准参数集、前提/尺寸待验证项、风险因素、unknown、人工复核和版本化来源；可跳到精确资产抽屉（抽屉使用默认上下文，并明确提示）。
- `migration_status` 始终显示“尚未开始”；没有候选不等于已安全，SHA-2/AES/ChaCha20/HKDF/BLAKE2/`not_applicable` 明确显示 `no_unconditional_replacement`，MD5/SHA-1 进入 needs_review 并注明是传统强度问题而非 PQC 替换。
- 请求失败（400/404/422/503）显示服务端错误，不渲染假数据。Guomi 由独立页面评估，不复用 PQC 结论。
- 深链接：`#/pqc?project=prj_...`。

### 4. Guomi 评估（`#/guomi`）

- 选择项目并填写可选上下文：部署协议、目标运行时（gmssl/tongsuo/openssl/other/unknown）、密钥管理约束、数据格式约束；留空不会填默认值，缺失进入 unknown。
- 点击“运行评估”调用真实 `POST /api/projects/{id}/assessments/guomi?limit=50&offset=0`，显示独立规则包 `cryptaloom.guomi.policy`、上下文摘要、`status=evaluated` 与 `compliance_claimed=false`。与 PQC 页相同，翻页时比对 `snapshot_digest`，快照变化会显式警告并可一键回到第一页。
- 每行展示 Guomi verdict/exposure、SM2 用途（signature/key_exchange/public_key_encryption/certificate）、候选、interface/certificate/protocol/key_management/data_format 五类影响、unknown、人工复核和版本化来源；可跳到精确资产抽屉。
- “国密标准与控制项证据”面板自动加载 `GET /api/standards/guomi`，折叠展示 22 条标准的编号、名称、角色、状态、生效日期与官方来源；选择第三级或第四级后调用 `POST /api/projects/{id}/assessments/guomi-evidence?level=3|4`，显示控制项总数、状态计数、证据引用、限制与人工复核，并固定标注“合规声明：否”。切换项目会隐藏旧项目报告，避免把上一个项目的证据当成当前结论。
- 候选固定 `requires_manual_decision=true`，页面不自动选参数集、不声称已合规；规则包不存在或无法解析时显示错误，不回退到 PQC 结论。
- 证书/TLCP 配置/工具探测不在 Web 上传；控制项证据面板只使用当前项目资产，证书与 TLCP 证据仍需用 `assess guomi --certificate/--tlcp-config/--probe-tools`。
- 深链接：`#/guomi?project=prj_...`。

### 5. 迁移计划（`#/migration`）

- 选择项目、profile（`pqc+guomi` / `pqc` / `guomi`）、两套独立上下文和计划版本；“运行双目标比较”只读评估，不写计划；“生成迁移计划”调用 `POST /api/projects/{id}/migration-plans` 并落库。
- 比较区对每个资产并列显示 PQC 与 Guomi 两列原始 verdict、候选、未知项，固定展示候选/接口/证书/协议/密钥管理/数据格式/部署 7 维差异、共同前置、冲突（blocking/review）、unknown 与混合方案限制；页面明确写“不合并 verdict”。
- 计划区显示规则包、输入摘要、状态、资产/任务/冲突计数、拓扑任务表（目标/阶段/类型/依赖/阻塞/有效状态/决定）；每项任务可展开规则追溯与资产来源。统计卡的“证据未解除 / 已解除”只统计证据类阻塞（不含 `manual_decision`）。
- 任务表加载完整计划快照的任务状态（按 500 条/页循环取完 `task_states`），筛选作用于全量任务，表格每页 50 条并显示“第 x / y 页 · 筛选后 N / 共 M 个任务”；翻页或改筛选会清空当前选择、证据表单与批量确认。
- “任务决策与证据”面板逐个列出未解除证据：`protocol_proof` 可引用同任务下通过的协议握手运行或提交人工声明；`unknown_fact` / `conflict` 只能人工声明（≥ 10 字，附负责人）。已解除项显示来源（验证运行/人工声明）、负责人、时间与声明，可撤销。提交调用 `POST .../blockers/{blocker_id}/close`，撤销调用同路径 `DELETE`。
- 任务表上方“批量决策”复用同一组任务目标/资产筛选，不再维护独立的批量范围；面板与确认框显示“筛选后的 N 条（共 M 个任务）”，一次写入接受或拒绝，提交前要求勾选“覆盖这些任务已有的决策”，写入后重新加载计划并显示累计决策数。
- 决策表单提交 `PUT .../tasks/{task_id}/decision`，记录 accept/reject、理由、负责人、状态；拒绝必须 `not_applicable`，接受不能 `not_applicable`。提交成功提示会保留，不因刷新计划而清空。`done` 仍会被未解除证据或未满足依赖压回 `blocked`。
- JSON/HTML 报告链接直接下载 `cryptaloom-{project}-plan-v{version}.{ext}`；影响范围图用 SVG 展示资产—组件/库/协议/来源—任务关系，最多 120 节点，超出显示截断提示。
- 没有项目时页面仍可用：列表为空，运行评估会显示“无法连接本地服务：offline”（无本地服务时）或服务端错误，不渲染假数据。
- 深链接：`#/migration?project=prj_...`。

### 6. 迁移验证（`#/validation`）

- 选择项目、计划版本并加载：页面显示验证计划摘要（六态任务计数与证据计数）、测试范围声明、限制，以及每项任务的目标、模板、状态、证据状态、运行次数和原因。
- 任务表支持目标/模板搜索、测试状态筛选、证据状态筛选和每页 50 条分页；筛选作用于整份验证计划，分页标题显示筛选后/总数。
- “跨扫描比较”面板读取项目最近 100 次扫描，选择 before/after 后调用 `POST /api/projects/{id}/validation/compare`，展示 migrated/remaining/uncovered/new/removed、覆盖是否完整及限制；不完整覆盖不会被渲染成“全部迁移”。
- 工具能力卡显示 OpenSSL/GmSSL/Tongsuo/liboqs 的 `available`/`missing`/`error`、版本、可执行路径、签名/KEM 算法与支持的测试类型；“刷新探测”重新执行版本/能力探测，不假定工具已安装。
- 选择任务后显示运行面板：适配器选择、可选 before/after 扫描、TLS 握手任务的网络目标与 SNI 输入；页面明确说明未填写授权目标时不会建立任何连接。
- 运行后显示输入版本/摘要、检查项、命令 argv（临时路径与密码已脱敏）、退出码、输出摘要与 digest、测试范围、比较计数、日志 digest 与限制；失败或 `partial` 不会被渲染成通过。
- 工具缺失时任务显示 `not_applicable` 及原因；`--adapter` 显式指定不可用工具时页面显示 API/配置错误，不伪造命令或检查。
- JSON 报告链接下载 `cryptaloom.validation-report/v1` 文件，包含计划、运行、工具能力、范围与限制。
- 深链接：`#/validation?project=prj_...`。

### 7. 关系图（`#/graph`）

- 按项目、节点类型和边关系过滤；节点/边总数与匹配数分别展示，截断状态可见。节点类型新增“函数”，关系过滤含 `defines`、`calls_function`、`propagates_crypto_context`、`uses_asset`。
- 首屏请求 400 节点 / 800 边（后端分页上限 2,000 / 5,000）；点击节点只请求 `focus + depth` 的局部邻域，因此不会一次性渲染整张 8,000 节点上限的图。
- 点击节点后，当前节点属性与边证据位置在下方展示；函数节点显示语言/类型、签名摘要、源码路径与起止行、参数数量、返回类型、解析限制、本函数的未解析/歧义/外部调用点数及未决原因摘要，边证据表显示关系、起止节点名称、证据类型、路径/行号、调用点数量与限制原因；C/C++ 跨 TU 调用边额外显示“跨 TU”徽标，画布对应边以短虚线区分；本版本没有源码查看器。
- 选中函数节点时显示“调用影响”面板：通过“查看调用者 / 查看被调用者 / 查看双向影响”三个快捷按钮切换方向，并可选择 1–6 层深度；只沿已解析调用边返回局部调用链，并展示实际深度、节点/边数、截断状态、邻域内 unresolved/ambiguous 调用点数量、函数到资产的边及资产深链接。方向不会混用，非函数节点不显示该面板；调用边列表中跨 TU 边同样带“跨 TU”徽标。
- 资产节点提供“打开资产”精确抽屉深链接；算法节点保留“在资产清单中查看”。重叠边按 `(relation, source, target)` 合并并显示条数。协议过滤为空时说明运行时/协议证据尚未采集；证书节点同样未采集。

### 8. 项目（`#/projects`）

上半部是“添加项目”表单：

- **项目目录（绝对路径）**：必填。相对路径在工作目录里能解析，但界面要求绝对路径以避免歧义。桌面端可用“选择目录”调用原生目录选择器；浏览器中该按钮禁用，需手填绝对路径。
- **显示名称（可选）**：留空则用目录名。

提交后由服务端校验：目录不存在 → 400；是文件而非目录 → 400；已登记 → 409。错误原文直接显示在表单下方，不做美化，便于对照 CLI 输出。添加成功后刷新全局项目列表并选中新项目。

下半部是项目列表，每行提供“开始扫描”“编辑”“配置”“删除”：

- “开始扫描”把任务投到后台线程，然后自动跳到**扫描记录**页跟踪进度；
- “编辑”打开项目身份弹窗，可改显示名称与根目录。名称不能为空；根目录必须是已存在的目录。项目已有任何扫描记录时根目录输入被锁定并说明原因——旧 findings/assets 是对旧目录的观测，改根路径会把它们错误重标到新目录；需要换目录时新建项目或删除旧项目。弹窗打开时先读取项目详情与扫描记录，读取未完成时保存按钮禁用；根路径重复返回 409。
- “配置”打开项目级扫描配置弹窗，复用全局配置字段（额外排除目录、最大深度、单文件大小、跟随符号链接、遵循 `.gitignore`），保存走 `PUT /api/projects/{id}/scan-config`，只影响该项目后续扫描；打开弹窗时同样启用焦点循环和 Escape 关闭；
- “删除”需要确认；若项目有 `queued` / `running` 扫描，API 返回 409，页面显示“有活动扫描”的错误，必须先等扫描结束或取消；删除当前选中项目后会清空全局选择并刷新列表。

### 9. 扫描记录（`#/scans`）

左侧是运行列表（状态徽章 + 项目 + 开始时间 + 文件数），右侧是选中运行的详情：

- 运行列表读取 `GET /api/scans/page`，每页 50 条，显示“第 x / y 页 · 匹配 N / 共 M 次扫描”；可按项目过滤，列表带项目列。没有“最近 100 条”截断，旧记录也能翻到。
- 状态、开始/结束时间、扫描器版本；提供当前扫描的 JSON/HTML/SARIF 报告下载；
- 统一覆盖统计：`eligible`（含 manifest）/`scanned`/`parsed`/`parse_failed`/`unsupported`/`skipped`/`excluded`/`truncated`，以及 confirmed/candidate/unknown/degraded 分开的命中状态与规则加载/评估数；与 JSON/HTML/SARIF 报告同源。旧版本扫描没有 `files_unsupported`/`findings_unknown`，界面当前按 0 展示（已知限制），应解读为“未记录”，不能当作确认为零；
- 符号、调用与传播统计直接读取本次扫描记录：`symbols_total` 与 Python/C/C++/Java 分语言符号数，`call_sites_total/resolved/ambiguous/unresolved/external`、分语言解析数、`call_graph_edges` 与传播事实唯一/冲突数；旧扫描缺字段显示“—”，不补零。统计与 API、CLI、JSON/HTML 报告同源，页面不重新计算；
- `错误` 与 `提示` 两个分组（有内容才显示）；
- **条目表**：按类型（`source` / `manifest` / `excluded_dir` / `skipped` / `error`）列出扫描实际看到的路径、语言、大小；条目按 50 条分页，标题显示匹配数/总数，不再只显示前 200 条；
- **密码语义命中表**：从 `/api/scans/{id}/findings` 读取，按 50 条独立分页，标题显示匹配数/总数；展示位置、算法/用途/操作、参数、证据类型、置信度/状态、判定依据与限制。`needs_review` 与「静态分析无法证明运行时执行」会直接显示，不折叠。构造器显示 `operation=configuration`；熵源/TLS 上下文的算法显示 `not_applicable`，两者都不应被误读为 `unknown`。

列表每行有“删除”。只允许删除终态、且不是项目最新一次 `completed`/`partial` 扫描的旧记录：最新完整扫描是项目资产和图当前基线的来源，删掉会让当前资产失去可追溯来源；`queued`/`running` 与受保护记录显示禁用及原因。删除会移除该扫描的 entries、findings 和图构建，项目去重资产/图节点保留，但资产或图节点中指向该扫描的 `first_seen`/`last_seen` 来源将不再可解析。删除不可撤销。

状态徽章的含义与 CLI 一致：`completed` 是完整遍历，`partial` 是有损覆盖，二者颜色不同，
不应被读成"差不多"。

页面每 1.5 秒轮询一次正在运行的扫描；扫描不会因为关掉页面而中断（它在服务端线程里跑），
但服务进程退出会让它变成 `failed`（下一次启动时标记）。`completed`/`partial` 只在 entries、findings、图和资产投影全部写完后才出现；finalisation 失败会把扫描落为 `failed`，不会提前显示完成。

### 10. 规则（`#/rules`）

- 显示当前进程已加载的规则包表（包 ID、版本、规则数）与规则详情表；规则详情支持按规则 ID/算法/库/符号搜索，以及按语言筛选。
- “运行时一致性校验”调用 `POST /api/rules/validate`，展示 `ok`、检查时间、启用/规则/符号统计、未解析算法引用、未解析库引用，以及各规则包计数。
- 校验只针对当前进程已加载的注册表：YAML schema、重复 ID 与引擎版本在加载时已强制；外部规则包不会因为点击校验而自动启用或重新加载。规则编辑与夹具校验仍走 CLI `cryptaloom rules validate`。

### 11. 设置（`#/settings`）

**界面主题**：浅色/深色卡片选择，只保存在本机 `localStorage['cryptaloom.theme']`。首帧由 `theme-bootstrap.js` 在 React 挂载前写入 `data-theme`，因此刷新或重新打开窗口不会先闪浅色再切深色。

**运行环境**（只读）：版本、Python 版本、平台、数据目录、数据库路径、schema 版本；桌面端额外显示桌面应用版本、Electron/Chromium/Node 版本与本地服务来源（桌面壳启动或复用外部服务）；可一键复制数据目录。桌面端还提供“关于”“使用帮助”“检查更新”：更新只检查 GitHub Releases 并提示打开 Release 页，不自动下载或安装。

**默认扫描配置**：新建项目时使用的默认值——最大深度、单文件大小上限、是否跟随符号链接、是否遵循项目内 `.gitignore`（默认开启）、额外排除目录。保存走 `PUT /api/settings`，非法值（例如 `max_depth: 0`）会被拒绝并回显原因，不会写进数据库。进程池的 `workers` 是单次扫描参数，当前只在 CLI `scan --workers` 暴露；Web UI 使用默认 `0`（文件分析自动，最多 8 进程；启用 `compile_commands.json` + libclang 时跨 TU 阶段另开最多 4 进程，少于 32 个 TU 仍串行）。

**数据与服务**：

- **下载数据备份**：调用 `GET /api/admin/backup` 下载 SQLite 一致性快照（`cryptaloom-backup-*.sqlite3`），包含项目、扫描、证据、评估、计划和设置；临时快照在响应完成后删除。
- **从备份恢复**：浏览器选择一个备份文件上传，调用 `POST /api/admin/restore?confirm=true`。请求体是原始 SQLite 字节，不是服务器路径，因此不能借恢复接口读取主机任意文件；上限 512 MB。有 `queued`/`running` 扫描时返回 409；恢复前自动写 `data_dir/backups/pre-restore-*.db`，恢复失败返回 400 并给出该快照路径。成功后会重新加载页面，不自动重启服务。
- **清理全部数据**：需要显式确认，清空项目/扫描/设置后保留 schema；确认文案明确“不会自动备份”，要求先下载备份。有 `queued`/`running` 扫描时返回 409，须先取消扫描，避免后台写入抽走数据库。
- **关闭服务**：浏览器中调用 `POST /api/admin/shutdown` 请求本机服务优雅退出；桌面端识别到桥接后，按钮变为“退出桌面应用”，确认后调用受限 IPC `cryptaloom:quit` 真正退出。若桌面壳复用了外部 `cryptaloom serve`，退出桌面不会停止该服务；只有桌面壳自己启动的服务会一并停止。普通关闭窗口只是隐藏到托盘，不停止服务。
- 桌面端项目表单的“选择目录”走 `cryptaloom:choose-directory` 原生目录选择器；浏览器不启用该按钮。

顶部有一条**隐私默认值**说明：仅绑定 127.0.0.1、无认证、不上传源代码、无遥测。无认证的补偿是 Host/Origin 请求守卫，而不是 CORS 头。

---

## 数据从哪来，边界在哪

```
文件系统 ──遍历──> scan_entries ──COUNT/SUM──> /api/summary ──> 总览范围
         └─解析─> findings ──跨扫描聚合──> crypto_assets ──> 资产页 / 总览 / 报告
                    │                            ├─asset_findings──> 详情证据
                    │                            ├─PQC 规则包 + 上下文──> PQC 页 / 报告（只读，不回写）
                    │                            └─Guomi 规则包 + 上下文──> Guomi 页 / 报告 / 资产列（只读，不回写）
                    ├─双目标比较 + 规划规则包──> migration_plans / migration_plan_decisions──> 迁移计划页 / 路线报告
                    ├─验证任务派生 + 工具探测 + 固定模板──> validation_runs──> 迁移验证页 / 验证报告
                    ├─原始命中统计──────────────────────────> 总览检测块
                    └─图构建──> graph_nodes / graph_edges ──> 图页 / 报告
```

没有中间层估算或生产示例数据。数据库为空时显示空态；两次扫描会增加累计工作量和原始命中，
但同一调用点只保留一个去重资产。报告读取的是**截至所选扫描**的 findings 快照，不是生成时的最新项目清单；图若来自更晚扫描会显式 warning。

相关只读接口：

| 接口 | 内容 |
|---|---|
| `GET /api/summary` | 总览数字，分别包含原始命中 `assets.measured` 与去重资产 `asset_inventory` |
| `GET /api/assets/summary` / `GET /api/assets` | 资产分布与搜索/筛选/排序/分页清单 |
| `GET /api/assets/{asset_id}` / `PUT /api/assets/review` | 资产详情（含默认上下文 PQC 与 Guomi 评估）与批量人工复核 |
| `POST /api/projects/{project_id}/assessments/pqc` | 以可选上下文运行项目级 PQC 评估；支持 `limit`/`offset`，不写数据库；响应含资产快照指纹 `snapshot_digest`（Guomi 评估同） |
| `POST /api/projects/{project_id}/assessments/guomi` | 以可选 Guomi 上下文运行独立项目级评估；支持 `limit`/`offset`，不写数据库，证书/TLCP/工具证据仅 CLI |
| `GET /api/standards/guomi` | 22 条国密标准目录（编号、角色、状态、日期、官方来源） |
| `POST /api/projects/{project_id}/assessments/guomi-evidence?level=3` | 只读 Control/Evidence 映射；只用项目资产，不接收文件路径，固定 `compliance_claimed=false` |
| `PATCH /api/projects/{project_id}` | 修改 `name` / `root_path`；名称不能为空，根目录必须存在且为目录；项目已有扫描时改根目录返回 409 |
| `POST /api/projects/{project_id}/assessments/combined` | 以 `profile` + 两套上下文运行双目标比较；支持 `limit`/`offset`，不写数据库 |
| `POST/GET /api/projects/{project_id}/migration-plans` | 生成/列出不可变迁移计划版本；同版本不同输入返回 409 |
| `POST /api/projects/{project_id}/migration-plans/{plan_version}/decisions/batch` | 对显式任务列表批量写入同一决定（单事务）；任一任务不属于本计划返回 404，拒绝必须 `not_applicable` |
| `POST/DELETE /api/projects/{project_id}/migration-plans/{plan_version}/tasks/{task_id}/blockers/{blocker_id}/close` | 解除/撤销解除一个证据阻塞；`validation_run` 只接受同任务的通过协议握手运行，`manual` 需 ≥ 10 字声明与负责人；不满足返回 422/409 |
| `GET /api/projects/{project_id}/graph/impact/{node_id}?direction=callers\|callees\|both&depth=1..8` | 函数调用影响查询：只沿已解析 `calls_function` 边，返回节点/边、实际深度、截断、邻域内 unresolved/ambiguous 与资产边；非函数节点 400，不存在 404 |
| `GET /api/validation/tools?refresh=` | 探测四种可选工具的版本/能力；缺失、版本失败、列表不可读显式降级 |
| `GET /api/projects/{project_id}/validation-plans/{plan_version}` | 验证计划视图：任务、六态/证据计数、工具卡、范围与限制 |
| `POST /api/projects/{project_id}/validation-plans/{plan_version}/tasks/{task_id}/run` | 运行一个验证任务；可带 adapter、before/after 扫描与显式网络授权 |
| `GET /api/projects/{project_id}/validation-plans/{plan_version}/runs` | 列出该计划版本的运行记录；`GET /api/validation-runs/{run_id}` 读取单条完整证据 |
| `GET /api/projects/{project_id}/validation-plans/{plan_version}/report` | 下载 `cryptaloom.validation-report/v1` JSON |
| `POST /api/projects/{project_id}/validation/compare` | 比较两次真实扫描的资产差异；拒绝相同扫描 ID |
| `GET /api/scans/{scan_id}/report?format=json\|html\|sarif\|cbom&limit=N` | 可下载的 JSON/HTML/SARIF/CBOM 报告；`limit` 限制 findings 导出量并写入截断标记 |
| `GET /api/scans/page?project_id=&limit=50&offset=0` | 扫描记录分页：`total` 为全部扫描，`matched` 为项目过滤后的条数；每项附 `deletable` 与 `delete_block_reason` |
| `DELETE /api/scans/{scan_id}` | 删除终态旧扫描；最新 `completed`/`partial` 或 `queued`/`running` 返回 409；同时删除 entries、findings 与图构建 |
| `GET /api/scans/{scan_id}/entries?limit=&offset=` | 扫描条目分页；`total`/`matched` 用于导航，覆盖 source/manifest/excluded/skipped/error |
| `GET /api/rules` | 规则包与规则清单（与 `cryptaloom rules list --json` 同源） |
| `POST /api/rules/validate` | 校验当前进程已加载注册表：`ok`、统计、未解析算法/库引用与规则包计数；不重新加载外部包 |
| `GET /api/admin/backup` | 下载 SQLite 一致性快照；文件名 `cryptaloom-backup-YYYYMMDD-HHMMSS.sqlite3`，响应完成后删除临时文件 |
| `POST /api/admin/restore?confirm=true` | 上传原始 SQLite 字节恢复数据库；上限 512 MB，活动扫描 409，恢复前写 `pre-restore-*.db` |
| `GET /api/health` | 健康检查；返回 `status=ok`、`service=cryptaloom` 与非空 `version` |
| `GET /api/scans/{scan_id}/findings` | 某次扫描的命中条目，可按状态/语言/规则过滤与分页。`total` 是整次扫描的条目数，`matched` 是过滤后的条目数——分页要用 `matched`。`counts` 额外给出 `by_operation` / `by_usage`；每条 finding 含 `operation`、`parameters`、`semantic_basis`、`unknown_fields`、`evidence_types` 与 `limitations` |

---

## 安全与隐私

| 项目 | 当前行为 |
|---|---|
| 网络暴露 | 默认只绑 `127.0.0.1`；改绑其他地址 CLI 会告警 |
| 请求守卫 | `Host` 必须是回环名；不安全方法带非回环 `Origin` 或 `Sec-Fetch-Site: cross-site` 返回 403；`GET` 不检查 `Origin`，但 CORS 仍阻止跨源读取响应 |
| 认证 | 无（因此默认不可从网络访问）；公开绑定必须自行加防火墙/反向代理认证 |
| 遥测 | 无 |
| 外部请求 | Web 页面本身无外部请求：不加载 CDN、字体与图标本地化。桌面壳独立检查 GitHub Releases（仅提示更新，不自动下载） |
| 源代码上传 | 无。数据库只存路径、语言、大小，不存文件内容 |
| 命中内容 | 只存片段摘要（`sha256:` + 摘要）与长度，不落原文；语义字段只保留可证明的参数值和短表达式，敏感参数不保留源表达式；`limitations` 与 `degraded` 随行保存 |
| 扫描写入 | 只写用户数据目录，绝不写入被扫描目录 |
| 符号链接 | 默认不跟随；指向根目录外的链接被拒绝并记录 |
| 数据删除 | 运行中项目拒绝删除（409）；清理全部数据与扫描记录删除都不可撤销；清理前可下载备份，但清理本身不自动备份 |
| 扫描记录删除 | 只允许终态旧记录；最新 `completed`/`partial` 是项目资产基线来源，拒绝删除；删除前二次确认 |
| 备份恢复 | 只接受浏览器上传的原始 SQLite 字节，不接受任意服务器路径；上限 512 MB；活动扫描 409；写 pre-restore 快照后才替换 |

---

## 常见问题

**页面显示"无法连接本地服务"**
`serve` 没启动，或端口不是 8765。看终端输出里的 `api` 那一行。

**打开是 404 或空白**
`apps/web/dist` 不存在，且 wheel 内也没有 `cryptaloom/web`。源码检出的处理方式是在 `apps/web` 里 `npm run build` 后重启 `serve`；开发时用 `scripts/dev.sh`。

**1320 宽的桌面窗口里资产表还横向滚动吗**
正常不会。资产表按 986px 最小宽度排布，1320 窗口内容区约 1016px；Playwright 在 1320×880 下断言 `.table-scroll` 的 `scrollWidth` 不超过 `clientWidth`。若用户缩放页面或改用更窄窗口，仍可能出现横向滚动或列内换行。

**清理数据后能恢复吗**
只有事先下载了“数据备份”才能恢复；清理前不会自动生成备份。备份是 SQLite 快照，可在设置页“从备份恢复”上传，也可用 `cryptaloom data restore` 恢复；不要拿扫描项目目录当备份。

**为什么删不掉最新一条完整扫描**
最新 `completed`/`partial` 扫描是项目当前资产与图的基线来源；删掉它会让资产失去可追溯来源。先跑一次新的完整扫描，或用它之前的旧记录；非终态扫描需先取消。

**关闭桌面窗口后服务还在吗**
默认关闭窗口只是隐藏到托盘，服务继续运行；托盘菜单“退出”或设置页“退出桌面应用”才会退出。若桌面壳复用的是外部 `cryptaloom serve`，退出桌面不会停止该服务。

**数字一直不变**
总览不自动刷新（避免数据库被无意义轮询），点右上角"刷新"。扫描记录页对进行中的任务会自动轮询。

**扫描卡在"进行中"**
服务进程被强杀过。下次启动 `serve`（或任何 CLI 命令）时，遗留的运行会被标记为
`failed` 并写明 `interrupted: ...`。这是有意设计——不留永远转圈的记录。
判定依据是记录里的 `worker_pid`：**只有拥有它的进程确实不在了才会标失败**，另一个仍在工作的
进程不会被误判。

**能不能用手机/另一台电脑访问**
不能。`--host` 只接受回环地址，绑 `0.0.0.0` 会在启动前直接报错，因为**没有认证**：同网段任何人
都能读你的项目路径和扫描记录，也能触发删除。需要远程使用时走 SSH 隧道，或在反向代理里转发到
回环地址并把 `Host` 改写成 `127.0.0.1`。
