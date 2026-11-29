# CLI 使用指南

> **适用范围。** 本页对应源码版本 1.3.2（尚未发布；已发布的 wheel 是 1.2.1）。命令行为与安装方式无关，不依赖 GitHub。

`cryptaloom` 有两条等价入口：安装后的控制台脚本，以及 `python -m cryptaloom`（模块路径与命令名一致）。

```bash
cryptaloom --version
python -m cryptaloom --version
```

> **能做**：SARIF 2.1.0 报告、数据库备份/恢复、外部规则包运行时加载、含 Web 资源的 wheel、
> Windows/Linux per-user 安装脚本，以及 Electron 45.5.0 自包含桌面安装包（内含冻结 CLI/API/Web，可本地构建，不随 Release 发布）。
> **不做**：给风险分或合规结论、判断运行时行为、跨函数追踪完整调用链、展开任意 C 宏、
> 执行 `setup.py` / `conanfile.py`、自动选择 PQC/Guomi 参数集、自动改码或改配置、自动启用混合方案、
> 验证证书签名/信任/吊销/主机名、未授权探测网络端点、把单次测试通过当作全系统安全结论。
> PQC 迁移状态始终为 `not_started`，Guomi 始终 `compliance_claimed=false`，候选不是替换指令；
> 计划接受或验证通过不等于迁移完成，证据状态仍受迁移前后扫描约束。

输出的 JSON 与文本一律为 **UTF-8**（Windows 旧代码页下同样如此），脚本读取时请显式指定编码。

---

## 退出码

脚本可以依赖这些码，不必解析文本：

| 码 | 含义 |
|---|---|
| 0 | 成功 |
| 1 | 未预期的失败（环境/数据库不可用） |
| 2 | 用法错误：参数不对、路径不合法、缺少 `--yes` |
| 3 | 扫描没有正常完成（`failed` / `partial` / `cancelled`） |
| 4 | 请求的项目或扫描不存在，或与现有状态冲突 |
| 5 | 验证运行失败（测试失败、检查失败或工具执行失败） |
| 6 | 验证运行完成，但证据状态仅为 `partial`（缺少完整迁移后扫描或目标未迁移） |

注意 `3`：**扫描跑完了但覆盖不完整，不算成功**。自动化里请把 0 当作唯一成功信号。
`5`/`6` 只用于 `validation run`；`not_applicable` 运行返回 0，但输出必须显式说明工具/模板/网络授权限制。

---

## 环境自检：`doctor`

```console
$ cryptaloom doctor
CryptaLoom 1.3.2
  python        3.14.10 (C:\...\.venv\Scripts\python.exe)
  platform      win32
  data dir      C:\Users\you\AppData\Local\CryptaLoom
  data dir      writable
  database      C:\Users\you\AppData\Local\CryptaLoom\cryptaloom.sqlite3
  schema        v9
  web ui        C:\...\apps\web\dist
  languages     discovered: c, cpp, go, java, javascript, python, rust, typescript; analysed: python, c, cpp, java
  excluded dirs 16
  rule packs    30 (443 rules, 590 symbols)

no blocking problems detected
```

数据目录不可用或数据库损坏时，**它仍然把每一项都打印出来**，最后列出 `problems:` 并返回 `1`——诊断命令不应该在它要诊断的故障上崩掉。

`web ui not built` 是提示不是错误：此时 `serve` 只提供 API，网页界面需要先在 `apps/web` 里 `npm run build`。

---

## 登记项目：`project add`

项目 = **一个被授权的目录**。之后所有扫描都限定在这个根目录内（符号链接指向根外的目标会被拒绝并记录）。

```console
$ cryptaloom project add D:\code\my-app --name my-app
project added
prj_9b0d18fdd7e84c8b94418d80  my-app
  root      D:\code\my-app
  added     2026-11-20T10:47:04.953254+00:00
  exclusions (defaults only)
```

选项：

| 选项 | 说明 |
|---|---|
| `--name` | 展示名，默认取目录名 |
| `--exclude DIR` | 追加排除目录名，可重复。**只能追加，不能删掉内置排除项** |
| `--json` | 输出机器可读 JSON |

路径规则：

- 相对路径按**当前工作目录**解析，存库时存绝对真实路径；
- 路径不存在 → 退出码 `2`（`path does not exist`）；
- 路径是文件而不是目录 → 退出码 `2`（`path is not a directory`）；
- 同一目录重复登记 → 退出码 `4`（`already registered`）。

工具**不会**往被扫描目录里写任何文件。

## 查看与移除

```console
$ cryptaloom project list
prj_9b0d18fdd7e84c8b94418d80  my-app
    D:\code\my-app
```

```console
$ cryptaloom project remove prj_9b0d18fdd7e84c8b94418d80
removed project prj_9b0d18fdd7e84c8b94418d80 (scans were deleted with it)
```

删除项目会连带删除它的扫描记录与条目（外键级联）。这是不可恢复的。若项目仍有 `queued`/`running` 扫描，删除会被拒绝并返回冲突错误；应先等待扫描结束或取消，避免后台线程写入孤儿记录。

---

## 扫描：`scan`

```console
$ cryptaloom scan prj_aefed0c9f883476daa37bd2f --workers 1
scan scn_58ef7a188fb14dbc8dc0d96a  status=completed
  files scanned  7
  bytes scanned  1403
  skipped        0
  dirs excluded  0
  languages      c, python
  files analysed 2
  findings       4 confirmed, 0 candidate (0 degraded)
  rules          80 evaluated
  graph          22 nodes, 32 edges
  dependencies   5 direct, 1 transitive, 1 link hints
    src/app/hash.c:5  sha256/message_digest  confirmed  crypto.api.c.openssl.digest
    src/app/hash.c:6  unknown/message_digest  confirmed  crypto.api.c.openssl.digest
    src/app/hash.c:7  unknown/message_digest  confirmed  crypto.api.c.openssl.digest
    src/app/sign.py:5  sha256/message_digest  confirmed  crypto.api.python.cryptography.hash_sha256
```

这些数字**全部来自真实遍历与真实匹配**：从未有任何估算或样本外推。

| 行 | 含义 |
|---|---|
| `files scanned` | 实际读到的文件数（源码 + 清单） |
| `files analysed` | 其中真正进入解析器的源码文件数（清单文件不解析） |
| `findings` | `confirmed` = 解析到的调用（C2/`AST_CALL` 或 C3/`AST_CALL`+`DATA_FLOW`）；`candidate` = 线索（C1 或降级）；`(3 degraded)` = 只能靠标识符记号的条目（C0/`SOURCE_TEXT`） |
| `rules` | 本次实际评估的**去重**规则数：Python 39 + C 41；C++ 继承 C 的 41，不重复计数；合计 80 |
| `graph` | 本次扫描写入的项目级节点/边总数（含 `asset` 节点；受 8000/12000 限额约束，截断会写 warning） |
| `dependencies` | 清单声明：`direct` 直接依赖、`transitive` 传递依赖、`link hints` 构建文件静态链接线索 |

`findings` 是**命中条目**（每个调用点、每次扫描各一条）；扫描完成后会另建项目级去重资产，同一调用点重扫保持稳定 `ast_...` ID。图节点、原始命中与去重资产是三种不同数据。每条 finding 的用途/参数/依据和每个资产的证据可用 `report --format json` 查看。

选项：

| 选项 | 说明 |
|---|---|
| `--json` | 输出完整 JSON（含 `scope`、`errors`、`warnings`） |
| `--quiet` | 关闭进度输出（默认每 200 个文件往 stderr 打一行） |
| `--workers N` | `0`=自动（文件分析最多 8 进程，跨 TU libclang 最多 4 进程）、`1`=串行、`2..64`=显式（跨 TU 阶段仍最多 4 进程）；默认 `0` |

文件分析进程池只按文件并行，worker 不碰 SQLite；主进程按提交顺序聚合，因此 findings 顺序和内容一致。启用 `compile_commands.json` + libclang（可选依赖 `cryptaloom[clang]`，源码 checkout 用 `pip install ".[clang]"`）时，跨 TU 解析另开最多 4 个进程，按 TU 分片、按源路径排序合并；`--workers 1` 会强制该阶段也串行。小于 32 个文件的项目默认仍走串行；少于 32 个 TU 的跨 TU 阶段也保持串行，避免进程启动成本高于收益。

本机 Crypto++ 8.9 参考语料（174 个 C++ TU）上，串行跨 TU 阶段加文件扫描共 18 分 51 秒；`--workers 0` 自动并行后为 478.4 秒（2.36×）。这是参考数据，不是对所有项目的性能承诺；TU 数量、头文件展开和单 TU 复杂度都会影响结果。

### 扫描状态怎么读

| 状态 | 退出码 | 含义 |
|---|---|---|
| `completed` | 0 | 遍历完整结束，没有记录到错误，也没有触到安全上限 |
| `partial` | 3 | 遍历结束，但**覆盖有损**：触到深度/条目上限、有个别文件读不了，或有源码文件解析失败 |
| `failed` | 3 | 遍历无法进行（根目录消失、不可读等），详见 `errors` |
| `cancelled` | 3 | 用户取消；已收集的范围仍然保存 |

`partial` 与 `completed` 必须区分：把有损遍历当成完整结论，会让后续评估建立在错误的覆盖假设上。
**任何文件解析失败也会让状态变成 `partial`**——源码被读到了但没被分析，这属于覆盖有损。

### 安全性行为

- **不跟随符号链接**（默认）：指向目录外的链接被跳过并记入 `warnings`；
- **深度上限** 64 层、单文件上限 2 MiB、单次扫描条目上限 20000；
- **内置排除目录** 16 个：`.git`、`.hg`、`.svn`、`.venv`、`venv`、`__pycache__`、`node_modules`、`.mypy_cache`、`.pytest_cache`、`.ruff_cache`、`.tox`、`dist`、`build`、`target`、`.idea`、`.vscode`；
- **默认遵循项目内 `.gitignore`**：被忽略的文件/目录计入 summary 的 `files_gitignored` / `dirs_gitignored`（文本输出显示 `gitignored ... (from .gitignore)`）；在设置页把 `respect_gitignore` 关掉才会连生成代码一起扫；
- 单个文件权限错误不会中断扫描，而是记录后继续。

---

## 关系图：`graph show`

每次扫描都会按稳定 ID 增量更新项目级图；`graph show` 只读最新图，不会触发扫描。

```console
$ cryptaloom graph show prj_aefed0c9f883476daa37bd2f
graph prj_aefed0c9f883476daa37bd2f
  built from  scn_58ef7a188fb14dbc8dc0d96a  2026-11-20T18:45:58.476909+00:00
  nodes       18 total, 18 matched
  edges       26 total, 26 matched
    kind      algorithm: 1
    kind      api: 4
    kind      library: 3
    kind      module: 1
    kind      package: 6
    kind      project: 1
    kind      source_file: 2
    relation  calls_api: 4
    relation  contains: 3
    relation  depends_on: 9
    relation  implements_algorithm: 2
    relation  link_hint: 1
    relation  provides_library: 3
    relation  uses_library: 4
  deps        5 direct, 1 transitive

nodes:
  algorithm    SHA-256  (nod_35924216c69b8265187ed77d)
  api          EVP_DigestInit_ex  (nod_e885b47d5ebd57f431c71ec6)
  library      OpenSSL（含铜锁 Tongsuo 等 API 兼容分支）  (nod_7e248a9091d9eaf914e461b8)
  module       src/app  (nod_c266d8401cf3ffdabff8482b)
  package      cryptography  (nod_fa91bf50240bd0afc2c11c05)
  source_file  src/app/sign.py  (nod_958105a47d0ecbccdc0f266d)
  ...（其余节点按稳定顺序列出）

edges:
  calls_api           nod_958105a47d0ecbccdc0f266d -> nod_66cdb87621f2a5c5a78c30a9  src/app/sign.py:5
  depends_on          nod_f51406a4afa77ffff2be3339 -> nod_fa91bf50240bd0afc2c11c05  requirements.txt:1
  implements_algorithm nod_66cdb87621f2a5c5a78c30a9 -> nod_35924216c69b8265187ed77d  src/app/sign.py:5
  ...（其余边按稳定顺序列出）
```

选项：

| 选项 | 说明 |
|---|---|
| `--json` | 输出完整节点/边（含 `evidence_type`、`source_uri`、位置、`rule_id`、`limitations`、`properties`） |
| `--kind KIND` | 只列某类节点：`project` / `module` / `source_file` / `package` / `library` / `api` / `algorithm` |
| `--relation REL` | 只列某类边：`contains` / `depends_on` / `link_hint` / `provides_library` / `calls_api` / `uses_library` / `implements_algorithm` |
| `--nodes N` | 节点上限，默认 100 |
| `--edges N` | 边上限，默认 200 |

读图时必须区分：`depends_on` / `link_hint` 只是清单或构建文件声明；`calls_api` / `uses_library` /
`implements_algorithm` 才来自已确认调用。`graph show --relation calls_api` 是查看「真的被调用」的最短路径。
`kind` / `relation` 过滤后，`kind` / `relation` 汇总只统计本次匹配行；`nodes` / `edges` 仍显示全项目总数。

HTTP 等价入口：`GET /api/projects/{project_id}/graph`，支持同样的 `kind` / `relation` / `node_limit` / `edge_limit`。
项目不存在返回 404；非法过滤值返回 400；尚无扫描返回空图而不是错误。

## 邻域追踪：`graph trace`

`graph trace` 从一个节点向两侧各走最多 `--depth` 跳，返回**诱导子图**：所有返回边的两端都在返回节点集合内。
它解决的是「从算法追到源码位置与依赖库」：`implements_algorithm` 是 API→算法，`calls_api` 是文件→API，因此追踪不能只看边的方向。

```console
$ cryptaloom graph trace prj_aefed0c9f883476daa37bd2f nod_35924216c69b8265187ed77d --depth 3
graph prj_aefed0c9f883476daa37bd2f
  focus       nod_35924216c69b8265187ed77d (depth 3)
  built from  scn_58ef7a188fb14dbc8dc0d96a  2026-11-20T18:45:58.476909+00:00
  nodes       18 total, 10 matched
  edges       26 total, 12 matched
    kind      algorithm: 1
    kind      api: 4
    kind      library: 2
    kind      module: 1
    kind      source_file: 2
    relation  calls_api: 4
    relation  contains: 2
    relation  implements_algorithm: 2
    relation  uses_library: 4
  deps        5 direct, 1 transitive

nodes:
  algorithm    SHA-256  (nod_35924216c69b8265187ed77d)
  api          EVP_DigestInit_ex  (nod_e885b47d5ebd57f431c71ec6)
  library      pyca/cryptography  (nod_7520000d665b677659c1ec15)
  source_file  src/app/sign.py  (nod_958105a47d0ecbccdc0f266d)
  ...（其余节点按稳定顺序列出）
```

选项：

| 选项 | 说明 |
|---|---|
| `--depth N` | 双向最大跳数，默认 3；算法→API→源码→库通常需要 3 |
| `--nodes N` / `--edges N` | 子图节点/边上限，默认 100 / 200；超出会标记 `truncated` |
| `--json` | 与 `graph show --json` 相同的结构，额外带 `focus_node_id` / `depth` |

HTTP：`GET /api/projects/{project_id}/graph?focus=nod_xxx&depth=3`。`focus` 不能与 `kind` / `relation` 同时使用；不存在的 `focus` 节点返回 404。

---

## 调用影响：`graph impact`

`graph impact` 只接受 `function` 节点，只沿已解析的 `calls_function` 有向边遍历，方向不会混淆：`callers` 向上游调用者、`callees` 向下游被调用者、`both` 双向。它同时附带选中子图内函数到 `uses_asset` 的资产边，并返回该邻域内 unresolved/ambiguous 调用点数与截断状态；这些未决点不连边，也不计入节点/边数。

```console
$ cryptaloom graph impact prj_aefed0c9f883476daa37bd2f nod_2f9c0c1e77f1c4b7f07c9b65 --direction callees --depth 2
impact nod_2f9c0c1e77f1c4b7f07c9b65 (callees, depth 2)
  nodes       4
  edges       3
  unresolved  17
  ambiguous   2
  function     app.hash_it  (nod_6e5a...)
  function     app.wrap_hash  (nod_8c21...)
  calls_function       nod_2f9c... -> nod_6e5a...
```

| 选项 | 说明 |
|---|---|
| `--direction callers\|callees\|both` | 遍历方向，默认 `both` |
| `--depth N` | 1–8 层，默认 3；超出范围拒绝 |
| `--nodes N` / `--edges N` | 节点/边上限，默认 100 / 200；超出标记 `truncated` |
| `--json` | 返回 `focus_node_id`、方向、实际深度、节点/边、unresolved/ambiguous 与 `truncated` |

HTTP：`GET /api/projects/{project_id}/graph/impact/{node_id}?direction=callees&depth=2`。非函数节点返回 400，不存在的节点返回 404。

---

## PQC 评估：`assess pqc`

PQC 评估读取项目中已去重的当前资产，不会触发扫描、修改源码或写入迁移状态。上下文参数全部可选；缺失项会进入 `unknowns`，而不是使用默认值。

```console
$ cryptaloom assess pqc prj_aefed0c9f883476daa37bd2f --data-years 10 --migration-years 3 --protocol "TLS 1.3"
PQC assessment  prj_aefed0c9f883476daa37bd2f
  rule pack     cryptaloom.pqc.migration 1.1.0
  status        evaluated; migration=not_started
  context       provided; sha256:...
  assets        3
    verdict     migration_recommended: 2
    verdict     no_unconditional_replacement: 1
    exposure    quantum_vulnerable: 2
    exposure    not_primary_pqc_target: 1
  ast_...  rule=pqc.signature.rsa  migration_recommended  candidates=ml-dsa, slh-dsa
  ast_...  rule=pqc.key_establishment.rsa  migration_recommended  candidates=ml-kem
  ast_...  rule=pqc.hash.sha2_sha3  no_unconditional_replacement  candidates=-
    unknowns    migration_duration_years, deployment_protocol
  limitation    PQC 评估基于已发现资产、规则包和可选上下文，不是迁移完成证明……
```

| 选项 | 说明 |
|---|---|
| `--json` | 输出完整项目级评估 JSON，包含逐资产候选、前提、影响、未知、人工复核与来源 |
| `--data-years N` | 数据需要保密多少年；只对密钥建立/传输产生 HNDL 风险因素 |
| `--migration-years N` | 预计迁移周期；与数据寿命共同判断迁移窗口 |
| `--protocol NAME` | 实际部署协议，例如 `TLS 1.3`；只用于人工确认协议 profile，不自动证明支持 |
| `--performance NAME` | 性能约束，可重复；生成基准/互操作待验证项 |
| `--max-signature-bytes N` | 编码后签名尺寸上限；未实测不会自动淘汰候选 |
| `--max-public-key-bytes N` | 编码后公钥尺寸上限 |
| `--max-ciphertext-bytes N` | 密钥建立密文尺寸上限；只作用于密钥建立规则 |

同一个 `rsa` 资产在签名与公钥加密/密钥传输用途下会得到不同规则和不同候选；Ed25519 走签名迁移路径；SHA-2/SHA-3、HKDF/PBKDF2/BLAKE2、AES、ChaCha20 与 `not_applicable` 不产生 PQC 替换候选。`context_scope` 会标明本次使用的是 `default` 还是 `provided`。完整规则和边界见 [PQC 评估](../assessments.md#assessment-pqc)。

HTTP：`POST /api/projects/{project_id}/assessments/pqc?limit=50&offset=0`，请求体为可选上下文对象（未知字段和负数返回 422）。响应保留完整 `total` 与结论计数，只对 `items` 分页。

---

## Guomi 评估：`assess guomi`

Guomi 评估读取同一批已去重资产，但使用独立 `cryptaloom.guomi.policy` 规则包。它不会复用 PQC 的迁移结论，也不会写数据库或修改源码。

```console
$ cryptaloom assess guomi prj_aefed0c9f883476daa37bd2f --protocol "TLCP 1.1" --target-runtime gmssl --probe-tools
Guomi assessment  prj_aefed0c9f883476daa37bd2f
  rule pack     cryptaloom.guomi.policy 1.0.0
  status        evaluated; compliance_claimed=False
  context       provided; sha256:...
  assets        3
    verdict     guomi_candidate: 2
    verdict     already_guomi: 1
    exposure    guomi_algorithm: 1
    exposure    traditional_algorithm: 2
  ast_...  rule=guomi.signature.rsa  guomi_candidate  sm2_role=signature  candidates=sm2/signature, sm9/signature
  ast_...  rule=guomi.hash.legacy  guomi_candidate  sm2_role=-  candidates=sm3/hash
  ast_...  rule=guomi.standard.sm4  already_guomi  sm2_role=-  candidates=-
    unknowns    sm4_mode
  certificates  not_requested
  tlcp configs  0 parsed, 0 errors (static only, no network)
  tools         available=gmssl=3.x; version_unknown=-; missing=tongsuo, openssl
    note        GmSSL/Tongsuo/OpenSSL 探测仅执行本机 --version……
  limitation    Guomi 评估基于已发现资产、版本化规则包和可选上下文，是静态工程证据……
```

| 选项 | 说明 |
|---|---|
| `--json` | 输出完整项目级评估；额外包含 `context_scope` 与 `evidence`（证书、TLCP、工具） |
| `--protocol NAME` | 部署协议，例如 `TLCP 1.1`；缺失时进入 unknown |
| `--target-runtime NAME` | `gmssl` / `tongsuo` / `openssl` / `other` / `unknown`；缺失时 `guomi_candidate` 保留 unknown |
| `--key-constraint TEXT` | 密钥管理约束，可重复；只生成待核对项，不生成密钥生命周期方案 |
| `--data-format TEXT` | 数据格式约束，可重复；要求验证编码、长度与历史兼容性 |
| `--certificate PATH` | SM2 证书 DER/PEM/bundle，可重复；只解析结构和 issuer/subject 名称链 |
| `--tlcp-config PATH` | TLCP/TLS 静态配置文件，可重复；不发起网络连接 |
| `--probe-tools` | 显式探测本机 `gmssl`/`tongsuo`/`openssl --version`；不加时完全不探测 |
| `--json` 之外 | 文本模式会分别打印证书状态、TLCP 配置数、工具可用/缺失与限制 |

SM2 的签名、公钥加密、密钥交换和证书用途通过 `sm2_role` 分开；SM4 的模式/填充/认证、ZUC 的模式/IV、SM9 的 user_id/KGC 缺失时保留 unknown。证书只报告 DER 指纹、字段和名称链，不验证签名、信任锚、吊销、主机名；TLCP 只检查静态配置，`has_tlcp_evidence` 只表示配置文本含 TLCP/SM2/SM4/GMSSL 标记。外部工具缺失时结论降级为规则/证书/配置静态证据。

HTTP：`POST /api/projects/{project_id}/assessments/guomi?limit=50&offset=0`，请求体为可选 Guomi 上下文；响应为可重新校验的 `GuomiProjectAssessmentPage`。证书/TLCP/工具证据目前只通过 CLI 显式提供，不进入项目级 API 响应。

完整规则和边界见 [Guomi 评估](../assessments.md#assessment-guomi)。

---

## 国密标准目录与证据映射：`standards guomi` / `assess guomi-evidence`

```console
$ cryptaloom standards guomi --role algorithm --json
$ cryptaloom assess guomi-evidence prj_aefed0c9f883476daa37bd2f --level 3 --json
$ cryptaloom assess guomi-evidence prj_aefed0c9f883476daa37bd2f --certificate server.pem --tlcp-config tlcp.cnf
```

`standards guomi` 读取 `cryptaloom.guomi.standards` 1.0.0，列出 22 条标准的编号、角色、状态、发布日期和标题；`--json` 输出完整目录。`--role` 可过滤 `requirements`、`testing`、`process`、`protocol`、`certificate`、`algorithm`。

`assess guomi-evidence` 把 GB/T 39786-2021 第三/四级技术子集的 12 个控制项映射到项目资产、SM2 证书结构和 TLCP 静态配置。状态为 `evidence_observed`、`no_evidence_in_scope`、`manual_review`、`not_assessable`；报告固定 `compliance_claimed=false`，没有评分/通过/失败字段。已拒绝或已抑制的资产不进入证据范围；逐条证据带 `evidence_role`（`direct`/`supporting`/`ambiguous`/`traditional`）。`--level` 只支持 3/4；`--certificate` 与 `--tlcp-config` 只解析静态证据，不发起网络连接；`--probe-tools` 只记录本机工具可用性，不作为控制项证据。

HTTP：

| 方法 | 路径 | 说明 |
|---|---|---|
| `GET` | `/api/standards/guomi` | 标准目录 |
| `POST` | `/api/projects/{project_id}/assessments/guomi-evidence?level=3` | 只用项目资产；不接收证书/TLCP 文件路径，范围显示 `not_requested` |

---

## 双目标迁移计划：`plan`

`plan` 在已扫描项目上并列运行 PQC 与 Guomi 评估，生成不可变计划快照；不会修改代码、配置、证书或密钥。

```console
$ cryptaloom plan create prj_aefed0c9f883476daa37bd2f --plan-version 1 --pqc-protocol "TLS 1.3" --guomi-protocol "TLCP 1.1"
Migration plan   prj_aefed0c9f883476daa37bd2f · v1
  plan id       mplan_...
  profile       pqc+guomi; status=blocked_by_evidence
  rule pack     cryptaloom.migration.dual_target 1.0.0
  input digest  sha256:...
  generated     2026-11-21T...
  assets        total=3 actionable=3 unknown=2
  tasks         total=10 shared=4 pqc=3 guomi=3
  conflicts     blocking=1 review=2; mixed=1
  task_...  shared context shared_prerequisite blockers=1 decision=-
    确认 PQC 与 Guomi 的共同前置条件
```

| 子命令 | 说明 |
|---|---|
| `plan create PROJECT_ID` | 运行双目标评估并生成计划；`--plan-version`（默认 1）、`--profile pqc / guomi / pqc+guomi`（默认 `pqc+guomi`）、`--json`、`--limit`/`--offset` |
| `plan show PROJECT_ID PLAN_VERSION` | 读取已存计划与最新决定；支持 `--json`、分页 |
| `plan decide PROJECT_ID PLAN_VERSION TASK_ID` | 记录人工决定；`--decision accept / reject`、`--reason`、`--owner` 必填；`--status` 默认拒绝 `not_applicable`、接受 `not_started` |
| `plan decide-batch PROJECT_ID PLAN_VERSION --task TASK_ID --task TASK_ID` | 对一组任务写入同一决定（单事务）；`--decision`、`--reason`、`--owner` 必填，`--status` 规则与单条一致；`--task` 可重复 |
| `plan report PROJECT_ID PLAN_VERSION` | 导出路线报告；`--format json / html`，`--output PATH` |
| `plan list PROJECT_ID` | 列出计划版本；`--json` |
| `plan blockers PROJECT_ID PLAN_VERSION` | 列出每个任务的证据阻塞与解除记录；`--task` 限定任务，`--json` 输出结构化结果 |
| `plan close-blocker PROJECT_ID PLAN_VERSION TASK_ID BLOCKER_ID` | 解除一个证据阻塞：`--run RUN_ID` 引用同任务的通过协议握手运行，或 `--note`（≥ 10 字）+ `--owner` 提交人工声明；两种来源互斥 |
| `plan reopen-blocker PROJECT_ID PLAN_VERSION TASK_ID BLOCKER_ID` | 撤销解除，证据重新计为未解除 |

`create` 的上下文参数按目标分开：PQC 为 `--pqc-data-years`、`--pqc-migration-years`、`--pqc-protocol`、`--pqc-performance`、`--pqc-max-signature-bytes`、`--pqc-max-public-key-bytes`、`--pqc-max-ciphertext-bytes`；Guomi 为 `--guomi-protocol`、`--target-runtime`、`--key-constraint`、`--data-format`。profile 与上下文必须匹配，例如 `--profile pqc` 不能带 Guomi 上下文。

同版本同输入会返回原计划（digest 相同）；同版本不同输入会被拒绝，需要新 `--plan-version`。计划的 `plan_status` 只取 `needs_decision`/`decision_in_progress`/`decisions_recorded`/`blocked_by_evidence`，没有“迁移完成”。拒绝会固定任务为 `not_applicable`，且不会自动推进后继任务。

证据阻塞可以逐个解除：`unknown_fact` 与 `conflict` 只接受人工声明（`--note` 至少 10 字，`--owner` 必填）；`protocol_proof` 还可引用同一项目、计划版本与任务下 `status=passed` 的 `protocol_handshake` 运行（`--run`）。解除只说明“有依据”，不代表迁移完成；任务状态标为 `done` 仍会被未解除证据或未满足依赖压回 `blocked`。

HTTP 对应 `POST /api/projects/{id}/assessments/combined`、`POST/GET /api/projects/{id}/migration-plans`、`GET .../{version}/snapshot`、`PUT .../tasks/{task_id}/decision`、`POST/DELETE .../tasks/{task_id}/blockers/{blocker_id}/close`、`GET .../{version}/report`。完整契约、混合方案限制与 DAG 规则见 [迁移计划](../assessments.md#assessment-migration)。

---

## 迁移验证：`validation`

验证任务由已存迁移计划派生，不另建可编辑任务清单。先看工具能力，再列任务，运行后再看运行记录与报告：

```console
$ cryptaloom validation tools
adapter  status     version
openssl  available  OpenSSL 3.5.5 27 Jan 2026
  executable  C:\Program Files\Git\usr\bin\openssl.exe
gmssl    missing    -
tongsuo  missing    -
liboqs   missing    -

$ cryptaloom validation tasks prj_aefed0c9f883476daa37bd2f --plan-version 1
plan         mplan_... v1
tasks        not_started=6 | not_applicable=34 | ...
$ cryptaloom validation run prj_aefed0c9f883476daa37bd2f \
    --plan-version 1 --task vtask_... --refresh --json
```

| 子命令 | 说明 |
|---|---|
| `validation tools` | 探测 OpenSSL/GmSSL/Tongsuo/liboqs 的版本与能力；`--refresh` 强制重新探测，`--json` |
| `validation tasks PROJECT_ID` | 列出计划派生的验证任务、六态计数、证据计数与范围；`--plan-version`、`--refresh`、`--json` |
| `validation run PROJECT_ID --task TASK_ID` | 执行一个任务；`--adapter auto / openssl / gmssl / tongsuo / liboqs`、`--before-scan`、`--after-scan`、`--refresh`、`--json` |
| `validation runs PROJECT_ID` | 列出已存运行；`--detail` 输出完整证据，`--json` |
| `validation compare PROJECT_ID --before-scan A --after-scan B` | 比较两次已持久化扫描，输出 `migrated`/`remaining`/`uncovered`/`new`/`removed`；拒绝相同扫描 ID |
| `validation report PROJECT_ID` | 导出 `cryptaloom.validation-report/v1` JSON；`--output PATH` |

网络握手必须显式授权，CLI 只接受一个目标：

```powershell
cryptaloom validation run prj_... --plan-version 1 --task vtask_... `
  --authorize-network example.com:443 --server-name example.com --json
```

支持 `[IPv6]:port`（如 `[2001:db8::1]:443`）。未传 `--authorize-network` 时不会解析或连接任何目标，握手任务记录 `not_applicable`。

程序化退出码：测试失败返回 5；功能测试通过但证据仅 `partial`（缺少完整迁移后扫描或目标未迁移）返回 6；`not_applicable` 返回 0 但仍输出缺失原因。`--adapter` 显式指定不可用工具会返回用法/配置错误，不会静默换工具。

完整模板、证据规则、扫描差异语义与已知限制见 [迁移验证](../assessments.md#assessment-validation)。

---

## 报告：`report`

```console
$ cryptaloom report scn_58ef7a188fb14dbc8dc0d96a
CryptaLoom coverage report  (1.0.0)
scan      scn_58ef7a188fb14dbc8dc0d96a
project   prj_aefed0c9f883476daa37bd2f
status    completed
started   2026-11-20T18:45:58.438358+00:00
finished  2026-11-20T18:45:58.476909+00:00

files scanned  7
bytes scanned  1403
files skipped  0
dirs excluded  0
languages      c, python

detection:
  files analysed  2
  parse failures  0
  rules evaluated 103
  findings total  4
    confirmed     4
    candidate     0
    degraded      0
  rule pack       crypto.algorithms 1.2.0
  rule pack       crypto.api.c.gmssl 1.2.0
  rule pack       crypto.api.c.libsodium 1.0.0
  rule pack       crypto.api.c.mbedtls 1.0.0
  rule pack       crypto.api.c.openssl 1.1.0
  rule pack       crypto.api.c.wolfssl 1.0.0
  rule pack       crypto.api.python.cryptography 1.1.0
  rule pack       crypto.api.python.pycryptodome 1.0.0
  rule pack       crypto.api.python.stdlib 1.0.0
  rule pack       crypto.libraries 1.2.0

findings:
  src/app/hash.c:5  sha256/message_digest  confirmed/C2  crypto.api.c.openssl.digest
  src/app/hash.c:6  unknown/message_digest  confirmed/C2  crypto.api.c.openssl.digest
  src/app/hash.c:7  unknown/message_digest  confirmed/C2  crypto.api.c.openssl.digest
  src/app/sign.py:5  sha256/message_digest  confirmed/C2  crypto.api.python.cryptography.hash_sha256

限值说明：命中来自静态分析，不代表运行时执行；confidence 只表示证据强度，不是风险等级；candidate 未被解析为调用。
原始命中与去重资产分开统计；unknown 字段进入 needs_review。PQC 与 Guomi 已按各自 profile 独立评估。

graph:
  nodes          18
  edges          26
  dependencies   6 (direct 5, transitive 1)
  link hints     1
  limitation     清单声明/链接线索不等于已使用；算法节点只来自已确认调用
```

report 的 graph 块来自同一项目的最新图，因此 `scan` 与 `report` 的数字可能因后续扫描而不同；要与本条扫描对齐时，用 `graph show --json` 的 `build.scan_id` 核对。

| 选项 | 说明 |
|---|---|
| `--format text\|json\|html\|sarif` | 默认 `text`；JSON schema 为 `cryptaloom.report/v1`，HTML 无脚本/外部依赖，SARIF 为 2.1.0 |
| `--output PATH` | 写入文件而不是打印 |
| `--limit N` | `findings` 最多导出多少条；文本默认 500，JSON/HTML/SARIF 默认全部（最多 100000 安全上限）。显式传入时各格式都生效，`coverage.findings_truncated` 标记截断；HTML 提示使用 `coverage.findings_exported` 的实际导出数，不再硬编码 100000 |

JSON/HTML 报告包含扫描器与规则版本、实际范围、错误/警告、原始 findings、资产清单及证据、逐资产 PQC 与 Guomi 评估、图来源、覆盖/截断和未覆盖能力。SARIF 报告只承载原始 findings，每条规则带 help/属性，结果的 `level` 固定为 `note`，消息与 properties 声明静态识别；含相对 URI、`partialFingerprints`、scan/project/algorithm/status 属性，以及 invocations、limitations 和 coverage。它适合上传到 GitHub Code Scanning，但不是风险评级，也不会把命中升级为漏洞。completed/partial 扫描的资产集合是**截至报告扫描的 findings 时点快照**；failed/cancelled 扫描没有资产投影，报告改用**项目当前权威基线**，并在 `asset_inventory.asset_scope` / `report_scope.asset_scope` 标明 `project_current`、`asset_as_of_scan_id` 为 null，不能把该基线当成该扫描的输出。复核状态仍是**报告生成时的项目级最新人工决定**，`report_scope.review_status_source` 会明确标注；图不是所选扫描快照时也会显式标注。报告不包含密钥材料、完整敏感源码、风险等级、合规结论或迁移完成声明；PQC 迁移状态始终为 `not_started`，Guomi 固定 `compliance_claimed=false`。示例：

```powershell
.\.venv\Scripts\cryptaloom.exe report scn_xxxxxxxxxxxxxxxxxxxxxxxx --format json --output report.json
.\.venv\Scripts\cryptaloom.exe report scn_xxxxxxxxxxxxxxxxxxxxxxxx --format html --output report.html
.\.venv\Scripts\cryptaloom.exe report scn_xxxxxxxxxxxxxxxxxxxxxxxx --format sarif --output report.sarif
```

```bash
.venv/bin/cryptaloom report scn_xxxxxxxxxxxxxxxxxxxxxxxx --format json --output report.json
.venv/bin/cryptaloom report scn_xxxxxxxxxxxxxxxxxxxxxxxx --format html --output report.html
.venv/bin/cryptaloom report scn_xxxxxxxxxxxxxxxxxxxxxxxx --format sarif --output report.sarif
```

---

## 受控 JAR 检查：`jar inspect`

```console
$ cryptaloom jar inspect .\build\libs\app.jar
JAR: .\build\libs\app.jar
sha256=… bytes=3371 classes=5 resources=3
module=com.example.cryptaloom.jarfixture
version=1.0.0
maven=com.example:cryptaloom-jca-fixture:1.0.0
parse_coverage=1.0000 (5/5) bytecode_calls=24 findings=24
  com/example/.../JcaPositive.class Signature.getInstance rsa/configuration unknown [C1]
  com/example/.../JcaPositive.class Cipher.doFinal aes/encrypt symmetric_encryption [C1]
  ...
```

| 选项 | 说明 |
|---|---|
| `--json` | 输出完整 JSON：metadata、parse coverage、bytecode calls、errors/warnings、findings |
| `--output PATH` | 同时把 JSON 写入文件 |

这条命令只读 JAR：不加载 JVM、不执行 class、不落盘解压，只读取 `META-INF/MANIFEST.MF`、`META-INF/maven/**/pom.properties` 与 `.class`。它拒绝 Zip Slip、symlink、重复 entry、加密 entry、异常压缩比和超限 entry/class；不读取私钥或密钥库。字节码命中使用独立 `BYTECODE_CALL` 证据，固定 `C1` / `candidate`，没有源码行号，也不进入 `scan`/图/报告流程。普通 Java 源码项目仍用 `project add` + `scan`。

---

## 规则：`rules list` / `rules validate`

```console
$ cryptaloom rules list --verbose
rule packs: 30   rules: 443 (enabled 443)   symbols: 590
  api_detection 362   algorithms 51   libraries 30

crypto.algorithms  1.5.0
  rules 51   languages —（语言无关）

crypto.api.c.openssl  1.2.0
  OpenSSL / Tongsuo C API 识别与操作方向语义
  rules 19   languages c

crypto.api.cpp.botan  1.1.0
  Botan C++ API 识别，覆盖 RNG/TLS 上下文、PK 签名器、哈希/分组/MAC 工厂与常用类型
  rules 13   languages cpp

crypto.api.java.jca  1.4.7
  JCA/JCE 核心密码 API 识别（Signature / Cipher / MessageDigest / Mac / KeyAgreement / 密钥工厂 / SecureRandom）
  rules 33   languages java

crypto.api.java.provider_bc  1.4.8
  Java Provider 与 Bouncy Castle 识别（Provider 注册/查询、BC/PQC Provider、SM2Signer、SM3Digest、SM4Engine、AESEngine）
  rules 13   languages java

crypto.api.python.cryptography  1.4.0
  Python cryptography（pyca）hazmat 层 API 与有限密钥对象语义识别
  rules 87   languages python

crypto.libraries  1.5.0
  密码库注册表与 API 家族版本适用范围（含 PyNaCl、Botan、Crypto++、JCA 与 Bouncy Castle）
  rules 30   languages —（语言无关）
```
crypto.api.cpp.botan.pk_signer_sign
  cpp  botan  unknown/digital_signature  max C2
  match_kind: call
  symbols: Botan::PK_Signer::sign_message
  positive: tests/fixtures/detection/cpp/botan_positive.cpp
  negative: tests/fixtures/detection/cpp/botan_negative.cpp
  boundary: tests/fixtures/detection/cpp/botan_boundary.cpp
```

| 选项 | 说明 |
|---|---|
| `--json` | 机读输出：包、规则、规则类型、符号、`match_kind`、语义、置信度上限、`limitations`、三类夹具路径，以及算法/库登记项 |
| `--verbose` | 打印检测规则的符号与夹具，并打印算法/库登记项的内容 |

`algorithm_registry` 与 `library` 规则记录事实、不参与匹配，因此没有 `symbols` 和夹具；把符号写进它们会在加载时被拒绝。规则覆盖清单（**443 条规则 / 590 个检测符号**的完整表格）见 [`docs/rules-coverage.md`](../rules-coverage.md)。

### 规则校验：`rules validate`

```console
$ cryptaloom rules validate
validated 30 rule packs (443 rules: 362 api_detection, 51 algorithms, 30 libraries)
  ok  crypto.algorithms 1.5.0  (src/cryptaloom/rules/packs/crypto.algorithms.yaml)
  ...
```

不带路径时校验全部内置包；传入文件或目录时校验候选包，并把它与内置包一起做全局 ID 冲突检查（候选包位于内置目录时按“编辑内置包”替换同 ID 包）。`--fixtures-root` 额外要求每条检测规则声明的正/负/边界夹具在该根目录下真实存在：

```powershell
.\.venv\Scripts\python.exe -m cryptaloom rules validate `
  rules\_examples\minimal-python-pack\rule-pack.yaml --fixtures-root .
```

```bash
.venv/bin/python -m cryptaloom rules validate \
  rules/_examples/minimal-python-pack/rule-pack.yaml --fixtures-root .
```

| 选项 | 说明 |
|---|---|
| `paths` | 零个或多个规则包文件/目录；省略时校验内置包 |
| `--fixtures-root` | 同时检查 `tests.positive/negative/boundary` 路径是否存在；相对路径按该目录解析 |
| `--json` | 输出 `valid`、包数、规则数、文件列表与错误列表；失败退出码为 `2` |

`rules validate` 做结构、质量门、ID 冲突和夹具存在性检查，不运行检测器。正例是否命中、负例是否零命中、边界命中数是否符合登记，仍由 `test_rule_coverage.py` 与 `test_semantic_rules.py` 证明。完整规则开发流程见 [规则开发快速开始](../rules-authoring.md#quickstart) 与 [`rules-authoring.md`](../rules-authoring.md)。

### 外部规则包

`rules list`、`scan`、API 与桌面壳启动都会调用 `build_runtime_registry()`。它先加载内置包，再读取 `CRYPTALOOM_RULE_PACKS` 中的目录列表（Windows `;`、Linux/macOS `:` 分隔），加载其中的 `.yaml`/`.yml`/`.json` 规则包：

```powershell
$env:CRYPTALOOM_RULE_PACKS = "D:\rules\team-pack;D:\rules\vendor-pack"
cryptaloom rules list
```

```bash
export CRYPTALOOM_RULE_PACKS="/opt/rules/team-pack:/opt/rules/vendor-pack"
cryptaloom rules list
```

外部包与内置包使用同一 Pydantic 模型、质量门和重复 ID 校验：目录不存在、包为空、`rule_pack_id` 重复、`rule_id` 重复、`min_engine_version` 高于当前引擎都会让启动失败并返回配置错误，而不是静默跳过。加载顺序不影响命中优先级；规则包身份与版本会进入报告和 SARIF。字段、示例与安全边界见 [`docs/rules-authoring.md`](../rules-authoring.md#6-外部规则包插件)。

---

## 本地服务：`serve`

```console
$ cryptaloom serve
CryptaLoom 1.0.0
  api   http://127.0.0.1:8765/api/health
  ui    http://127.0.0.1:8765/
  data  C:\Users\you\AppData\Local\CryptaLoom
  press Ctrl+C to stop
```

| 选项 | 默认 | 说明 |
|---|---|---|
| `--host` | `127.0.0.1` | 绑定地址，必须是回环（`127.0.0.0/8`、`localhost`、`::1`） |
| `--port` | `8765` | 端口 |
| `--log-level` | `info` | `critical`/`error`/`warning`/`info`/`debug` |
| `--no-ui` | 关 | 只提供 API，不挂载网页 |

健康检查返回 `status=ok`、`service=cryptaloom`、非空 `version` 与 schema 版本；桌面壳还要求 `version` 与自身 `app.getVersion()` 严格一致，不一致拒绝复用并在错误页显示双方版本。HTTP 服务还会校验 `Host` 必须是回环名，并对非安全方法拒绝外部 `Origin` 与 `Sec-Fetch-Site: cross-site`。`GET /api/admin/backup` 可下载 Web 设置页使用的 SQLite 快照；`POST /api/admin/restore?confirm=true` 接受浏览器上传的原始 SQLite 字节并自动写 pre-restore 快照。CLI 侧仍推荐 `cryptaloom data backup` / `cryptaloom data restore`。

`--host` 只接受回环地址（`127.0.0.0/8`、`localhost`、`::1`）；传 `0.0.0.0` 或其他网卡地址会在启动前直接报错退出（退出码 `2`），不会先绑上再被请求守卫拒绝。这是有意的：**本工具没有认证**，一旦能从网络访问就等于把项目路径和扫描记录暴露给同网段任何人。需要远程使用时，请保持 `127.0.0.1`，走 SSH 隧道，或在反向代理里转发到回环地址并把 `Host` 改写成 `127.0.0.1`；请求守卫按 Host 判断来源，不会因为反代在外部就放行。

启动时会自动做一件事：把上一次进程异常退出留下的 `queued`/`running` 扫描标记为 `failed` 并写明原因（`interrupted: the process exited before the scan finished`）。API 启动会做，CLI 的每个命令也都会调用 `ScanService.recover_interrupted()`，因此纯 CLI 用户不必先启动一次网页服务。所以界面上不会出现永远转圈的扫描。扫描进入 finalisation 时仍保持 `running`，只有 entries、findings、图和资产投影全部写完后才变成 `completed`/`partial`；finalisation 异常会落为 `failed`，不会被 recovery 误判为绿色完成。

判断依据是该扫描记录的 `worker_pid`：**只有拥有它的进程已经不存在时才会标失败**。同一个数据库被第二个 CLI 或另一个服务打开时，正在干活的扫描不会被误判为孤儿；此时取消它会被拒绝（`409`，`owned by running process ...`），因为跨进程写状态只会被真正的拥有者覆盖。

---

## 数据：`data path` / `backup` / `restore` / `clear`

```console
$ cryptaloom data path
C:\Users\you\AppData\Local\CryptaLoom
C:\Users\you\AppData\Local\CryptaLoom\cryptaloom.sqlite3
```

```console
$ cryptaloom data backup
backup written to C:\Users\you\AppData\Local\CryptaLoom\backups\cryptaloom-20261122T090000Z.db

$ cryptaloom data backup --output D:\safe\cryptaloom-2026-11-22.db
backup written to D:\safe\cryptaloom-2026-11-22.db
```

备份用 SQLite online backup API，不直接复制正在写入的数据库；目标已存在时拒绝覆盖。默认目录 `<data>/backups/cryptaloom-<UTC timestamp>.db`，可用 `--data-dir` 指定另一套数据根。

```console
$ cryptaloom data restore D:\safe\cryptaloom-2026-11-22.db --yes
previous database backed up to C:\Users\you\AppData\Local\CryptaLoom\backups\pre-restore-20261122T090500Z.db
restored database from D:\safe\cryptaloom-2026-11-22.db
```

恢复前会校验文件是 SQLite、通过 `PRAGMA integrity_check`，并拒绝：

- 覆盖当前正在使用的同一数据库文件；
- 非本产品的“外来库”；
- schema 版本高于当前程序可迁移上限的库。

成功恢复前会先用 online backup 生成 `pre-restore-<timestamp>.db` 安全副本；恢复失败时原库保留。`data restore` 必须带 `--yes`，否则退出码 `2`。Web 设置页的“从备份恢复”走同一校验，但请求体是上传的 SQLite 字节，不接受服务器路径。CLI 与 API 的恢复/清理都会先回收崩溃遗留的僵尸 `running` 记录，再拒绝仍有活动扫描（`queued`/`running`）的请求：API 返回 409，CLI 返回 `1`。

```console
$ cryptaloom data clear --yes
deleted projects, scans and settings from C:\...\cryptaloom.sqlite3

$ cryptaloom data clear --yes --purge-file
deleted projects, scans and settings from C:\...\cryptaloom.sqlite3
removed database file C:\...\cryptaloom.sqlite3
```

`data clear` 不带 `--yes` 会拒绝执行并返回 `2`；存在活动扫描时拒绝执行并返回 `1`。`--purge-file` 连同 WAL/SHM 文件一起删除。恢复/清理前建议先退出 `serve` 与 Electron 桌面壳，避免连接争用；备份文件本身不加密，存放位置由你负责访问控制。

---

## 全局选项与数据目录

`--data-dir` 必须写在子命令**之前**：

```bash
cryptaloom --data-dir /tmp/cc-data scan prj_...
```

数据目录优先级：

1. `--data-dir`
2. 环境变量 `CRYPTALOOM_DATA_DIR`
3. 平台默认值：Windows `%LOCALAPPDATA%\CryptaLoom`；Linux `$XDG_DATA_HOME/cryptaloom` 或 `~/.local/share/cryptaloom`；macOS `~/Library/Application Support/CryptaLoom`

数据目录名与 `cryptaloom.sqlite3` 文件名统一使用 CryptaLoom，覆盖升级不会丢数据。

---

## 一个完整的脚本化流程

```bash
set -euo pipefail
export CRYPTALOOM_DATA_DIR=/tmp/cc-audit

cryptaloom project add /code/service-a --name service-a --json > project.json
PROJECT_ID=$(python -c "import json;print(json.load(open('project.json',encoding='utf-8'))['project_id'])")

cryptaloom scan "$PROJECT_ID" --json --quiet > scan.json
STATUS=$(python -c "import json;print(json.load(open('scan.json',encoding='utf-8'))['status'])")
if [ "$STATUS" != "completed" ]; then
  echo "scan incomplete ($STATUS); refusing to treat it as a baseline" >&2
  exit 3
fi

SCAN_ID=$(python -c "import json;print(json.load(open('scan.json',encoding='utf-8'))['scan_id'])")
cryptaloom report "$SCAN_ID" --format json --output report.json

# 命中条目数（不是资产数）：total / confirmed / candidate / degraded
python -c "import json;print(json.load(open('scan.json',encoding='utf-8'))['assets']['measured'])"
```

---

## 常见问题

**`error: project 'x' not found`（退出码 4）**
`project add` 返回的 `project_id` 是 `prj_` 加 24 位十六进制；`scan` 只接受这个 id，不接受路径。

**`path does not exist` 但我确定路径没错**
相对路径按当前工作目录解析，且会解析符号链接。用绝对路径试试。

**扫描结果里 `files scanned` 比我预期的少**
先看 `dirs excluded` 与文本输出里的 `gitignored ... (from .gitignore)`：16 个固定目录名默认不扫，项目 `.gitignore` 里的文件与目录也会单独计数。其次看 `languages`：只有已知源码扩展名与依赖清单会被计数，`.txt`/`.md`/图片会计入 `files ignored`。若确实要扫被忽略的代码，在设置页关闭 `respect_gitignore`。

**UI 打开是 404**
`apps/web/dist` 不存在。在 `apps/web` 里 `npm run build`，然后重启 `serve`。开发时用 `scripts/dev.sh`（Windows：`scripts/dev.ps1`）。

**重定向输出后文件里是 UTF-8，但我习惯用 GBK 打开**
CLI 启动时会把 stdout/stderr 切到 UTF-8，这样中文说明文字在 cp1252 / cp936 控制台上也不会让命令崩溃
（早期版本在这两种代码页下执行 `scan --json > scan.json` 会直接抛 `UnicodeEncodeError`）。
确认写入的是 UTF-8 即可：`file scan.json`、`Get-Content -Encoding utf8 scan.json`，
或编辑器里选 UTF-8 打开。请不要用 GBK 另存，否则下次读取需要转换。
