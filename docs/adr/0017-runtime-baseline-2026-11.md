# ADR-0017：2026-11 运行时基线（Python 3.14 / Node 26 / Electron 45）

> **2026-11-24 更新：** 本 ADR 中“桌面打包继续暂停（unsigned 理由）”的结论由 [ADR-0019](0019-desktop-shell-local-restored.md) **部分调整**：桌面壳恢复本地运行与本地打包；托管 CI/Release 的打包发布继续暂停。unsigned 风险维持显式披露。
>
> **2026-11-26 更新：** Electron 补丁基线由 [ADR-0022](0022-electron-support-review-v1.5.md) 从 45.4.1 更新为 **45.5.0**（仍为受支持的 45.x，支持至 2027-04-27）；本 ADR 其余决策继续有效。

| 项目 | 内容 |
|---|---|
| 状态 | Accepted（Electron 补丁基线由 ADR-0022 更新） |
| 日期 | 2026-11-22 |
| 决策者 | 项目所有者（用户） |
| 相关阶段 | v1.2.0（运行时基线升级） |
| 影响范围 | `pyproject.toml`、`.nvmrc`、`package.json`、`apps/desktop/package.json`、`.github/workflows/ci.yml`、`.github/workflows/release.yml`、`action.yml`、`scripts/bootstrap.*`、`docs/compatibility.md`、`docs/user-guide/install.md`、`docs/development/environment.md`、`docs/security-boundaries.md`、`docs/release-process.md`、README |

## 背景

v1.0/v1.1 的运行时基线是 Python 3.11–3.13、Node 22 LTS、Electron 22.3.27。到 2026-11：

- Python 3.11/3.12 的上游支持已分别于 2024-04-01 与 2025-04-02 结束；3.13 于 2026-10-01 进入支持末期。3.14.10 已发布一年并完成十个补丁；3.15.2 虽是最新稳定版，但仅发布约六周。
- Node 26.13.1 “Lithium” 是 2026-11 的最新 LTS；Node 22 虽仍在维护，但不再是“最新成熟”基线。
- Electron 22.3.27 已于 2023-10-10 EOL；Electron 45.4.1 是当前稳定版（Chromium 156 / Node 24），上游支持至 2027-04-27。
- 项目目标平台一直是 Windows 10/11 x64 与 Linux x64；Windows 7/8/8.1 不是任务书目标，且 Electron 45 与 CPython 3.14 均不支持这些系统。

用户要求“去掉低版本 Python 和 Electron 等的支持，全部换成最新成熟的”，并确认：

1. Python 以 **3.14** 为最低版本；当前支持矩阵只覆盖 **3.14**（3.15 待依赖生态补齐后再加入）；
2. Electron 只升级依赖并继续暂停桌面安装包发布（不重新启用 Release 的 desktop job）。

> **3.15 边界：** 实测 `tree-sitter==0.26.1` 未发布 CPython 3.15 的 Windows/Linux wheel，`pip install -r requirements-dev.txt` 会回退到源码编译并要求 MSVC/gcc。项目承诺“安装不需要编译器”，因此 3.15 暂不进入 classifiers、文档支持矩阵与 CI；`requires-python` 仍保留 `>=3.14` 作为下限，待上游发布 cp315 wheel 后再单独评估。

## 决策

采用以下基线：

| 组件 | 旧基线 | 新基线 | 验证方式 |
|---|---|---|---|
| Python | ≥3.11；CI 3.11/3.13 | **≥3.14；CI 3.14** | `requires-python`、classifier 3.14、ruff `py314`、mypy `python_version=3.14`、Ubuntu/Windows 矩阵 |
| Node.js | 22 LTS（`.nvmrc` 22） | **26 LTS**（`.nvmrc` 26，26.13.1） | `.nvmrc`、`engines.node >= 26`、Node 26 下 `npm ci`/Vitest/Vite/Playwright/Electron |
| Electron | 22.3.27（EOL） | **45.4.1**（支持至 2027-04-27） | `apps/desktop/package.json`、CI `electron --version`、本地 `node --check` |
| Windows | Windows 10/11 + “Win7 仅外壳” | **Windows 10/11 x64 only** | 文档与兼容矩阵移除 Win7/8/8.1 |
| Linux | Ubuntu 20.04+ / Debian 11+ | **Ubuntu 22.04+ / Debian 12+ x86-64** | 文档与 CI（Ubuntu latest） |
| 桌面发布 | 暂停（EOL 理由） | **继续暂停（unsigned 理由）** | `release.yml` desktop job 保持 `if: false`；`publish.needs` 仍不含 desktop |

配套变更：

- 版本号从 `1.1.0` 升到 `1.2.0`；这是破坏性运行时变更，旧环境用户应停留在 `v1.1.0` Release。
- `action.yml` 默认 `python-version` 改为 `3.14`，并把 `setup-python`/`upload-artifact` 对齐到当前 major。
- 所有“当前支持”文档改写为 3.14/26/45；v1.0/v1.1 报告与审计保留原样，作为历史证据，不追改当时的运行时事实。
- 旧 ADR-0001/0003/0013/0015 不删除，只在顶部标注被本 ADR 部分取代。

## 备选方案

| 方案 | 结果 | 未采用原因 |
|---|---|---|
| A. 只升 Python 3.13+，保留 Node 22/Electron 22 | 改动最小 | 3.13 已进入支持末期，Electron 22 仍 EOL，不符合“最新成熟” |
| B. Python 3.15+ only | 绝对最新 | 3.15 仅发布约六周，且 `tree-sitter` 尚无 cp315 wheel，安装需要本地 C/C++ 工具链；3.14 生态更成熟 |
| C. 升级 Electron 并恢复桌面发布 | 桌面交付恢复 | 安装包仍未签名；用户明确选择“只升级，继续暂停” |
| D. 移除 Electron 桌面壳 | 供应链最小 | 用户未选择；桌面壳仍是可选能力 |

## 后果

### 正面

- Python/Node/Electron 全部处于 2026-11 的受支持或最新 LTS 线；
- 去掉 Windows 7/8/8.1 与老 glibc 的兼容包袱，CI 与文档不再维护无法验证的组合；
- Electron 不再有 EOL 运行时问题，后续只需在 2027-04 前决定下一次 major 升级；
- CI 矩阵固定为 Python 3.14 × Ubuntu/Windows，不声明未验证的 3.15 组合；依赖 `requirements-dev.txt` 全量锁定。

### 负面 / 代价

- 破坏性变更：Python 3.11–3.13、Node 22、Windows 7/8/8.1 用户无法直接使用 v1.2.0；需要继续使用旧环境时应固定 `v1.1.0`。
- 本机与 CI 需要安装/拉取 Python 3.14、Node 26 与 Electron 45；首次安装体积增大。
- 桌面安装包仍不发布，Electron 45 只通过源码构建与 CI 语法/运行时检查验证，未做双平台安装/升级/卸载矩阵。
- `npm audit` 仍需持续跟踪 Electron/构建链公告；升级不等于审计为零。

## 验证方式

- Python 3.14.10 本机：`pytest` 全量、ruff check/format、mypy、coverage gate、wheel 构建与干净 venv 安装；
- Python 3.15.2 本机：创建隔离 venv 后安装 `requirements-dev.txt` 失败，定位为 `tree-sitter==0.26.1` 无 cp315 wheel；该组合不纳入支持矩阵，已在此记录；
- CI：Python 3.14 × Ubuntu/Windows 全量通过；Node 26 下 web/playwright/distribution/desktop job 通过；
- Electron：`node --check apps/desktop/main.js`、`node --check apps/desktop/preload.js`、`electron --version` 返回 45.4.1；`npm ci` 锁文件一致；
- 文档：`rg` 检查当前文档不再声明 Python 3.11–3.13、Node 22、Electron 22 或 Win7 为支持范围（历史报告/ADR 除外）；
- 发布：`release.yml` desktop job 仍为 `if: false`，`publish.needs` 仅含 `python-dist`。

## 参考

- Python 3.14.10（支持基线）与 3.15.2（已评估，暂不支持）：<https://www.python.org/downloads/>
- Node 26.13.1 LTS：<https://nodejs.org/dist/index.json>
- Electron 45.4.1 / 支持至 2027-04-27：<https://endoflife.date/electron>
- ADR-0001（语言与工具链基线）
- ADR-0003（依赖锁定与 CI 矩阵）
- ADR-0013（Electron 22 薄壳）
- ADR-0015（Electron 运行时 EOL 处置）
