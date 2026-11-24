# ADR-0001：语言与工具链基线

> **部分被 [ADR-0017](0017-runtime-baseline-2026-11.md) 取代（2026-11-22）：** Python 最低基线改为 **3.14**，当前 CI/支持矩阵只覆盖 **3.14**（3.15 待依赖 wheel 就绪）；Node 26 LTS 与 Electron 45.4.1 见 ADR-0017。本 ADR 的语言选型、Pydantic/FastAPI/TypeScript 等其余决策仍然有效。

| 项目 | 内容 |
|---|---|
| 状态 | Accepted |
| 日期 | 2026-11-20 |
| 相关阶段 | P0 |
| 影响范围 | 全部模块、CI、贡献者环境 |

## 背景

`PROJECT_PLAN_V1.md` §6.1 建议 Python 3.11+（后端/扫描引擎）、FastAPI、Pydantic、SQLite、TypeScript + React + Vite、Tree-sitter、YAML/JSON 规则、pytest/Playwright、GitHub Actions。P0 需要把这些建议固化为**可执行的版本基线**，并核实本机实际可用版本，而不是把某个旧版本号写死。

实测开发环境：Windows 11 x64、Windows PowerShell 5.1、Python 3.13.14、Node v22.22.2、npm 10.9.7、Git 2.55.0（无 Docker / uv / pwsh7）。

## 备选方案

| 方案 | 优点 | 缺点 |
|---|---|---|
| A. Python + TypeScript（规划建议） | 与规划一致；静态分析生态成熟；Windows 安装简单 | 扫描性能不及 Rust |
| B. Rust 核心 + Python 绑定 | 性能与内存安全 | 跨平台编译与分发成本高，P0 无法在纯 Windows 无管理员环境稳定构建 |
| C. Go 单语言后端 + 前端 | 单文件分发 | 规则/策略表达与迭代效率低；偏离规划 |

## 决策

采用 **方案 A**，并锁定以下基线：

| 层 | 选型 | 版本策略 |
|---|---|---|
| 后端语言 | Python | `requires-python = ">=3.11"`；CI 覆盖 3.11 与 3.13 |
| 数据契约 | Pydantic v2 | 运行时唯一依赖，`>=2.9,<3` |
| 打包 | hatchling | 动态版本读取 `src/cryptaloom/__init__.py` |
| 前端语言 | TypeScript | strict + `noUncheckedIndexedAccess` + `exactOptionalPropertyTypes` |
| 前端框架 | React 19 + Vite | lockfile 固定，随 Dependabot 单独评审升级 |
| API | FastAPI | **v0.1 才引入**，P0 不装依赖、不建路由 |
| 数据库 | SQLite | v0.1 引入；P0 无存储 |
| 解析 | Tree-sitter | v0.2 引入，先验证 Windows 预编译轮子可用性（另立 ADR） |
| 测试 | pytest + Vitest + Playwright（v0.5） | P0 只启用前两者 |

明确不引入第二套后端语言（Rust/Go/Java）直到 v1.0 之后重新评估；被扫描目标支持多语言与本项目实现语言无关。

## 后果

### 正面

- 开发环境零额外系统依赖，`bootstrap` 即可跑通；
- Pydantic 在构造期强制数据不变量，降低「假报告」风险；
- 前端与后端通过 JSON 契约解耦，v0.1 加 API 不需要改数据模型。

### 负面 / 代价

- Python 大规模扫描性能有限，需要在 v0.1 引入文件数/大小/深度上限；
- 前端依赖主版本更新较快（当前 Vite 8、TypeScript 6），需定期评审升级。

### 需要后续处理

- [ ] v0.1：引入 FastAPI 与 SQLite 时补 ADR（含迁移框架选择）
- [ ] v0.2：Tree-sitter 语言包在 Windows 的安装验证与降级策略
- [ ] 每次主版本升级在 `CHANGELOG.md` 记录

## 验证方式

`scripts/check.ps1` 在 Windows 本机通过；`.github/workflows/ci.yml` 在 `ubuntu-latest` 与 `windows-latest` 的 Python 3.11/3.13 矩阵通过。

## 参考

- `docs/archive/PROJECT_PLAN_V1.md` §3.1、§6.1、§10
- [`../development/environment.md`](../development/environment.md)
