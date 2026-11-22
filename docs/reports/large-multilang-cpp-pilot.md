# 大型多语言 / C++ 压力测试（v1.0）

日期：2026-11-22
测试对象：CryptaLoom `1.0.0`；合成语料 + Poco master 1.15.4。
性质：**补充压力测试与解析器修复验证，不是新的真实 OSS 验收结论**。合成语料验证受控语法与容量；Poco 验证真实项目覆盖边界。两者都不能替代逐条人工审计。

> 2026-11-22 后续：9 个真实密码/TLS 仓库矩阵经 P0/P1 修复后，独立探针解析率为 7,385/9,445（**78.19%**），仍未达到“真实 C/C++ 普遍可用”；库归属已收紧为同库正向头文件/源码树证据门，跨库同名 confirmed 不再确认。见 [`crypto-oss-remediation-2026-11-22.md`](crypto-oss-remediation-2026-11-22.md)。

## 1. 结论

先前测试并非全部在 Python 上：仓库一直有 C/C++ 检测夹具、Python 夹具、前端 TypeScript 测试和依赖清单测试。但真实大型 C++ 项目试点确实缺失，本次补上了两组：

| 测试 | 规模 | 修复前 | 修复后 |
|---|---|---:|---:|
| 合成多语言项目 | 1,100 个源文件、19,775 行 | 900/900 解析成功，3,200 条 confirmed | 无变化 |
| Poco master 1.15.4 | 7,664 个 C/C++ 文件、60.6 MB 源码 | 7,628 分析 / **1,952 解析成功（25.6%）** / 5,676 失败 | 7,628 分析 / **7,198 解析成功（94.4%）** / **430 失败（5.6%）** |

最重要的变化不是命中数，而是**解析覆盖率**：`.h` 双语法回退和声明宏归一化把 Poco 的解析失败从 5,676 降到 430。修复后，大型现代 C++ 项目在解析层面已基本可用，但仍有约 5.6% 的文件失败；C/C++ 规则覆盖 OpenSSL/Tongsuo/GmSSL，并在 2026-11-22 后增加 Mbed TLS/libsodium/wolfSSL。因此准确结论是：

> **C++ 解析覆盖已从不可用提升到基本可用，但还不能宣称“所有大型现代 C++ 项目完整支持”。**

## 2. 测试环境与对象

| 项 | 值 |
|---|---|
| 引擎 | CryptaLoom `1.0.0`，当前工作区（`fa4c8f4` 加本轮解析器改动） |
| 主机 | Windows 11，Python 3.13.4，x64 |
| 合成语料 | `release-test/complex-multilang-20261122`，由 `scripts/generate_complex_multilang_project.py` 生成 |
| 真实项目 | `pocoproject/poco` master，commit `97157f4fa4dc2cb4918153c7d76aa958676af230`，`POCO_VERSION 0x010F0400`（1.15.4），commit 时间 2026-11-21 |
| 修复前数据 | `release-test/poco-data-20261122`，scan `scn_c7f18d040c814113830f8efc` |
| 修复后数据 | `release-test/poco-data-fixed5-20261122`，scan `scn_66ac62ac8062409aa65c2911` |

合成语料组成：

| 语言/类型 | 文件数 | 说明 |
|---|---:|---|
| C++ `.cpp` | 400 | 命名空间、模板类、4 个已知 OpenSSL 调用/文件，注释/字符串/`#if 0` 干扰 |
| C++ `.hpp` | 100 | 内联函数、`EVP_DigestSignInit/Final` |
| C `.c` | 200 | HMAC + GmSSL SM4 调用，注释/`#if 0` 干扰 |
| C `.h` | 100 | 仅声明，不产生命中 |
| Python `.py` | 100 | `hashlib`、`hmac`、`os.urandom`、`ssl` |
| Java / Go / Rust | 50 + 50 + 50 | 真实语法与密码调用，但 v1.0 只发现、不分析 |
| JavaScript / TypeScript | 25 + 25 | 前端语法，v1.0 只发现、不分析 |
| 清单 | 7 | CMake、vcpkg、Conan、go.mod、Cargo.toml、pom.xml、package.json |

预期命中：C++ `400×4 + 100×2 = 1,800`；C `200×5 = 1,000`；Python `100×4 = 400`；合计 **3,200**。如果注释、字符串或 `#if 0` 中的 `MD5_Init`/`SHA1_Update`/`EVP_sha1` 被误报，结果会高于 3,200。

## 3. 合成项目结果

| 指标 | 结果 |
|---|---|
| `status` | `partial` |
| 文件遍历 | 1,107 个（1,100 源码 + 7 清单） |
| 被分析 | 900（C++ 500、C 300、Python 100） |
| 解析成功 | **900 / 900（100%）** |
| 解析失败 | 0 |
| 命中 | **3,200**，全部 `confirmed_static` / C2，0 candidate，0 degraded |
| 语言分布 | C++ 1,800；C 1,000；Python 400 |
| 库分布 | OpenSSL 2,400；GmSSL 400；Python stdlib/ssl 400 |
| 图谱 | 4,000 节点 / 8,000 边，达到硬上限并截断 |
| 扫描墙钟 | 9.449 s（含 CLI 启动、落库、图谱；内部 started→finished 约 5.31 s） |

`partial` 的原因不是解析失败，而是固定图谱上限：3,200 个资产加上文件/API/算法节点超过 4,000 个节点，边也达到 8,000。报告的 warnings 还记录了 `Cargo.toml` 清单格式不被当前解析器支持。

这组结果证明：

- 简单 C++ 调用形态可被 tree-sitter 正确解析；
- C/C++ 注释、字符串和 `#if 0` 中的诱饵没有进入命中；
- 1,100 文件规模下检测本身可在约 5 秒内完成；
- **但“解析成功”只适用于生成器产生的受控语法，不能单凭它外推真实 C++。**

## 4. 真实 Poco 结果与修复

Poco 是成熟的 C++ 类库，包含 Foundation、Net、Crypto、NetSSL、Data 等模块。修复前、后的对比：

| 指标 | 修复前 | 修复后 |
|---|---:|---:|
| 扫描文件 | 8,101 | 8,101 |
| 扫描字节 | 48,686,970 | 48,686,970 |
| 被分析 | 7,628 | 7,628 |
| 解析成功 | 1,952（25.6%） | **7,198（94.4%）** |
| 解析失败 | 5,676（74.4%） | **430（5.6%）** |
| 命中 | 53（50 confirmed / 3 candidate） | 53（50 confirmed / 3 candidate） |
| 图谱 | 4,000 节点 / 3,999 边，截断 | 同上 |
| 扫描墙钟 | 14.101 s | **8.52 s** |

修复后命中的规则仍是：TLS context 25、RSA 公钥加密 9、解密 8、密钥生成 5、digest 3、证书校验 2、RSA keygen 1。命中的真实位置包括 `Crypto/src/DigestEngine.cpp`、`Crypto/src/ECKeyImpl.cpp`、`Crypto/src/EVPCipherImpl.cpp`、`Crypto/src/EVPPKey.cpp`。

修复前后按 `path + rule_id` 比较，已知命中集合没有新增也没有丢失；总命中仍为 53。这说明本次归一化没有把已知 OpenSSL 调用改没，但**不能证明未解析文件中没有漏报**，漏报边界仍由 5.6% 的解析失败限定。

### 4.1 修复内容

**1）`.h` 双语法回退。** `discovery/walker.py` 仍把 `.h` 归为 C（C 头文件是常见情形），但检测器增加 `header` 参数：只有 `.h` 先用 C 语法解析，出现语法错误才用 C++ 语法重试；两棵树按 ERROR/missing 节点数比较，少者胜，平局保留 C。`.c` 文件不启用 C++ 回退，避免把 C 源文件按 C++ 语义解析。

**2）声明宏归一化。** 只修改解析视图，不改原始命中行、excerpt 和行号。已处理：

- `class/struct + *_API`、`*_EXPORT`、`*_EXPORT_ATTR` 等 ABI 标注（函数式导出宏如 `HPDF_EXPORT(...)` 不按此规则删除）；
- `__declspec(dllexport/dllimport)`、`visibility("default")`；
- `*_DEPRECATED` 标注；
- `*_BEGIN_NAMESPACE` / `*_END_NAMESPACE`；
- `EXTERN_C_BEGIN` / `EXTERN_C_END`；
- `extern template class`；
- `POCO_APP_MAIN`、`*_IMPLEMENT_EXCEPTION`、`*_DECLARE_EXCEPTION`、`*_EXPORT_CLASS`、`REFERENCEOBJECT`、`CppUnitMain`、`REMOTING_SPECIALIZE_SERVER_HELPER` 等顶层声明宏；
- `*_NODISCARD`、`*_ATTRIBUTE_*`、`*_EXP_DEFN` 等属性标注；
- `namespace A::B {` 的 C++17 嵌套写法（仅保留第一级命名空间以维持括号平衡）和 `__cdecl` / `__stdcall` 等调用约定标注。

归一化只作用于声明位置：`FN_NOEXCEPT = 256`、`IdentifierToken::KW_NOEXCEPT`、`WIN32_FILE_ATTRIBUTE_DATA`、`FILE_ATTRIBUTE_NORMAL` 等值或类型不会被当成宏清空；导出宏出现在 `POCO_DECLARE_EXCEPTION(Zip_API, ...)` 的参数里时也不会被单独改写，整行由顶层声明宏规则处理。预处理器行整体跳过，避免把 `#define Foundation_API ...` 当成一次使用。C/C++ 通用宏展开仍未实现，`#define SIGN sm2_sign` 后的 `SIGN()` 仍是已知漏报。

**3）固定回归。** 新增 `tests/integration/test_cpp_oss_regression.py`：用 `CRYPTALOOM_POCO_DIR` 指向固定 commit 的 Poco，断言被分析文件 ≥7,600、解析成功 ≥7,000、解析失败 ≤600、解析率 ≥90%、命中 ≥50，并检查 `Crypto/src/DigestEngine.cpp` 的已知 digest 命中。新增 `.github/workflows/cpp-oss-regression.yml`，每周和手动运行，固定 commit `97157f4...`，不跟随 master 漂移。

### 4.2 修复后仍失败的 430 个文件

独立探针按生产解析路径处理 7,664 个 C/C++ 文件，得到 444 个失败（与扫描的 430 个差异来自文件大小上限和忽略规则），按扩展名：

| 扩展名 | 文件数 | 失败数 | 失败率 |
|---|---:|---:|---:|
| `.h` | 5,390 | 190 | 3.5% |
| `.cpp` | 2,030 | 139 | 6.8% |
| `.c` | 185 | 96 | **51.9%** |
| `.hpp` | 50 | 15 | 30.0% |
| `.cc` | 8 | 3 | 37.5% |
| `.cxx` | 1 | 1 | 100% |

剩余失败的首个错误行高频模式（首行可能只是级联位置，不一定是根因）：

| 模式 | 文件数 | 说明 |
|---|---:|---|
| `#ifdef` / `#if` / `else` / `endif` | 约 100 | 预处理器密集文件，tree-sitter 对部分条件/宏组合仍报错 |
| `}` / `void` / `return` / `if` | 约 100 | 多为前置宏声明失败后的级联错误 |
| `QUILL_*` / `PCRE2_EXP_DEFN` 等属性宏 | 约 20 | 尚未覆盖的属性/标注宏 |
| `template` / `namespace` / `operator` | 约 30 | 语法构造或显式 `operator` 调用限制 |
| `.c` 依赖源码 | 96 | 7zip、SQLite 等捆绑 C 代码中的编译器扩展/宏 |

结论：剩余失败主要不是“`.h` 归错语言”了，而是**未展开的声明宏、预处理器组合和 tree-sitter C/C++ 语法本身的上限**。继续提高需要更完整的预处理层，或针对具体模式增加可测试的归一化；不能靠宽泛删除宏来换解析率。

## 5. 覆盖边界

- **分析语言只有 Python、C、C++**。`doctor` 显示可发现 `c, cpp, go, java, javascript, python, rust, typescript`，但实际分析仅 `python, c, cpp`。合成语料中的 200 个 Java/Go/Rust/JS/TS 文件只进入扫描范围，不产生命中。
- **C/C++ 规则覆盖 OpenSSL/GmSSL（含 Tongsuo 线索）以及 2026-11-22 新增的 Mbed TLS/libsodium/wolfSSL**。Botan、Crypto++ 等库头文件仍只作为 provenance hint，不会因库名自动产生规则命中；没有本库公开头文件或源码树证据的同名符号会降为 candidate。
- **不做通用宏展开、类型解析和跨文件调用图**。`#define SIGN sm2_sign` 后的 `SIGN()`、`p->sign()` 的对象来源都不能证明；命中是静态调用点，不是运行时使用、风险或合规结论。
- **图谱容量仍是固定上限**。大项目即使检测成功也会因 4,000 节点/8,000 边进入 `partial`，这不是“扫描完成”的等价表述。
- **`.c` 覆盖率仍低**。Poco 捆绑的 C 依赖有 96/185 解析失败，说明 C 语法兼容性也不是无条件通过。

## 6. 已落地与后续

已落地：

1. `.h` C/C++ 双语法回退，带错误计数和 `header` 开关；
2. 导出/声明/属性宏的行级归一化，保留原始行号与 excerpt；
3. Poco 固定回归测试与每周 workflow；
4. 修复前后命中集合对比，确认已知 OpenSSL 命中未丢失。

后续优先级：

1. **P1：图谱上限可配置**。将 node/edge 上限暴露为扫描配置，避免大项目因固定容量被截断。
2. **P1：补充剩余声明宏**。优先处理 `QUILL_*`、`PCRE2_EXP_DEFN`、`REMOTING_*` 等已量化的模式，并为每个模式增加正例/负例，不做无界删除。
3. **P2：预处理器层**。对 `__has_include`、复杂 `#if` 和宏生成声明做可解释的受限处理；必须同步更新漏报边界，不能把“解析成功”当成“语义完整”。
4. **P2：语言与库规则扩展**。若产品要支持 Java/Go/Rust/JS/TS，需要新增检测器和规则包，而不是只靠 walker 发现文件。

## 7. 复现命令

```powershell
# 合成项目
.\.venv\Scripts\python.exe scripts\generate_complex_multilang_project.py `
  --output release-test\complex-multilang-20261122 --force

# 注册并扫描
.\.venv\Scripts\python.exe -m cryptaloom --data-dir release-test\complex-multilang-data-20261122 `
  project add release-test\complex-multilang-20261122 --name "Complex Multi-Language Corpus" --json
.\.venv\Scripts\python.exe -m cryptaloom --data-dir release-test\complex-multilang-data-20261122 `
  scan <project_id> --json --workers 0
```

```powershell
# 真实 Poco（固定 commit）
& 'C:\Program Files\Git\cmd\git.exe' init release-test\poco-latest
& 'C:\Program Files\Git\cmd\git.exe' -C release-test\poco-latest remote add origin https://github.com/pocoproject/poco.git
& 'C:\Program Files\Git\cmd\git.exe' -C release-test\poco-latest fetch --depth 1 origin 97157f4fa4dc2cb4918153c7d76aa958676af230
& 'C:\Program Files\Git\cmd\git.exe' -C release-test\poco-latest checkout --detach FETCH_HEAD

.\.venv\Scripts\python.exe -m cryptaloom --data-dir release-test\poco-data-fixed5-20261122 `
  project add release-test\poco-latest --name "Poco 1.15.4 fixed5" --json
.\.venv\Scripts\python.exe -m cryptaloom --data-dir release-test\poco-data-fixed5-20261122 `
  scan <project_id> --json --workers 0

# 固定回归测试
$env:CRYPTALOOM_POCO_DIR = (Resolve-Path 'release-test\poco-latest').Path
.\.venv\Scripts\python.exe -m pytest -q -m slow tests\integration\test_cpp_oss_regression.py
```

证据摘要：

- [`pilots/complex-multilang-1.0.0/summary.json`](pilots/complex-multilang-1.0.0/summary.json)：合成项目扫描摘要、语言/规则/库分布、状态与 warnings。
- [`pilots/poco-1.15.4/summary.json`](pilots/poco-1.15.4/summary.json)：修复前 Poco 扫描摘要、头文件双语法探测结果、仓库 commit 与版本。
- [`pilots/poco-1.15.4-fixed/summary.json`](pilots/poco-1.15.4-fixed/summary.json)：修复后扫描摘要、修复前后对比、剩余失败分类。
- 本地完整报告：`build/complex-multilang-evidence/report.json`（44 MB）、`report.html`（12 MB）、`report.sarif`（4.2 MB）；因体积不提交到仓库。

## 8. 结论口径

本次结果**不能**表述为“v1.0 已完整支持所有大型 C++ 项目”。准确表述是：

> v1.0 的 C++ 检测器已通过 `.h` 双语法回退和声明宏归一化，把 Poco 1.15.4 的解析成功率从 25.6% 提升到 94.4%；已知 OpenSSL 命中未丢失。但仍有 5.6% 文件解析失败，C/C++ 规则仅覆盖 OpenSSL/GmSSL，Java/Go/Rust/JavaScript/TypeScript 仅被发现，不在检测范围。解析成功不等于调用覆盖完整，也不等于运行时使用、风险或合规结论。
