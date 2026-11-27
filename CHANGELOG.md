# Changelog

本文件记录所有值得注意的变更。格式遵循 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)，版本号遵循 [Semantic Versioning](https://semver.org/lang/zh-CN/)。

## [Unreleased] - 2026-11-27

> **阶段状态：** `v1.2.0` 开发线 + 检测校准 + 2026-11-25 本地 API/工作台收口 + **v1.4 Java 支持** + **v1.5 开发者体验**（v1.5.1–v1.5.5 已完成）+ **v1.6 国密标准目录与证据映射**（v1.6.1–v1.6.2 已完成）。最新 Release 为 `v1.1.0`，`v1.2.0` 未发布；`v1.3.1–v1.3.4` 因托管 GitHub Actions 额度耗尽**暂时跳过**；v1.5/v1.6 不改变 `__version__`/打包版本，不创建 tag/Release。本段只记录本地提交，未触发托管 workflow。

### Added（v1.6 国密标准目录与证据映射，2026-11-27）

- **标准目录（v1.6.1）**：新增 `cryptaloom.guomi_evidence` 包与 `packs/standards.yaml`，收录 **22 条**可追溯国密/国家标准，记录编号、标题、类型、角色、状态、发布/实施日期、替代关系、范围、官方 URL、核验日期和备注；`cryptaloom standards guomi [--role ...] [--json]` 与 `GET /api/standards/guomi` 可读取。`GM/T 0116-2021` 明确为测评过程指南而非控制项目录，`GM/T 0015-2023` 明确为证书格式而非 TLCP 协议依据。
- **引用修正（v1.6.1）**：Guomi 规则包 SM2 引用补齐 `GB/T 32918.3-2016` 与 `GB/T 32918.5-2017`；SM9 引用补齐 `GM/T 0044.5-2025`；TLCP 只引用 `GB/T 38636-2020`，证书规则改用独立 `GM/T 0015-2023`/`GB/T 32918.5-2017` 引用；`docs/assessments.md` 同步修正。规则数保持 **23**。
- **只读 Control/Evidence 映射（v1.6.2）**：`packs/mapping.yaml` 定义 `cryptaloom.guomi.evidence_mapping` 1.0.0，**12 个控制项**（GB/T 39786-2021 第三/四级技术子集）；支持 `evidence_observed`、`no_evidence_in_scope`、`manual_review`、`not_assessable` 四态，状态上限为 6/5/1，固定 `compliance_claimed=false`，无评分/通过/失败字段。证据只取项目资产、SM2 证书结构与 TLCP 静态配置；工具探测只作范围，不发起网络连接。
- **入口与校验**：新增 `cryptaloom assess guomi-evidence <project_id> [--level 3|4] [--certificate] [--tlcp-config] [--probe-tools] [--json]` 与 `POST /api/projects/{project_id}/assessments/guomi-evidence?level=3`；HTTP 不接收文件路径，证书/TLCP 范围明确为 `not_requested`。报告 `report_id` 以 `gmev_` 开头，`input_digest` 为 `sha256:` 规范摘要；状态计数、证据引用与 `not_assessable` 理由由模型校验。
- **测试**：新增 `tests/unit/test_guomi_evidence.py` 与集成/CLI/API 用例，覆盖目录/映射交叉校验、SM2/SM9/TLCP 引用、四级条款、传统算法仅作支持性证据、证书/TLCP 静态证据、状态计数与只读契约。定向测试 **18 passed**；全量 `pytest --cov=cryptaloom --cov-fail-under=85 -q` **4,517 passed / 2 skipped**，覆盖率 **85.70%**（门槛 85%）；全仓 `ruff check` / `ruff format --check`、`mypy src`（95 个源文件）与文档链接检查通过。未触发托管 CI。

### Fixed（v1.6.1/v1.6.2 审查修正，2026-11-27）

- **证据范围**：`GuomiEvidenceEngine` 现在排除 `review_status=rejected` 和 `finding_status=suppressed` 的资产，`source_asset_count` 与证据选择使用同一口径；已拒绝的误报不再把控制项推高到 `evidence_observed`。
- **证据角色**：`GuomiEvidenceReference` 新增必填 `evidence_role`（`direct` / `supporting` / `ambiguous` / `traditional`）；`evidence_observed` 在模型层要求至少一条 `direct` 引用，JSON 消费方不再需要从 `rationale` 文本推断角色。
- **目录追溯**：9 条 `searchText=` 检索页来源替换为官方详情页/公告页；`source_url` 校验拒绝 `searchText=`/`gbQuery`/`stdHBQuery` 检索式链接；`status=current` 必须有 `effective_at` 且不晚于目录 `verification_date`。
- **报告身份**：`report_id` 组成加入 `catalog_id` 与 `mapping_id`，避免未来多目录/多映射同版本碰撞。
- **验证**：定向 **22 passed**；本轮 Windows 全量 **4,514 passed / 9 skipped**（其中 7 项为当前主机缺少 symlink 权限的额外跳过），覆盖率 **85.57%**；`ruff check`/`ruff format --check`、`mypy src`、`compileall`、文档链接/表格检查通过；wheel 构建成功且包含 `guomi_evidence/packs/*.yaml`。未触发托管 CI。



### Added（v1.5 开发者体验，2026-11-26）

- **首次五分钟**：[`docs/user-guide/first-five-minutes.md`](docs/user-guide/install.md#first-five) 覆盖 Windows/Linux 源码安装、`doctor`、官方 Demo、扫描自有项目、常见错误与结果解读；README 快速体验改为源码安装 + Demo 入口。
- **官方 Demo**：[`examples/demo-project`](examples/README.md#example-demo) 提供 AES-GCM、RSA-OAEP、RSA PKCS#1 签名、ECDH、ECDSA、SM2/SM3/SM4、C++ `Botan::SHA_256` C1 candidate 与动态 `Cipher.getInstance` unknown；负例覆盖注释、字符串、同名函数、依赖未调用。Windows `scan.ps1` 与 Linux/macOS `scan.sh` 一条命令运行，基线固定为 **5 files / 27 findings（26 confirmed、1 candidate、8 unknown）/ 27 assets**。ML-KEM/ML-DSA 当前无调用规则，不伪造 API，改走 PQC 评估路径。
- **规则开发体验**：`cryptaloom rules validate [paths...]` 复用运行时 Pydantic 模型、质量门与全局 ID 冲突校验；`--fixtures-root` 校验正/负/边界夹具存在，`--json` 机读输出，失败退出码 2。新增 [`rules/_examples/minimal-python-pack`](rules/_examples/minimal-python-pack) 与 [`docs/rules-quickstart.md`](docs/rules-authoring.md#quickstart)；修正 Issue/PR 模板中失效的规则文档与测试名。
- **试用与反馈**：[`docs/trial/README.md`](docs/trial/README.md) 与 [`docs/trial/feedback-template.md`](docs/trial/README.md#feedback) 提供 30–45 分钟试用、五类反馈与隐私边界；**尚无外部反馈**，未生成模拟用户数据。

### Changed（v1.5 开发者体验，2026-11-26）

- **doctor**：新增 `optional tools`（Node/Java/OpenSSL，仅提示、不阻塞源码扫描）；默认只显示规则包汇总，`--verbose` 逐包列版本；Web UI 缺失提示改为 Node.js 26 + `npm ci && npm run build`；成功时打印 `project add / scan / report` 下一步。
- **Electron**：`apps/desktop` 从 45.4.1 升级到 **45.5.0**（同一受支持 45.x major，精确固定，lockfile 同步官方 npm registry）；不改 `appId`/`productName`/AppUserModelId/安装目录/用户数据目录。复核 sandbox、CSP、IPC、导航与进程清理，见 [ADR-0022](docs/decisions.md#adr-0022)。
- **文档状态**：README/docs/compatibility/development/release/CLI/Web/install 同步到 v1.5 完成；新增 [v1.5 汇总](docs/reports/history.md#report-v1.5-summary) 与 [ADR-0022](docs/decisions.md#adr-0022)。
- **文档整合（2026-11-26）**：根 README 快速体验收敛为“源码安装 + Demo + 最小命令”，完整步骤统一指向首次五分钟/CLI；CONTRIBUTING §3.3/§3.6 的重复规则清单合并；状态与测试数字统一到开发指南/v1.5 汇总；修正 ADR 计数、损坏的 Markdown 表格与过期门禁数字。第一次整合后链接检查 93 个文档 / 441 条相对链接 / 0 broken。
- **文档二次整合（2026-11-26）**：`tests/e2e`、`tests/fixtures`、`tests/integration` 三份 README 合并为 [`tests/README.md`](tests/README.md)；删除重复的 `rules/README.md` 包清单，规则计数统一指向 [`docs/rules-coverage.md`](docs/rules-coverage.md)；`apps/web/README.md` 的技术栈、结构、命令与实现约束并入 [`docs/development/README.md`](docs/development/README.md) §3.1。同步修正现行文档中的 Vitest 37、Electron 45、旧测试计数与 CI 暂停表述。复核 89 个文档 / 456 条相对链接 / 0 broken。
- **文档深度整合（2026-11-27）**：跟踪 Markdown 由 89 压到 32。24 个 ADR 文件合并为 [`docs/decisions.md`](docs/decisions.md)；23 份历史报告合并为 [`docs/reports/history.md`](docs/reports/history.md)，报告索引保留；3 份归档合并为 [`docs/archive/history.md`](docs/archive/history.md)；环境、规则快速开始、试用模板、首次五分钟、数据模型、CBOM 字段映射并入各自职责主文档；PQC/Guomi/迁移/验证合并为 [`docs/assessments.md`](docs/assessments.md)；两个示例说明合并为 [`examples/README.md`](examples/README.md)。历史全文、原数字与锚点保留，不静默删除史实。

### Verification（v1.5 与文档收口）

- Windows 11 x64 + CPython 3.14.10：`pytest -q` **4,505 passed / 2 skipped**；覆盖率 **85.86%**（阈值 85）；全仓 `ruff check .` / `ruff format --check .`（287 files）、`mypy src`（90 源文件）通过。
- Web：`npm run lint` / `format:check` / `typecheck` 通过；Vitest **38 passed / 7 files**；`npm run build` 通过。
- 文档：v1.5 收口时 `scripts/check_docs_links.py` 检查 93 个文档、416 条相对链接，0 broken、0 anchor warning；2026-11-26 一次整合后为 441 条，二次整合后为 89 个文档 / 456 条；2026-11-27 深度整合后为 **32 个文档 / 408 条相对链接 / 0 broken / 0 anchor warning**（使用 `--anchors`），见 [`docs/README.md`](docs/README.md) §8。2026-11-27 只改文档与链接检查器，未重跑 pytest。
- 规则：`rules validate`（30 包 / 443 条）通过；最小模板 `--fixtures-root .` 通过；缺失边界例、缺失夹具、重复 `rule_id` 均被拒绝。
- Demo：5 files / 5 parsed；27 findings（26 confirmed、1 candidate、8 unknown）；27 assets；HTML/JSON/SARIF/CBOM 报告可生成。
- 干净 Windows：独立 venv 安装 wheel；`doctor` 发现内置 Web；Demo 27 findings。
- Electron 45.5.0：`electron --version`、`node --check` 通过；真实 E2E **1 passed**（1320×880、页面标记、健康服务标识、preload 桥、设置页、退出 IPC）。
- **Linux 全量源码验证**（Ubuntu 22.04.5 LTS x86_64，CPython 3.14.10，Node 26.13.1）：`requirements-dev.txt` + `pip install -e . --no-deps`；`pytest --cov=cryptaloom --cov-fail-under=85 -q` **4,502 passed / 5 skipped / 294.29s**，覆盖率 **85.84%**；全仓 `ruff check .` / `ruff format --check .`（287 files）、`mypy src`、文档链接通过；Web lint/format/typecheck、Vitest **38 passed**、`npm run build` 通过；Playwright Web E2E **15 passed / 1 skipped**。Linux Electron 45.5.0 在 Xvfb 下补充冒烟：1320×880、页面标记、preload 桥（`platform=linux`）、设置页与退出 IPC 通过（仓库内 Electron spec 仍为 Windows 断言）。
- 托管 CI、tag、Release、桌面安装包均未执行。

### Added（v1.4 Java/JCA/JCE，2026-11-25）

- **Java AST**：新增 `detection/java_detector.py`，基于 `tree-sitter-java==0.23.5` 解析 package/import、类/接口/枚举/record、字段、构造器、方法、参数、局部变量、增强 for、对象创建、方法调用和字符串常量；类型解析覆盖 import 简单名、局部变量、参数、字段、`this.field`、`new X()`、cast、工厂返回和 `var`。项目自定义同名类没有 import 或 JCA/BC FQN 时不按库规则命中。
- **JCA/JCE 规则**：v1.4.2 首版新增 `crypto.api.java.jca.yaml` 33 条，覆盖 Signature、Cipher、MessageDigest、Mac、KeyAgreement、KeyPairGenerator、KeyFactory、SecretKeyFactory、SecureRandom；`getInstance` 只记配置，`sign`/`verify`/`doFinal` 才记执行，`Cipher` 方向需同变量 `init` 证明，动态算法保持 unknown。
- **Provider 与 Bouncy Castle**：v1.4.3 首版新增 `crypto.api.java.provider_bc.yaml` 13 条，覆盖 Provider 注册/查询、BC/PQC Provider 构造、SM2Signer、SM3Digest、SM4Engine、AESEngine；Provider 来源与算法调用分层，依赖存在不等于算法使用。v1.4.8 扩充后内置规则为 30 包 / 443 条 / 590 符号，Java 68 条（JCA 47 + Provider/BC 21）。
- **Maven/Gradle 静态依赖**：`inventory/manifests.py` 解析 `pom.xml`、`build.gradle(.kts)`、`gradle.lockfile`/`*.lockfile`，区分 direct/transitive、scope/configuration、optional、profile 条件与动态版本；拒绝 Maven DTD/ENTITY，使用 `defusedxml`；不执行构建、不下载依赖、不运行插件。
- **受控 JAR 分析**：新增 `inventory/jar.py` 与 `cryptaloom jar inspect`。只读 Manifest、`pom.properties` 与 class 字节码，不加载/执行/落盘解压；限制 archive/entry/class/解压总量/压缩比/entry 数，拒绝 Zip Slip、symlink、重复 entry、加密 entry 与异常压缩比；字节码命中使用独立 `BYTECODE_CALL`、固定 C1 candidate，不进入 `CALLS_API` 图边。解析依赖与安全边界见 [ADR-0021](docs/decisions.md#adr-0021)。
- **Java benchmark 与端到端**：新增 `scripts/benchmark_java.py`、Java development/heldout 合成样本与标注、`docs/reports/benchmarks/java-latest.json` 和 `tests/integration/test_java_e2e.py`；Java 指标独立展示，不并入 Python/C/C++ 平均。

### Changed（Java 真实语料加固，2026-11-25）

- **真实语料基准**：新增 `benchmarks/corpus/real-java.json`、`scripts/fetch_java_real_corpus.py` 与 `scripts/benchmark_java_real.py`；固定 Tink 1.15.0、Nimbus JOSE+JWT 9.40、Shiro crypto-cipher 2.0.5、bcprov 1.80、Spring Security Crypto 6.3.3 共 3,645 个 Java 文件，SHA-256 校验，development/heldout 划分。
- **常量传播与类型解析**：`static final` 同类字段支持 str/int/float/bool、字符串拼接、整数算术、括号、cast、一元正负与条件表达式；字段后置求值并检测循环；`_authorized_type` 先处理 FQN，项目内同名类阻止 wildcard import 覆盖；`run()` 预扫描全部 class/interface/enum/record。新增 `JcaConstants.java`、`WildcardShadow.java` 与 2 个定向测试。
- **高频 JCA/BC 规则**：`crypto.api.java.jca` 33 → **47**（1.4.7），`crypto.api.java.provider_bc` 13 → **21**（1.4.8）；新增 KeyGenerator、KeyStore、CertificateFactory、SSLContext、CipherInputStream/OutputStream、SecretKeySpec、IvParameterSpec、PBEKeySpec、SM2Engine、GCMBlockCipher、OAEPEncoding、Ed25519Signer、X25519Agreement；补 `Cipher`/`SM2Engine`/`GCMBlockCipher` 的 init 方向上下文。
- **真实语料结果**：872 → **1,120** findings（+248，全部 C2 confirmed，0 candidate，0 删除）；`algorithm unknown` 409 → **370**（SecureRandom `nextBytes`/`generateSeed` 语义修正 -139，新增动态算法 +100）；heldout 项目贡献 +161；40 条新增命中抽样逐行核对，40/40 为真实 API。常量阶段单独消融为 872，真实语料直接增益 0，报告中未包装成提升。
- **边界文档**：`docs/detection-boundaries.md` 增加常量传播、wildcard 优先级、跨类接收者、密钥规格 usage unknown 与真实语料 precision/recall 限制；完整实测见 `docs/reports/java-real-corpus-2026-11-25.md`。

### Fixed（Java 报告与 UI 兼容，2026-11-25）

- **Cipher 方向不再冒充分组模式**：Java `Cipher.init`/`doFinal`/`update` 的 `ENCRYPT_MODE`/`DECRYPT_MODE` 参数名由 `mode` 改为 `direction`；`SM2Engine.init` 同步修正。CBOM 对旧数据中的 `mode=encrypt/decrypt` 做兼容识别，只导出 `cryptaloom:direction`，不再产生 `mode: other` 与 `unknown_mode` 警告。Java 夹具 CBOM 警告从 619 降至 608（`unknown_mode` 11 条归零），JSON/HTML/SARIF/CBOM 四种报告均正常生成。
- **`key_generation` 标准映射补齐**：`usage_type=key_generation` 映射为 `primitive=other`，`operation=key_generation` 映射为 `cryptoFunctions=["keygen"]`；原先 KeyGenerator 资产在 CBOM 中显示 `primitive=unknown` / `functions=unknown`。
- **前端回归**：新增 Java `key_generation`/`java.jca` 资产页测试，确认新用途、操作和库名按 API 原值渲染、筛选不依赖硬编码枚举；前端 `vitest` 38 passed，`npm run build`（tsc + vite）通过。
- **真实语料不变**：修复只改变参数命名和 CBOM 映射，真实 5 项目复跑仍为 872 → 1,120 findings（+248，0 删除，0 candidate），parse coverage 100%。

### Changed（CBOM algorithmFamily 优化，2026-11-26）

- **EC/RSA 方案族识别**：Java `Signature.getInstance("SHA256withECDSA"/"SHA256withRSA")` 的配置资产现在可由 `digest` 识别为 ECDSA / RSASSA-PKCS1；`Cipher` 的 `RSA/ECB/OAEP...` 与 Bouncy Castle `OAEPEncoding` 写入 `padding=oaep`，映射为 RSAES-OAEP；`RSA/ECB/PKCS1Padding` 在 `mode=ecb` + `padding=pkcs1v15` 时映射为 RSAES-PKCS1。仅有加密用途、padding 缺失的旧资产不默认 PKCS#1。
- **通用密钥族不再误报 mapping gap**：裸 `ec`/`rsa` keygen、KeyFactory、无 padding/digest 的配置无法唯一确定 ECDSA/ECDH 或 RSAES/RSASSA，CBOM 省略 `algorithmFamily` 并写 `cryptaloom:algorithm_family_status=ambiguous`；summary 新增 `ambiguous_algorithm_families`。这类有意省略不再计入 `unmapped_algorithm_family`，真正未登记的算法 ID 仍会产生 warning。
- **Java 夹具结果**：新扫描 `scn_90b2e0377b2a44cc87ddae60` 仍为 128 assets / 128 findings；CBOM warning 608 → **589**，`unmapped_algorithm_family` 19 → **0**。全部 29 个 EC/RSA 资产中 16 个获得标准族、13 个保留为 ambiguous；旧扫描 `scn_a18...` 也能导出 589 warnings / 17 ambiguous，无 `unknown_mode`，且不会把缺 padding 的旧 `mode=ecb` 猜成 RSAES-PKCS1。
- **验证**：全量 `pytest -q` **4,492 passed / 9 skipped**；`ruff format --check .` 274 文件、`ruff check .`、`mypy src` 90 源文件、`check_docs_links.py` 371 链接均通过；JSON/HTML/SARIF/CBOM 四格式与 CBOM Schema 校验通过。

### Verification（v1.4 完成后本地全量，2026-11-25）

- Windows 11 x64 + CPython 3.14.10：`pytest` **4,489 passed / 9 skipped**（9 项为 symlink 权限或 Poco 环境缺失）；`ruff format --check .` 274 文件通过；`ruff check .` 通过；`mypy src` **90 个源文件**通过。
- Web UI：Vitest **38 passed**（含 Java `java.jca`/`key_generation` 资产页用例）；`npm run build`（`tsc --noEmit` + Vite）通过。
- Java 定向：`test_java_detector.py` 11 passed、`test_java_manifests.py` 5 passed、`test_java_jar.py` 8 passed、`test_java_e2e.py` 1 passed；Java benchmark development/heldout 的 detection、confirmed、precision、semantic、library、provider 均为满分，avoidable unknown 为 0，但仅限合成单人标注语料。
- Web/Playwright/Electron 数字沿用 2026-11-25 收口时点（Vitest 38；v1.4 前为 37，新增 Java 用例后 38；Playwright 15、真实 Electron 1）；本轮 Java 改动未新增浏览器用例，也未重跑托管 CI。

### Fixed（本地 API、桌面壳与工作台收口，2026-11-25）

- **本地 API 请求守卫**：新增 `api/security.py` 的 `LocalRequestGuard`；`Host` 只接受回环名，缺失/外部 Host 返回 403；非安全方法拒绝外部 `Origin`、`Origin: null` 与 `Sec-Fetch-Site: cross-site`，回环开发端口（Vite/Playwright）不受影响。`GET` 仍不检查 `Origin`，文档同步澄清“无 CORS 头”只限制跨源读取、不阻止跨站写。
- **健康检查与数据生命周期**：`/api/health` 增加 `service="cryptaloom"`；新增 `GET /api/admin/backup` 下载 SQLite 一致性快照（临时文件响应后删除）；`ProjectRepository.delete` 在同一事务内拒绝删除含 `queued`/`running` 扫描的项目，API 返回 409。
- **Electron 桌面壳**：Windows AppUserModelID 对齐为 `io.cryptaloom.desktop`；健康检查解析 JSON 并要求 `status=ok`、`service=cryptaloom`、非空 `version`；加载前校验 `<meta name="cryptaloom-ui">`；新增受限 IPC `cryptaloom:choose-directory` / `cryptaloom:quit`，preload 暴露 `chooseDirectory()`/`quit()`，只接受回环页面帧。
- **工作台项目上下文**：新增 `ProjectScopeProvider`，顶栏“当前项目”与资产/PQC/Guomi/迁移/验证/图页面共享选择；选择写入 hash `project` 查询参数，刷新可恢复。资产页严格使用全局选择，评估类页面保留页面本地回退；PQC/Guomi/Migration/Validation 切换项目后不再展示旧项目结果。
- **项目配置与数据安全 UI**：项目行增加“选择目录”“配置”“删除”；配置弹窗复用扫描字段并调用 `PUT /api/projects/{id}/scan-config`；设置页增加“下载数据备份”、清理前明确不自动备份、桌面端“退出桌面应用”走 IPC；新建/删除项目联动全局选择。
- **布局、主题与无障碍**：资产表压到 8 列 / 986px 最小宽度，1320×880 桌面窗口无横向滚动；每页大小可选 10/25/50/100（默认 10）；`theme-bootstrap.js` 在 React 前写入 `data-theme`；在线状态每 15 秒轮询 `/api/health`；资产抽屉与项目配置弹窗使用 `useDialogFocus`（Tab 循环、Escape、焦点恢复）。
- **测试与文档**：API 集成测试新增 Host/Origin、备份、活动扫描删除与 helper 用例；Web 新增页面大小、项目配置、设置备份/桌面退出、抽屉焦点用例；Playwright 新增 `v12.spec.ts`（1320、全局上下文、项目配置/增删、备份、主题首帧、抽屉键盘）与可选真实 Electron 验收；新增 [ADR-0020](docs/decisions.md#adr-0020)，同步 Web UI、安全边界、架构、开发、兼容、发布、E2E/集成说明与 README。

### Verification（API/UI 收口时点，Java 前基线；当前基线见上）

- Windows 11 x64 + CPython 3.14.10：`pytest` **3,854 passed / 2 skipped**；`ruff check`、`ruff format --check`、`mypy`（88 源文件）通过；`npm run typecheck`、`lint`、`format:check`、Vitest **37 passed**、`npm run build` 通过。该数字已被 v1.4 完成后的 **4,489 passed / 9 skipped、90 源文件**取代，仅保留为收口时点记录。
- Playwright **15 passed**（真实 API + Vite + SQLite fixture）；真实 Electron 45 薄壳验收 **1 passed**（1320×880 窗口、页面标记、健康服务标识、桌面桥与退出 IPC）。
- 本轮未触发/重跑任何托管 workflow；GitHub Actions 暂停约束未变。

### Added（同类检测算法对照与真实语料消融）

- **C++ `auto` 初始化器类型推断**（`detection/c_detector.py`）：`auto* p = new T(...)` 与 `auto x = std::make_shared<T>()` / `std::make_unique<T>()` 从初始化器提取类型，参与既有 `TYPE_REFERENCE`/C1 匹配；任意工厂模板实参、`static_cast`、`decltype(auto)` 不推断。Botan `048552f9` 423 → 434 findings（+11 真实类型引用：6 `AutoSeeded_RNG`、3 `PK_Signer`、1 `PK_Verifier`、1 `TLS::Client`），114 confirmed 不变，0 删除、0 错误归属。新增位置为 6 条 `src/examples/`、4 条 `src/lib/`、1 条 `src/tests/`，全部 C1/candidate。
- **Python 接收者链追踪**（`detection/python_detector.py`）：`_resolve_expr_target` 按显式工厂与 self-returning fluent 方法解析接收者，支持多行 `Cipher(...).decryptor()` 与 `CertificateBuilder().subject_name(...).sign(...)`；深度上限 12，未知接收者保持 unknown。7 个真实项目 533 → 546 findings（confirmed 530 → 543，candidate 3 → 3）：Paramiko +6（AES 解密 C3，均在 `paramiko/` 源码实现），pyOpenSSL +7（5 `X509.sign` + 2 `CertificateBuilder.sign`，C2，均在 `tests/`）；0 删除，增量 13/13 人工核验为真；其余 5/7 项目零变化。
- **C++ `auto` 直接构造与花括号初始化推断**（`detection/c_detector.py`）：除 `new` / `make_shared` / `make_unique` 外，支持 `auto signer = Botan::PK_Signer(...)` 与 `auto signer = Botan::PK_Signer{...}`；类型名仍经规则符号表过滤，`std::string` 等普通类型不命中。Botan `048552f9` 434 → 445 findings（+11 真实类型引用：7 `PK_Signer`、4 `PK_Verifier`），confirmed 114 不变，0 删除；**11 条全部位于 `src/tests/`**，仍为 C1/`TYPE_REFERENCE`。
- **C++ 同词法作用域接收者类型绑定**（`detection/c_detector.py`）：`_collect_receiver_types` 只把同一词法作用域内可证明的唯一 crypto 类型绑定到变量，支持参数、局部声明、`auto` 初始化器、range-for；lambda 可读取外层捕获，lambda 内局部不泄漏，重载按函数定义节点区分。`PK_Signer* signer; signer->sign_message(...)` 先尝试 `Botan::PK_Signer::sign_message`，未知/冲突接收者只保留裸方法名、不命中。Botan `048552f9` 445 → 602 findings（+157：77 `sign_message`、78 `verify_message`、2 `randomize`；confirmed 114 → 191，candidate 331 → 411），0 删除。新增 157 条中 77 confirmed、80 candidate；80 条 candidate 全部来自常规解析失败后的恢复解析。位置为 `src/tests/` 148、`src/examples/` 6、`src/cli/` 3、`src/lib/` 0，共 19 个文件；**当前仅 Botan 包登记这 3 条方法规则，不能外推为 C++ 方法调用普遍覆盖。**
- **C++ 词法命名空间接收者解析**（`detection/c_detector.py`）：`_collect_receiver_types` 把当前节点所在的 `namespace Botan { ... }` 与 `using namespace` 一起作为候选命名空间，未限定局部类型 `PK_Signer signer;` 可绑定到 `Botan::PK_Signer`，仍遵守“唯一候选才解析”。Botan 602 → 608（+6 confirmed C2，全部在 `src/lib` 生产代码：`keypair/keypair.cpp` 62/67/74、`tls/tls_callbacks.cpp` 168/178、`x509/x509_obj.cpp` 160），Crypto++ 35 → 35，0 删除；全量 3829 passed / 2 skipped。
- **Python 多级 fluent 接收者链**（`detection/python_detector.py`）：对 `node.func` 为 `ast.Attribute` 的调用统一先解析 `node.func.value`，再拼 `target.attr` 查规则；未知接收者仍为 unknown。曾同时实现的 `self.<attr>` 字段绑定在 7 个真实项目零增量，已回退。7 项目合计 546 → 549：pyOpenSSL +3 C2 `certificate_builder_sign`（`tests/test_ssl.py` 241/257/281），其余 6 项目零变化，0 删除；全量 3830 passed / 2 skipped。
- **C++ `using Ns::Type;` 导入声明解析**（`detection/c_detector.py`）：把单类型 using 声明映射为完全限定名，用于类型引用、接收者类型和调用符号解析；同一短名指向两个不同目标时保持未解析。Botan 608 → 608，Crypto++ 35 → 45（+10 C1 candidate，全部为生产源码类型引用：`scrypt.cpp:92` 的 `PKCS5_PBKDF2_HMAC<SHA256>`、`donna_32/64.cpp` 的 `SHA512` 等），0 删除；全量 3832 passed / 2 skipped。
- **Python 显式参数注解绑定**（`detection/python_detector.py`）：函数参数注解（含 `Optional[...]` 单一目标）可证明接收者类型，参数无注解时仍占位以阻止外层同名绑定泄漏；`Union` 多目标、重赋值后失配仍保守静默。7 项目 549 → 554：PyJWT +5 confirmed C2（`jwt/algorithms.py` 683/688/761/914/926，RSA/ECDSA 签名验签，均为生产代码），其余 6 项目零变化，0 删除；全量 3836 passed / 2 skipped。
- **夹具与验证口径**：新增 `test_enclosing_namespace_qualifies_local_receiver_type`、`test_multistage_fluent_builder_receiver`、`test_using_declaration_qualifies_type_reference_and_receiver`、`test_ambiguous_using_declarations_stay_unresolved`、参数注解正/负/失效用例；每项均以真实语料全量 SQLite 对比，增量逐条人工核验，局部语料结论不外推为普遍能力。
- **规则与包版本**：`crypto.api.python.cryptography` 1.4.0 新增 `certificate_builder_sign`（`crypto.x509.certificate_builder.sign`，C2/`AST_CALL`）；`crypto.api.python.pyopenssl` 1.2.0 为 `pyopenssl.sign` 增加 `crypto.pyopenssl.x509.sign`；`crypto.api.cpp.botan` 1.1.0 新增 `pk_signer_sign`（`Botan::PK_Signer::sign_message`）、`pk_verifier_verify`（`Botan::PK_Verifier::verify_message`）、`rng_randomize`（`Botan::AutoSeeded_RNG::randomize`）三条 C2/`AST_CALL` 方法规则。注册表 **28 包 / 373 条 / 294 `api_detection` / 522 符号**。
- **夹具与报告**：新增 `auto make_shared` / `auto new` / `auto` 直接构造 / `auto` 花括号 / 任意工厂负例测试，以及类型化接收者、未知接收者、range-for、lambda 捕获/遮蔽、`FakeSigner::sign_message` 负例；Python 正例增加多行 `Cipher(...).decryptor()` 与 builder fluent 链，边界增加跨函数 builder 不命中。报告 [`docs/reports/algorithm-benchmark-2026-11-24.md`](docs/reports/history.md#report-algorithm-benchmark-2026-11-24) 增加“有效性与通用性复核”章节。

### Evaluated（未采纳）

- C++ `using`/`typedef` 别名展开：Botan 全库仅 4 个 `using X = Botan::...`，无一指向现有规则类型；Crypto++ 的 `typedef` 多为策略模板包装，真实增益预期极低，不实现。本轮采纳的是 `using Ns::Type;` 导入声明，不是别名定义。
- 完整 Java 切片/typestate 不跨语言移植；只采纳“受限对象依赖链”和“接收者/数据依赖可证明”原则。
- 深度 local include 闭包：现有单跳闭包之外未做同语料消融，保留为未验证假设，不宣称无效。

### Verification

- 定向测试 **1,937 passed**；全量 `pytest` **3,828 passed / 2 skipped**；合成 benchmark development 110/118 confirmed、117/118 candidate-inclusive、precision 1.0，heldout 55/60、60/60、precision 1.0，与改动前逐项相同。通用性证据仍有限：C++ 方法新增 148/157 在 Botan 测试、`src/lib/` 为 0；Python 13 条中 7 条在 pyOpenSSL 测试、5/7 项目零变化。
- 本轮四项逐项全量回归：**3,829 / 3,830 / 3,832 / 3,836 passed，2 skipped**（每项完成后各跑一次），定向 `test_c_detector.py` / `test_python_detector.py` 与 `ruff`、`ruff format --check` 均通过；四项均在多个真实密码项目复扫并以 SQLite 全量键对比确认 0 删除后才本地提交，未 push、未触发托管 CI。

## [1.2.0] - 2026-11-22

v1.2「运行时基线升级 + CBOM 标准化输出」：**Python 最低版本提升到 3.14、Node.js 提升到 26 LTS、Electron 提升到受支持的 45.4.1，并移除 Windows 7/8/8.1 与老 glibc 发行版支持；新增 CycloneDX 1.7 CBOM 只读导出（CLI/API/Web），随包官方 Schema 离线校验。** 运行时基线是破坏性变更：仍在使用 Python 3.11–3.13、Node 22 或 Windows 7/8/8.1 的用户应继续固定 `v1.1.0` Release。桌面安装包按用户决定继续暂停发布（原因从 Electron EOL 变为安装包未签名；2026-11-24 恢复本地运行与本地打包，托管发布仍暂停）。

### Added（C++ 检测缺口与常见库扩展，2026-11-24）

- **C++ 类型引用检测**：新增 `MatchKind.TYPE_REFERENCE` 与 `EvidenceType.TYPE_REFERENCE`，从 `declaration` / `parameter_declaration` / `field_declaration` / `alias_declaration` 的类型文本提取具名类型，支持模板实参内层类型（如 `std::unique_ptr<Botan::TLS::Client>`）、唯一 `using namespace` 与词法命名空间（`namespace CryptoPP { SHA256 hash; }`）解析；本文件同名类会遮蔽导入名。类型命中固定为 C1/candidate，绝不升级为 confirmed 调用。
- **C++ 规则包**：`crypto.api.cpp.botan` 10 条、`crypto.api.cpp.cryptopp` 12 条；覆盖 RNG、哈希/分组密码/MAC 工厂、PK 签名验签、TLS，以及 Crypto++ 的哈希/对称/MAC 类型、RSA/ECDSA、PBKDF2。Botan 工厂参数由 evaluator 解析（哈希 `_digest`、分组密码 `_cipher` 含 SM4、`HMAC(SHA-256)` → `hmac-sha256`）。
- **C 规则包**：`crypto.api.c.nettle` 9 条、`libgcrypt` 6 条、`bearssl` 7 条、`nss` 8 条；加解密、签名验签与摘要上下文按方向拆分为独立规则，`PK11_CipherOp` 等方向未定接口保持 `operation_type: unknown`。
- **Python 规则包**：pyOpenSSL 5、PyJWT 2、passlib 8、argon2-cffi 3、bcrypt 3、python-jose 4、M2Crypto 5、ecdsa 2、rsa 5；口令哈希的 hash/verify 拆开，JWT 类规则解析 `algorithm` 参数映射 HS/RS/PS/ES/EdDSA。
- **注册表与策略**：规则注册表 28 包 / 369 条 / 290 `api_detection` / 517 符号 / 51 算法 / 28 库；新增 15 个检测包与 `crypto.libraries.extended`、`crypto.libraries.python_extended`；`crypto.algorithms`、`crypto.libraries` 升至 `1.5.0`；PQC `1.4.0` 将 bcrypt 显式路由到 `pqc.hash.extended`，避免落入 fallback unknown。
- **夹具与测试**：新增 45 个正/负/边界夹具，夹具总数 112；`test_rule_coverage` 的逐符号/逐规则/负例零命中契约全部通过。
- **低误报加固**：新增仅 C/C++ 生效的 `include_hints` 作用域围栏。Nettle 的裸名 `curve25519_mul` 与 Crypto++ 内部 Donna 辅助函数同名，曾在 Crypto++ 语料产生 162 条错误归属；已删除该裸名，仅保留 Nettle 特有的 `curve25519_mul_g`，并对 Nettle/libgcrypt/BearSSL/NSS、OpenSSL `HMAC_*`、GmSSL 规则按密码头文件名围栏。围栏只丢弃无对应头的命中，不构成实现归属证明；库自身源码使用本地短头名时会被抑制，这是低误报取舍。
- **真实库复核**：四仓库（Botan/Crypto++/libgcrypt/Nettle，3,071 个源文件）复扫得到 557 findings（151 confirmed / 406 candidate）；Crypto++ 由初版 172 条降至 35 条，Nettle 自身源码由 206 条降至 16 条（其本地 `"sha2.h"` 等短头名被围栏抑制，消费者使用 `<nettle/...>` 时正常命中）。



- **libsodium 口令哈希拆分**（包 `1.2.0`）：原 `argon2id_pwhash` 一条拆为 `argon2id_pwhash` / `argon2i_pwhash` / `pwhash_generic`，修正 `pwhash_argon2i.c` 调用被错误归为 Argon2id 的问题，并补上三个 `crypto_pwhash_argon2i*` 符号。`crypto_pwhash` 的第八参数为 `crypto_pwhash_ALG_ARGON2ID13/ARGON2I13` 宏或 `crypto_pwhash_alg_argon2id13()/argon2i13()` 访问函数时，evaluator 写入明确变体；变量与 `alg_default` 保持 unknown。PyNaCl 语料 algorithm unknown 34 → 27。
- **PyNaCl 公开 API 规则**（新包 `crypto.api.python.pynacl` `1.0.0`，5 条 / 9 符号）：`SecretBox`（XSalsa20-Poly1305/AEAD）、`SigningKey`/`VerifyKey`（Ed25519）、`PrivateKey`/`PublicKey`/`Box`（X25519 密钥交换）、`SealedBox`（X25519 公钥加密）。只匹配公开类构造，不按方法名猜方向；消费者样本 9 条 finding、unknown 0。
- **注册表与策略**：规则注册表 11 包 / 264 条 / 201 `api_detection` / 380 符号 / 50 算法 / 13 库；新增 `argon2id`、`argon2i`（RFC 9106）、`xsalsa20` 算法登记与 `pynacl` 库登记；PQC 策略 `1.3.0` 将 Argon2/XSalsa20 显式路由，避免静默落入 fallback unknown。
- **真实库反馈报告**：[`docs/reports/real-library-rule-feedback-2026-11-24.md`](docs/reports/history.md#report-real-library-rule-feedback-2026-11-24)。pyOpenSSL（15 findings/7 unknown）与 paramiko（55/22）的未知逐条核对为诚实未知，未新增规则；benchmark heldout 55/60、candidate 60/60、precision 1.0 与改动前一致，全量 2969 passed / 2 skipped。

### Changed（桌面壳本地能力恢复，2026-11-24）

- **桌面端工作台 UI 重构（2026-11-24）**：Web UI 从横向导航改为左侧分组侧边栏 + 顶部上下文栏，增加显式浅色/深色主题与桌面端视觉体系；统一卡片、表单、表格、状态和焦点样式；总览增加“添加项目/查看扫描”主操作与首次使用引导，项目页改为双列表单和项目面板，设置页增加主题选择与数据目录复制，资产表合并发现/复核状态并固定操作列；Electron 壳启用 `autoHideMenuBar`、应用名与 Windows AppUserModelID、最小菜单，并更新启动/错误页与过期 `1.0.0 wheel` 文案。Web 单测 32 项、Playwright E2E 8 项、`typecheck`/`lint`/`build` 通过；未触发托管 CI。
- **Electron 桌面壳恢复本地运行与本地打包**（[ADR-0019](docs/decisions.md#adr-0019)）：`npm run start --workspace cryptaloom-desktop` 可实机启动（查找已装 CLI → `cryptaloom serve` → 健康检查 → 同源加载 Web UI → 退出清理自启进程）；`npm run dist:win|dist:linux --workspace cryptaloom-desktop` 可在本机产出 NSIS/AppImage/deb，写入 `release-desktop/`（gitignore，仅自用/演示）。
- **托管 CI 与 Release 的打包发布继续暂停**：`ci.yml` 的 `desktop` job 仍只做 `main.js`/`preload.js` 语法检查与 `electron --version` 解析；`release.yml` 的 `desktop` job 保持 `if: false` 与 `(PAUSED)`，`publish.needs` 仍只含 `python-dist`；不提交新的 Release。暂停约束为 CI 额度与安装包 unsigned。
- 文档同步：README/README.en、CONTRIBUTING、兼容矩阵、架构总览/分发、安装页、发布流程、安全边界、CLI 指南与 ADR-0013/0015/0017 注记统一到“本地可用、托管发布仍暂停、unsigned 显式披露”的口径。
- **文档结构整理（2026-11-24）**：新增 [`docs/README.md`](docs/README.md) 作为按角色/场景的文档总索引与单一事实源清单；规则编写、外部包与版本发布三篇合并为 [`docs/rules-authoring.md`](docs/rules-authoring.md)；语义说明并入 [`docs/detection-boundaries.md`](docs/detection-boundaries.md) 附录 A；PRD 与 v0.5 依赖分析移入 [`docs/archive/`](docs/archive)；[`docs/reports/README.md`](docs/reports/README.md) 按“当前基线 / 里程碑 / 试点矩阵 / 性能”重排；新增 [`scripts/check_docs_links.py`](scripts/check_docs_links.py) 校验全仓相对链接与锚点。

### Added（v1.2 CBOM 标准化输出，2026-11-23）

- **v1.2.1 规范核验与字段映射**：确认 CycloneDX **1.7**（2025-10-21 发布，1.x 最终版）为默认目标，对应 **ECMA-424 第 2 版（2025-12）**；Schema 固定官方 tag **1.7.2**（2026-09-17）。新增 [CBOM 字段映射](docs/user-guide/cbom.md#cbom-mapping) 与 [ADR-0018](docs/decisions.md#adr-0018)：原生字段只填有证据支撑的值，标准没有的语义走 `cryptaloom:` properties，映射不出省略 + warning，不猜测。
- **v1.2.2 只读适配器**：新增 `cryptaloom.cbom`（`mapping.py`/`adapter.py`），消费 `ReportService.build()` 同一事实源 payload，输出 `(bom, warnings, summary)`；不写库、不改内部 JSON。多用途不合并、unknown/candidate 保留标识、重复资产去重、多版本库保留多组件、稳定排序（serialNumber UUIDv5 派生，timestamp 为唯一非确定字段）。新增 `tests/unit/test_cbom_adapter.py`（18 用例，含内部族表与注册表一致性守护）。
- **v1.2.3 CLI/API 导出与离线校验**：`report --format cbom`（stdout 纯 JSON、摘要走 stderr；`--output` 写文件并列出 warning）；API `GET /api/scans/{id}/report?format=cbom` 下载与 `GET /api/scans/{id}/cbom` 信封（BOM+warnings+summary+schema 来源），与 CLI 同一 adapter。随包 `src/cryptaloom/cbom/schema/`（bom-1.7 + cryptography-defs，draft-07，`referencing.Registry` 解析相对 `$ref`，离线可用）；`jsonschema>=4.23,<5` 升为运行时依赖。校验失败给出 JSON Pointer 路径、原因、Schema tag 与导出器版本。新增 `tests/unit/test_cbom_schema.py`（7）、`tests/integration/test_cbom_export.py`（8）与 [CBOM 使用指南](docs/user-guide/cbom.md)（PowerShell 示例）。
- **v1.2.4 展示与互操作**：Web 扫描详情新增「CBOM 导出」面板（下载入口 + 规范/Schema tag/资产数/完整性/warning 列表，全部来自 API 信封，不硬编码统计）；新增公开 demo fixture `examples/cbom-demo/`（真实扫描导出 `demo.cbom.json`，`scripts/export_cbom_demo.py` 可再生）；`tests/integration/test_cbom_interop.py`（5）断言实际导出通过官方 Schema、证据扩展逐项保留、产物是含 `cryptoProperties` 的 CBOM 而非普通 SBOM。CI distribution job 的 sdist→wheel round-trip 增加 CBOM Schema 随包断言；`tests/unit/test_packaging_config.py` +3。

### Added（v1.2 质量加固，2026-11-23）

- **Python 规则 +87**：cryptography 1.3.0（+64：哈希族补全、AEAD 全家族构造+方法、Cipher 加解密生命周期、KDF 构造+derive、Ed448/X448、Fernet、DSA/DH、CMAC/Poly1305/HMAC、算法/模式描述符引用含 ARIA、私钥/证书加载）；stdlib 1.2.0（+4：sha224/sha3_384/sha3_512、`getattr(hashlib, name)` 动态分发 C1 候选）；pycryptodome 1.1.0（+19：哈希族、ChaCha20/DES3、AES/ChaCha20-Poly1305 生命周期）。注册表 253 rules / 194 api_detection / 365 符号。
- **算法注册表 1.3.0**：24 → 47 项；`pqc-migration` 1.2.0：13 → 17 rules，新算法全部显式路由（MAC/对称 legacy 分类），强制路由测试通过。
- **检测器语义**：Python 绑定失效（哨兵重赋值/歧义保守静默/纯标注 AnnAssign 跳过）、内联构造接收者（`AESGCM(key).encrypt(...)`）、描述符引用证据；C 函数式宏单层可证明展开 + 局部可证明函数指针追踪（命中保留书写被调名，目标写入 provenance）。
- **evaluator/CBOM**：AEAD/KDF/Cipher/Fernet/Ed448/X448 语义分支；ARIA 描述符不再误判为 AES；`hmac-sm3` 归一化为 `sm3-hmac`；CBOM 新算法族与 Ed448/Curve448 曲线，Fernet/ConcatKDF 无官方族诚实省略。
- **夹具与测试**：12 个新夹具（Python 9 + C 3），夹具总数 64；`tests/unit/test_v12_quality_hardening.py`（65 用例）；rule_coverage 1176 / semantic_rules 595 用例。
- **真实项目实测工具与证据**：`scripts/benchmark_python_oss.py`（jwcrypto/PyJWT/python-ecdsa 只读扫描）；benchmark 归档 `docs/reports/benchmarks/v1.2-quality-after.json`、Python/C 矩阵快照 `docs/reports/pilots/{python-oss,crypto-oss}-20261123/summary.json`、汇总报告 [`docs/reports/v1.2-quality-hardening-2026-11-23.md`](docs/reports/history.md#report-v1.2-quality-hardening-2026-11-23)。

### Changed（v1.2 质量加固，2026-11-23）

- **扫描上限**：`MAX_FINDINGS_PER_SCAN` 5000 → 20000。wolfSSL 全量 5791 条命中此前会在 5000 处截断（仅分析 838/1619 文件）；findings 按文件流式落库、报告层上限 100000，截断仍写 warning。
- **benchmark 打包快照再生**：dev confirmed recall 0.8644→0.9322、candidate-inclusive 0.9153→0.9915；heldout 0.7→0.9167、candidate-inclusive 0.7833→1.0；两 split precision/semantic/library 均保持 1.0。
- **文档同步**：rules-coverage（253 条/365 符号/64 夹具/逐规则表）、detection-boundaries §10–§12、semantics §10、architecture/overview §10、ADR-0006 漏报边界注记。

### Fixed（v1.2 质量加固，2026-11-23）

- **指针命中符号**：函数指针解析不再把 hit.symbol 替换为目标符号（保留书写被调名 `fn`），消除 benchmark 尾匹配 FP 与 `dc-pp-indirect` 漏报；宏展开命中仍用目标符号（宏字面改写调用文本）。
- **ARIA 描述符**、**AnnAssign 无 value 崩溃**、**hmac-sm3 注册表 identity** 三个实现 bug（由新增测试发现并修复）。

### Changed

- **Python 基线**：`requires-python` 从 `>=3.11` 改为 `>=3.14`；classifier 改为 3.14；ruff `target-version = "py314"`；mypy `python_version = "3.14"`；CI 矩阵改为 Python 3.14 × Ubuntu/Windows，coverage 与 distribution/browser/release 固定到 3.14。Python 3.15.2 曾做隔离安装评估，因 `tree-sitter==0.26.1` 无 cp315 wheel、源码编译需要 MSVC/gcc，暂不纳入支持矩阵。
- **Node 基线**：`.nvmrc` 从 22 改为 26；根 `package.json` 的 `engines.node` 从 `>=22` 改为 `>=26`；本机验证使用 Node 26.13.1 / npm 11.20.0。
- **Electron 基线**：`apps/desktop/package.json` 从 `22.3.27` 升到 `45.4.1`（Chromium 156 / Node 24，上游支持至 2027-04-27）；`package-lock.json` 同步；移除 `main.js` 中为 Windows 7 GPU 驱动保留的默认关闭硬件加速逻辑；CI desktop job 仍只做语法与运行时解析检查。
- **平台范围**：当前支持收窄为 Windows 10/11 x64 与 Ubuntu 22.04+/Debian 12+ x86-64；Windows 7/8/8.1、老 glibc 发行版、32 位 Windows 不再支持。历史 1.0.0 桌面包只作为历史产物保留说明。
- **GitHub Action**：`action.yml` 默认 `python-version` 改为 `3.14`，`setup-python` 与 `upload-artifact` 对齐当前 major；文档示例同步。
- **版本与文档**：`__version__`、根/Web/桌面 `package.json` 统一为 `1.2.0`；新增 ADR-0017（运行时基线），并在 ADR-0001/0003/0013/0015 顶部标注部分取代；README、兼容矩阵、安装指南、开发环境、安全边界、分发架构、发布流程同步。
- **桌面发布**：`release.yml` 的 `desktop` job 继续 `if: false`，`publish.needs` 仍只含 `python-dist`；本次不恢复桌面安装包发布。

### Added（v1.1.7 审计修复，2026-11-23）

- **sdist 携带 Web 资源**：`pyproject.toml` sdist include 增加 `/apps/web/dist` 与 `/hatch_build.py`，并用 `artifacts` 覆盖 gitignore；`hatch_build.py` 的 `CRYPTALOOM_REQUIRE_WEB=1` 守卫扩展到 sdist；`scripts/package.py` 统一产出 wheel + sdist（`build`/`pyproject_hooks` 进入锁定文件），`release.yml` 不再单独构建第二份 sdist。CI `distribution` job 新增 sdist→wheel round-trip 断言（`cryptaloom/web/index.html` 必须存在）；新增 `tests/unit/test_packaging_config.py`（4 用例）。修复前从 sdist 重建的 wheel 是 API-only（审计 P1，已随 v1.1.0 Release 分发）。
- **截断按来源分解**：walker 新增 `manifests_scanned`/`entries_dropped_files`/`entries_dropped_dirs`/`source_files_dropped`/`depth_limited_dirs` 计数并写入 scan summary（附加键，schema 不变）；报告 `coverage.truncation` 块给出条目上限丢弃源文件数、max_depth 剪枝目录数、finding 导出丢弃数与图截断标志，旧扫描缺键时显示 null（“未记录”），不再用布尔 `truncated` 冒充文件数。`coverage.statistics` 增加 `manifests`、`excluded_dirs`/`excluded_files` 拆分（`excluded` 组合键保留兼容）。
- **benchmark 覆盖状态进入四格式**：新增打包快照 `src/cryptaloom/detection/benchmark_status.json`（由 `scripts/update_benchmark_status.py` 从最新归档生成）与 `cryptaloom.detection.benchmark.benchmark_status()`；JSON/HTML/SARIF 报告 `coverage.benchmark` 与 Web UI（新 `GET /api/benchmark`）展示同一快照（合成语料、single_review、dev/heldout 样本与分子/分母指标）。新增 `tests/unit/test_benchmark_status.py`（快照与归档逐项一致）、`tests/integration/test_api.py` benchmark 端点用例、`apps/web/src/pages/ScanHistory.test.tsx`（3 用例：截断行/分解计数、benchmark 快照、旧扫描“未记录”）。
- **托管 C++ 回归基线**：`cpp-oss-regression.yml` 的 pytest 增加 `-s`，测试打印实测 parsed/analyzed/failed/ratio/findings；首次托管执行成功（run 45046799574，Poco 1.15.4），基线归档 `docs/reports/cpp-oss-regression-baseline.md`。

### Fixed（v1.1.7 审计修复，2026-11-23）

- **供应链**：`package-lock.json` 的 299 个 `registry.npmmirror.com` resolved 统一为 `registry.npmjs.org`（版本与 integrity 不变，`npm ci` 校验通过）；`npm audit` 恢复可复核（6 个 moderate，全部位于暂停发布的 electron-builder 开发链，无 high/critical）；`pip-audit -r requirements-dev.txt` 无已知漏洞。`action.yml` 安装改用 `-c requirements-dev.txt` 约束，依赖闭包与 CI 锁定一致（审计 H-02/H-04）。
- **发布与治理**：`v1.1.0` Release 取消 Pre-release 标记并设为 Latest（tag/资产不变，与“首个正式 Release”叙事一致）；`main` 启用分支保护（禁 force-push/删除，保留直接 push）；`release.yml` 顶层权限降为 `contents: read`，仅 `publish` job 保留 `contents: write` + `actions: read`。README/Action 指南/兼容矩阵明确私有仓库的 `uses:` 可见性边界。
- **陈旧元数据**：wheel 分类器从 `Development Status :: 2 - Pre-Alpha` 改为 `4 - Beta`；Web 顶栏与验证页移除过期的 `v0.9` 徽标前缀。

### Verification

**v1.2 质量加固阶段（2026-11-23，本地全量）**

- Windows 11 x64 + CPython 3.14.10：`pytest --cov --cov-fail-under=85` **2,905 passed / 2 skipped**；coverage **86.69%**（gate 85%）；ruff check/format（258 文件）、mypy（87 源文件）通过；Node 26：ESLint/Prettier/tsc 通过、Vitest **32 passed**、Vite build 通过。
- Benchmark（同语料同口径）：dev confirmed 102/118→110/118、candidate-inclusive 108/118→117/118；heldout 42/60→55/60、candidate-inclusive 47/60→60/60（missed=0）；precision/semantic/library 全 1.0，FP=0。
- 真实项目：jwcrypto（同试点 commit）45→101 全 confirmed；PyJWT 28、python-ecdsa 32；C/C++ 9 仓库解析率 78.54% 与 v7 一致，wolfSSL 上限修复后全量 5791 条。

**v1.2 CBOM 阶段（2026-11-23，本地全量复验）**

- Windows 11 x64 + CPython 3.14.10：`pytest` **2,044 passed / 2 skipped**（较基线 +41 CBOM 用例：adapter 18 / schema 7 / export 8 / interop 5 / packaging 3；跳过项仍为 POSIX path semantics 与未设置 `CRYPTALOOM_POCO_DIR` 的 Poco regression）；coverage **86.55%**（gate 85%）；ruff check/format（255 文件）、mypy（87 源文件）通过。
- Node 26.13.1：Vitest **32 passed**（+2 CBOM 面板用例）；ESLint、Prettier、`tsc`、Vite build 通过。
- 打包实测：wheel、sdist 与 sdist→wheel 重建均含 Web 资源与两份 CBOM 官方 Schema（tag 1.7.2）；隔离安装后 Web UI 可发现、`cryptaloom --version` = 1.2.0，安装态 wheel 离线校验仓库 demo CBOM 通过；composite action 产物（SARIF/JSON/HTML）正常；Windows 安装脚本 install→uninstall round-trip 通过（wheel 要求 Python ≥3.14，系统默认 3.13 被正确拒绝，需显式指定 3.14 解释器）。
- 互操作：`examples/cbom-demo/demo.cbom.json`（真实扫描导出：3 个 cryptographic-asset + 2 个 library 组件，compositions `complete`）通过随包官方 Schema 校验，证据扩展逐项保留，无绝对路径泄漏。
- 托管 CI（commit `638488c`，含 `5ebe950` 全部 CBOM 改动）：run 45054101095 **12/12 job success**（Python 3.14 × Ubuntu/Windows、Web ×2、Playwright ×2、distribution ×2 含 CBOM Schema 随包断言的 sdist round-trip、desktop ×2、composite action、dependency audit）。

**运行时基线升级阶段（commit `9f04b6e`）**

- Windows 11 x64 + CPython 3.14.10：`pytest` **2,003 passed / 2 skipped**（较迁移基线 +14 新用例）；ruff check/format、mypy（83 源文件）、coverage gate 通过。
- Node 26.13.1：Vitest 30 passed（+3）；ESLint、Prettier、`tsc`、Vite build 通过；Electron 45.4.1 的 `main.js`/`preload.js` 语法检查通过。
- 打包实测：wheel 与 sdist 均含 3 个 Web 资源与 benchmark 快照，wheel 分类器 `4 - Beta`；sdist→wheel round-trip 重建后 `cryptaloom/web/*` 3 条目齐全。
- 托管 CI（commit `9f04b6e`）：run 45046782090 **12/12 job success**（Python 3.14 × Ubuntu/Windows、Web ×2、Playwright ×2、distribution ×2 含 sdist round-trip、desktop ×2、composite action、dependency audit）。
- 托管 C++ 回归：run 45046799574 success，Poco 1.15.4 实测 parsed=7287 / analyzed=7628 / failed=341 / ratio=0.9553 / findings=53，基线归档 `docs/reports/cpp-oss-regression-baseline.md`。

## [1.1.0] - 2026-11-22

v1.1「品牌迁移、检测可信度与基础质量」：**CryptaLoom 品牌、人工标注 benchmark、C/C++ 解析与库归属、语义质量、扫描性能与四格式统一覆盖统计。v1.1.0 是仓库首个正式 GitHub Release，发布 wheel、sdist、安装脚本与 SHA256；Electron 桌面包继续暂停，不随本次发布。**

### Added

- **v1.1.3 人工标注检测 benchmark**：新增 `benchmarks/` 合成语料 22 个文件（development 14 / heldout 8；Python/C/C++）与 223 个规范化调用点真值（dev 153 / heldout 70），三分 `crypto`/`non_crypto`/`out_of_scope` 与 `positive`/`negative`/`boundary`；真值来自 API 语义知识而非规则输出，标注诚实记为 `single_review`、`origin.kind=synthetic`、Apache-2.0。新增 `scripts/benchmark_detection.py`、PowerShell 入口 `scripts/run_detection_benchmark.ps1`、`tests/unit/test_detection_benchmark.py`（8 用例）与首份基线 `docs/reports/benchmarks/v1.1.3-baseline.json`。指标逐项带分子/分母，candidate 不计为误报，解析率不当作 recall。
- **v1.1.4 C 规则缺口补齐**：`crypto.api.c.wolfssl` 增加 `wc_InitRng`/`wc_RNG_GenerateBlock`/`wc_RNG_GenerateByte`（usage=random），`crypto.api.c.libsodium` 增加 `crypto_box_seal`（usage=public_key_encryption，x25519）；两包升至 1.1.0，新增正例夹具调用与 `tests/unit/test_v114_c_rule_gaps.py`（5 用例）。
- **v1.1.5 语义规则补齐**：stdlib 拆分 `random.source`（仅 `os.urandom`，library=os）并新增 `random.secrets`（`secrets.*`，library=secrets）；cryptography 新增 `ec.generate_private_key`（algorithm=ec、usage=unknown）；`crypto.libraries` 登记 `secrets` 并升至 1.3.0。新增 `tests/unit/test_v115_semantic_quality.py`（9 个反例）。
- **v1.1.6 性能治理**：`detection/engine.py` 增加按字节规模选择 auto worker（`AUTO_BYTES_PER_WORKER=2_000_000`），`detection/pool.py` 增加 `analyze_files` 批量入口；新增 `scripts/profile_scan_stages.py`、`tests/unit/test_v116_scan_performance.py`（3 用例）与前后性能数据。600 文件同机数据集：auto 7.54 s/373.3 MB → 4.63 s/91.8 MB（−39% 时间 / −75% 内存），findings/parsed/graph/assets 完全一致。
- **v1.1.7 统一扫描覆盖统计**：scan summary 新增 `files_unsupported` 与 `findings_unknown`；报告 `coverage` 新增统一 `statistics`/`findings_breakdown`/`rule_coverage`/`note`，JSON/HTML/SARIF/Web UI 全部从同一 summary 派生；HTML 与扫描记录页新增覆盖/命中状态表；新增 `tests/unit/test_v117_coverage_report.py`（2 用例，断言四格式逐字段一致）。

### Changed

- **规则库规模**：10 包 / 143 条规则 = 107 `api_detection` + 24 `algorithm_registry` + 12 `library`，262 个检测符号；`crypto.api.python.stdlib`、`crypto.api.python.cryptography`、`crypto.api.c.libsodium`、`crypto.api.c.wolfssl` 均升至 1.1.0/1.2.0，`crypto.libraries` 升至 1.3.0。
- **语义求值**：keyed BLAKE2（`key=` 参数存在）判为 MAC 而非摘要；`secrets` 调用归到 `secrets` 库而非 stdlib/os；新增 EC 私钥生成识别。语义守卫允许 evaluator 基于参数证据细化用途/operation，但偏离规则默认值必须在 `semantic_basis` 给出超出基础注释的 documented 理由。
- **扫描并行策略**：auto 不再无条件取 CPU 上限，小字节项目回退串行；显式 `--workers N` 不受影响。批处理保持提交顺序、逐文件错误隔离、finding 上限与取消语义。
- **文档与报告**：新增 `docs/reports/v1.1.3`–`v1.1.7` 版本报告与 `v1.1-summary.md`；同步 README、规则覆盖/编写指南、Web UI、数据模型、报告索引与 benchmark 说明中的计数、覆盖口径和已知限制。
- **文档现状同步（v1.1.7 收口）**：README/README.en、CONTRIBUTING、SECURITY、兼容矩阵、发布流程、架构总览/分发、开发环境与安装页统一到 v1.1.7 里程碑；明确当时发行版本为 `1.0.0`、无 tag/Release、桌面包暂停发布（v1.1.0 发布已改变该状态），并修正数据模型页对 v1.0 历史扫描缺失 summary 键的读取说明。
- **文档复核（2026-11-22）**：修正发布产物可用性措辞（无公开 Release）、PRD 中 v1.0 安装/升级“未实现”的过期表述、Playwright 6→8、历史试点报告规则数 138→当前 143，并补跑检测 benchmark 归档 `docs/reports/benchmarks/v1.1.7-after.json`。

### Fixed

- **benchmark 真值分类**：产品 `UsageType` 不含 `key_generation`/`library_initialization`/`password_hashing`/`password_verification`；相关站点统一标 `usage_determinable=false`、真值 usage=unknown，Argon2 pwhash 对齐 `kdf`、`X509_verify` 对齐 `certificate`，C 的 EVP 选择子标 `out_of_scope`。
- **覆盖报告不再暗示全部成功**：不支持语言（JS/TS/Java/Go/Rust）与解析失败独立计数，不再与成功分析混同；candidate/unknown/confirmed/parse failure 分开展示，并明确“未发现密码调用不代表代码中不存在密码学”。
- **v1.0 性能误解**：auto worker 在小文件项目上比串行慢 1.78×、内存高 4.1× 的根因是进程启动/注册表反序列化与逐文件 IPC；已用字节启发式与批处理修正，且不改变任何扫描结果。

### Added（此前批次：C 规则包）

- **独立 C 密码库规则包**：新增 `crypto.api.c.mbedtls`（7 条 / 20 符号）、`crypto.api.c.libsodium`（8 条 / 18 符号）、`crypto.api.c.wolfssl`（8 条 / 28 符号），覆盖 AES-GCM、ChaCha20-Poly1305、Ed25519、Argon2id、TLS 上下文/握手/记录 IO 与 SHA-256；`crypto.libraries` 登记 `mbedtls`、`libsodium`、`wolfssl` 并升至 1.2.0。该批加入后为 10 包 / 138 条 = 103 检测 + 24 算法 + 11 库、257 个检测符号；v1.1.4–v1.1.5 再增至 143 条 / 262 符号。
- **9 个新夹具**：`mbedtls`、`libsodium`、`wolfssl` 各一组 positive/negative/boundary C 文件，C 夹具总数 34。

### Changed

- **CryptaLoom 品牌统一（v1.1.2）**：仓库名、Python 包与 import 命名空间 `cryptaloom`、CLI `cryptaloom`、`python -m cryptaloom`、wheel 文件名、`cryptaloom.sqlite3`、默认数据目录、`CRYPTALOOM_*` 环境变量、报告 schema（`cryptaloom.report/v1` 等）、SARIF `automationDetails.id`/fingerprint 键/`informationUri`、规则包前缀、API `title`、报告 generator、Web UI 标题与品牌标记、安装/卸载提示、`action.yml` 与 Electron `appId`/`productName` 全部统一为 CryptaLoom。不保留旧名称别名。
- **桌面壳打包与发布暂停**（ADR-0015，v1.1.1 决策）：`release.yml` 的 `desktop` job 保留但以 `if: false` 关闭，`publish` 不再依赖它，GitHub Release 只含 `python-dist` 产物；`ci.yml` 的 `desktop` job 改为仅做 `main.js`/`preload.js` 语法检查与运行时解析检查，不再构建安装包、不再上传桌面 artifact。原因：Electron 22.3.27 已于 2023-10-10 结束上游安全维护（Chromium 108 / Node 16.17.1），且安装包未签名。CLI 与本地 Web 继续维护。
- **CI 不再锁定 Electron 版本**：移除 `desktop` job 中的硬断言（`electron !== '22.3.27'` 即抛错），改为只打印声明的版本；升级由 ADR-0015 决策并单独验证，不再被 CI 阻断。
- **C/C++ 条件编译恢复解析**：常规 tree-sitter 解析报错时，把 `#if`/`#ifdef`/`#ifndef`/`#elif`/`#else`/`#endif` 行替换为等长空格后重解析；仅在错误数严格减少时采用，`#if 0` 仍按常量求值丢弃。命中带 `preprocessor_relaxed=true`，引擎强制 `candidate`/C1 并写明“无法确认该分支会被编译”。
- **库归属证据门从 OpenSSL 推广到全部已登记 C 库**：`_library_conflict()` 要求同库公开头文件（`openssl/`、`gmssl/`、`mbedtls/`、`sodium`、`wolfssl/`、`wolfcrypt/`）或本库源码树路径（`crypto/`、`ssl/`、`providers/`、`src/libsodium/`、`library/`、`tf-psa-crypto/`、`wolfcrypt/src/`）作为正向证据；`semantic_basis` 记录 `attribution:<library>:public_header|project_internal_header|symbol_only`，`symbol_only` 强制 candidate/C1。
- **有界传递 include 证据**：对引号 include 向下解析一层，允许测试 harness（如 `cmptest.h` → `sodium.h`）记录公开头文件来源；只在扫描根内解析，拒绝绝对路径与 `..`，且不展开公开密码头自身的条件兼容分支（避免 wolfSSL 的 OpenSSL 兼容 include 污染归属）。
- 文档同步：`docs/rules-coverage.md`、`docs/rules-authoring.md`、`docs/architecture/overview.md`、`docs/user-guide/cli.md`、`docs/detection-boundaries.md` §11.7、`rules/README.md`、`README.md`、`README.en.md`。

### Fixed

- **真实 C/C++ 解析率**：9 仓库矩阵从 69.4%（6,632/9,562）提升到 78.54%（7,510/9,562）；独立探针从 68.9%（6,507/9,445）提升到 78.19%（7,385/9,445），1,388 个文件通过条件编译放宽解析恢复；失败从 2,927 降到 2,052。
- **独立库误归因**：Botan 的 `src/lib/compat/sodium/sodium.h` 仍为 libsodium candidate；wolfSSL 自带 OpenSSL 兼容层仍为 `library=openssl` candidate；libsodium 自身测试的 `test/default/*.c` 经 `cmptest.h` 传递包含后由 13 条 confirmed 提升到 84 条，剩余 3 条因 `cmptest.h` 自身语法错误保持 candidate。
- 新规则包在 v7 矩阵中共 580 条 confirmed（libsodium 84、Mbed TLS 12、wolfSSL 484）；总 findings 10,695 = confirmed 3,413 + candidate 7,282。

## [1.0.0] - 2026-11-22

v1.0「稳定版与可分发」：**在 v0.9 验证闭环之上完成打包、per-user 安装/卸载、Electron 桌面壳、GitHub Action/SARIF、外部规则包、数据库备份恢复、跨版本兼容、性能基线、真实开源试点与发布流程。桌面要求按最新任务书从 Tauri 改为 Electron 22。Windows 7 仅桌面外壳兼容，官方 CLI 仍要求 Python 3.11+；安装包 unsigned。静态命中、单次验证和计划接受仍不代表风险、合规或迁移完成。**

### Added

- **SARIF 2.1.0**：`ReportFormat.sarif` 与 `build_sarif()`；每条结果 `level=note` 并声明静态识别，含规则、相对 URI、`partialFingerprints`、finding/scan/algorithm/status 属性、invocations/limitations/coverage；CLI `report --format sarif` 与 API `format=sarif`。
- **GitHub composite Action**：根 `action.yml` 与 `scripts/ci_scan.py`；生成 JSON/HTML/SARIF，写 `GITHUB_OUTPUT`/`GITHUB_STEP_SUMMARY`，接受扫描退出码 0/3，可选 `--fail-on-scan-failure`；默认只上传报告 artifact，不上传源码。
- **数据库备份/恢复**：`Database.backup_to()`/`restore_from()`（online backup、integrity check、schema 识别、拒绝覆盖/同库/外来库/更新 schema）；CLI `data backup`、`data restore --yes`，恢复前自动写 `pre-restore-<timestamp>.db`；`data clear` 保留。
- **分发**：`hatch_build.py` 把 `apps/web/dist` 打入 wheel 的 `cryptaloom/web`；`scripts/package.py` 构建 wheel/安装脚本/SHA256；`packaging/windows/install.ps1|uninstall.ps1` 与 `packaging/linux/install.sh|uninstall.sh` 为 per-user 安装，卸载默认保留数据，`-PurgeData`/`--purge-data` 才删除并校验路径。
- **Electron 桌面壳**：删除 `apps/desktop/src-tauri`，新增固定 Electron `22.3.27` + electron-builder `26.18.0` 的 `main.js`/`preload.js`；发现或启动本地 CLI、健康检查后加载 `http://127.0.0.1:8765/`、单实例复用、只清理自己启动的进程树、错误页、CSP、导航锁、sandbox/contextIsolation、默认关闭硬件加速；Windows NSIS per-user 与 Linux AppImage/deb，`build.npmRebuild=false`。
- **外部规则包**：`rules/registry.py::build_runtime_registry()` 读取 `CRYPTALOOM_RULE_PACKS`，加载 YAML/JSON，复用 Pydantic/质量门/重复 ID 校验；重复 `rule_pack_id` 启动失败；CLI/API 全部改用 runtime registry。
- **跨版本兼容测试**：v7 建库/项目保留/迁移 v8、v7 备份恢复后再迁移、旧库升级后 API health 返回 1.0.0/schema 8 且项目可读。
- **日志脱敏**：验证命令 adapter 对 argv、stdout、stderr 的临时目录和 secret 替换为 `<temp>`/`<redacted>` 后再截断；测试覆盖 stdout/stderr 双泄漏。
- **性能基准** `scripts/benchmark_scan.py`：600 文件、1,200 调用、进程树峰值采样；`docs/reports/performance-baseline-v1.0.md` 与 JSON。
- **真实 OSS 试点**：`latchset/jwcrypto 1.6.1`（commit `f957dd83…`）扫描 18/12 文件、45 findings，PQC 8/12/25、Guomi 31/12/2，证据在 `docs/reports/pilots/jwcrypto-1.0.0/`，分析见 `docs/reports/jwcrypto-pilot.md`。
- **发布与文档**：`docs/compatibility.md`、`user-guide/install.md`、`user-guide/github-action.md`、`release-process.md`、`plugin-development.md`、`rules-update-process.md`、`security-boundaries.md`、`reports/v1.0-acceptance-report.md`；`scripts/checksums.py`；CI/release 的 Electron 与安装脚本往返 job。

### Changed

- 版本升至 `1.0.0`；SQLite schema 保持 v8；根/Web/Desktop 版本一致。
- `apps/web/src/api.ts` 通过 `window.cryptaloomDesktop.apiBaseUrl` 识别桌面壳，移除 Tauri 检测；由于 Electron UI 与 API 同源，`api/app.py` 删除全部 CORS 中间件，API 不再返回 CORS 头。
- `scripts/generate_icons.py` 图标输出改为 `apps/desktop/assets`；`scripts/package.py` 文档改为 Electron。
- `ci.yml` desktop job 改为 Electron 22 语法/版本/构建检查；distribution job 增加 Windows/Linux 安装脚本隔离 HOME 往返；新增 composite Action 实跑 job；`release.yml` 构建 NSIS/AppImage/deb 并生成跨产物 `SHA256SUMS`。
- 任务书桌面要求改为 Electron；README/README.en/CHANGELOG 更新到 v1.0。

### Fixed

- **C++ 头文件解析覆盖率**：`.h` 先按 C 解析，报错才回退 C++ 并按 ERROR/missing 数量选树；解析视图归一化 `*_API`、`*_EXPORT`、`__declspec`、`*_DEPRECATED`、`*_BEGIN_NAMESPACE`、`EXTERN_C_BEGIN`、`extern template class` 等声明标注，并限制只改写声明位置，避免把 `FN_NOEXCEPT = 256`、`WIN32_FILE_ATTRIBUTE_DATA` 这类值/类型当成宏清空。原始 excerpt/行号不变。真实 Poco 1.15.4 解析成功从 1,952/7,628（25.6%）提升到 7,198/7,628（94.4%），剩余 430 失败；已知 OpenSSL 命中集合未变化。新增 `tests/integration/test_cpp_oss_regression.py` 与每周 `cpp-oss-regression` workflow，固定 Poco commit 并断言解析率 ≥90%、失败 ≤600。
- **真实密码/TLS 仓库矩阵与库归属**：新增 `scripts/benchmark_crypto_oss.py`、`scripts/summarize_crypto_oss.py`，覆盖 OpenSSL、Tongsuo、GmSSL、Mbed TLS、wolfSSL、Botan、Crypto++、libsodium、OpenSSH portable 共 9 个固定 commit 仓库；第二批 Crypto++/Botan/OpenSSL/wolfSSL 声明宏归一化把整体独立探针解析率从约 61.0% 提升到 68.9%（6,507/9,445），Crypto++ 16.2%→70.7%、Botan 75.2%→90.2%。检测引擎新增 `_library_conflict()`：外部密码库头文件或缺少 `openssl/` 证据的 `HMAC` 家族命中降级为 `candidate`/C1，`ssl_local.h` 作为 OpenSSL 本地证据；Botan 3 条、Crypto++ 4 条、wolfSSL 99 条共 106 条原 confirmed 被纠正，独立库的 C/C++ OpenSSL confirmed 清零。证据见 `docs/reports/crypto-oss-matrix-2026-11-22.md` 与 `docs/reports/pilots/crypto-oss-20261122/summary.json`。
- electron-builder 在 workspace 下 prune 掉 `7zip-bin` 导致 `ENOENT chmod 7za.exe`：显式安装 workspace devDependencies，并用 `build.npmRebuild=false` 阻止生产依赖重装。
- 桌面图标原放在 `apps/desktop/build/`，被 `.gitignore` 的 `build/` 规则排除，导致 CI 找不到 `icon.ico`；图标迁移到 `apps/desktop/assets/`，`buildResources` 与 Windows/Linux 图标路径同步。
- Linux deb 构建缺少 `homepage`、作者邮箱与 maintainer；补齐 `package.json` 元数据与 `linux.maintainer`。
- Ubuntu runner 上执行 `electron --version` 触发 SUID sandbox fatal；版本检查设置 `ELECTRON_DISABLE_SANDBOX=1` 并传 `--no-sandbox`。
- Electron 关闭窗口后遗留后端：只终止自己启动的进程树（Windows `taskkill /T /F`），复用已有服务时不杀。
- Windows 安装脚本文案与 Electron 对齐；CLI 安装目录 `CryptaLoom` 与桌面 `CryptaLoom Desktop` 分离，避免互相覆盖。

### Security

- Electron 22.3.27 已 EOL，固定版本是为 Windows 7 外壳兼容；风险与缓解写入 `docs/security-boundaries.md`。
- API 无认证但默认仅绑定 loopback；无 CORS 头；Electron `sandbox=true`、`nodeIntegration=false`、`contextIsolation=true`。
- 安装包 unsigned；SHA256 只证明完整性，不证明发布者身份。

### Validation

- 详细证据、实测范围与未达标项见 [`docs/reports/v1.0-acceptance-report.md`](docs/reports/history.md#report-v1.0-acceptance-report)。Windows 安装/启动/卸载与 Electron 窗口已实测；Linux 脚本与 Electron 构建由 CI 覆盖，本地未实机验证；Windows 7 完整功能不在支持范围。
