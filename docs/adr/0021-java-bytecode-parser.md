# ADR-0021：Java 字节码解析依赖与无 JVM 的 JAR 读取边界

| 项目 | 内容 |
|---|---|
| 状态 | Accepted（2026-11-25，v1.4.5） |
| 日期 | 2026-11-25 |
| 决策者 | 项目所有者（用户）/ AI Agent 执行 |
| 相关阶段 | v1.4.5 JAR 静态元数据和字节码发现 |
| 影响范围 | `src/cryptaloom/inventory/jar.py`、`pyproject.toml`、`requirements-dev.txt`、`docs/compatibility.md`、`docs/security-boundaries.md`、`docs/user-guide/cli.md`、`docs/reports/v1.4-summary.md` |

## 背景

v1.4.5 要求安全读取 JAR，不加载、不执行 JAR；如需字节码分析，先选用维护良好的解析工具并说明 Windows 兼容性。CryptaLoom 的运行时基线是 CPython 3.14；引入 JVM、GraalVM 或外部 `javap` 会把“静态读取”变成“需要 JDK 环境”的依赖，也会扩大攻击面。

## 决策

1. **不使用 JVM、不调用 `javap`**：JAR 只按 ZIP 读取，`.class` 文件用纯 Python 解析；不加载类、不执行代码、不落盘解压。
2. **选用 `javainspect==1.1.0`**：其 `parse_class_bytes` 直接解析常量池、方法、字段与 `Code` 属性；发布 wheel 为 `py3-none-any`，Windows/Linux 均可安装，不依赖本机 JDK。实测可解析 JDK 24 编译的 class 文件。
3. **固定传递依赖**：`javatools==1.6.0`、`CT3==3.4.0.post5`、`six==1.17.0`；在 `pyproject.toml` 声明 `javainspect>=1.1,<2`，在开发锁定文件固定精确版本。
4. **安全优先于覆盖**：`zipfile` 预检拒绝绝对路径、盘符、`..`、NUL、加密 entry、symlink、重复 entry、超限 entry 与异常压缩比；高压缩比拒绝整个 archive。单 class 读取与累计解压都有上限。
5. **证据分层**：字节码命中使用独立 `EvidenceType.BYTECODE_CALL`，固定 `C1` / `candidate`，不写成 `AST_CALL`，不进入 `CALLS_API` 图边，不冒充源码 confirmed。
6. **不读取密钥材料**：只读 Manifest、`pom.properties` 与 `.class`；不读取私钥、密钥库或密码。

## 备选方案

| 方案 | 结果 | 未采用原因 |
|---|---|---|
| A. 调用本机 `javap` 或启动 JVM | 解析最完整 | 需要 JDK、进程执行与 classpath 信任，违背“不执行 JAR”，跨平台与安全成本高 |
| B. 自研最小 class parser | 零第三方依赖 | 常量池/属性/指令边界维护成本高，容易在恶意 class 上出错 |
| **C. 纯 Python `javainspect` + `zipfile` 预检（采用）** | 无 JVM、Windows/Linux 可用、可控资源上限 | 依赖较新，长期维护性需跟踪；复杂反射/动态分派仍不建模 |
| D. 完全不做字节码，只读 Manifest | 最小攻击面 | 无法满足 v1.4.5 的常见 JCA/JCE 字节码发现要求 |

## 后果

### 正面

- 用户无需安装 JDK 即可检查 JAR；
- 不执行目标代码，不落盘解压，资源上限明确；
- 字节码与源码证据分开，报告不会把 JAR 命中当成源码 confirmed。

### 负面 / 限制

- `javainspect` 1.1.0 较新，传递依赖较旧；需在升级时重新跑恶意 archive 与 JDK 24 fixture；
- 字节码只覆盖可稳定定位的常见 JCA/JCE 调用；反射、动态分派、跨方法别名不建模；
- JAR 当前只通过 `cryptaloom jar inspect` 使用，不进入 `scan` walker/API/报告；
- 无源码行号，location 使用 bytecode offset + method scope。

## 验证

`tests/unit/test_java_jar.py` 8 用例覆盖元数据、JCA/BC 发现、动态算法 unknown、自定义类不误报、Zip Slip/duplicate/symlink、zip bomb、archive/entry/class 上限、坏 class 不中断其他 entry、manifest 续行与 CLI；夹具 `tests/fixtures/detection/java/jar/cryptaloom-jca.jar` 为 5 classes、24 bytecode calls。
