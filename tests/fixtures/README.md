# Test fixtures

Layout (v1.4):

| Directory | Purpose |
|---|---|
| `example_rule_pack/` | P0 schema fixtures for `rules/_examples/template-rule-pack.yaml`. **Not analysed by any code.** |
| `detection/python/` | Python 正例、负例、边界夹具（stdlib / cryptography / PyCryptodome） |
| `detection/c/` | C 正例、负例、边界夹具（OpenSSL / GmSSL） |
| `detection/java/` | Java 正例、负例、边界夹具（JCA/JCE、Provider/Bouncy Castle、包名与空格路径、语法损坏文件）；`jar/` 下为受控 JAR 夹具与 6 个源文件 |
| `detection/java/jar/cryptaloom-jca.jar` | 5 classes、23 bytecode calls；含 Manifest、Maven `pom.properties` 与假 `secret/private.p12`，用于证明读取器不会导出密钥材料 |
| `dependency/python/` | Python 清单：PEP 621、requirements、Poetry、Pipfile、锁文件；不执行 `setup.py` |
| `dependency/node/` | Node 清单：`package.json` 四类依赖、npm v1/v3 锁文件、pnpm lock、Yarn classic lock |
| `dependency/node/berry/` | Yarn Berry `yarn.lock`（`__metadata` YAML） |
| `dependency/node/v1/` | npm lockfile v1 嵌套 `dependencies`，避免与 v3 同名夹具冲突 |
| `dependency/c/` | C/C++ 构建文件：CMake、conanfile.txt、vcpkg、meson、Makefile |
| `dependency/unsupported/` | 明确不执行的 `setup.py`，断言 warning 而非静默成功 |
| `dependency/project/` | 多语言端到端夹具：pyproject/requirements/package.json/package-lock/CMakeLists + `src/app` 源码，用于图构建与 CLI/API 扫描 |

Maven/Gradle 清单夹具由 `tests/unit/test_java_manifests.py` 在 `tmp_path` 内生成，不落在仓库固定目录；Java 源码与 JAR 夹具位于 `detection/java/`。

Files are named `<family>_<case>_<role>.<ext>`: `positive` must hit, `negative` must stay at zero confirmed hits, `boundary` documents aliasing, shadowing, dynamic arguments or dead branches.

Rules for adding fixtures:

1. Every rule change needs at least one positive **and** one negative fixture;
   `cryptaloom.core.models.RuleDefinition` rejects `api_detection` rules
   without them.
2. Manifests are read as data only. Never add a fixture whose parsing requires
   executing project code; `setup.py` / `conanfile.py` must stay unsupported
   with an explicit warning.
3. Fixtures must be synthetic. Never commit real private keys, production
   certificates or proprietary source excerpts.
4. Fixture names describe the *case*, not the expected verdict, so that a
   failing test cannot be "fixed" by renaming the file.
5. Prefer small files: one behaviour per file.
6. v0.5 的资产与图测试复用上述夹具源码；fixture 项目必须通过 API 显式 `is_fixture=true` 创建，或使用独立临时 SQLite，不能写入用户数据目录。`tests/e2e/serve_v05_fixture.py` 生成 25 个不同 SHA-256 调用点并标记 `[FIXTURE]`，用于浏览器验收。

`example_rule_pack/` is different from the others: those three files exist only
to validate the rule-pack JSON schema and the quality gate in P0. No detector
runs on them - only the schema and data contract are asserted.
