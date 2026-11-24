# ADR-0002：单一发行包 + src 布局

| 项目 | 内容 |
|---|---|
| 状态 | Accepted |
| 日期 | 2026-11-20 |
| 相关阶段 | P0 |
| 影响范围 | 仓库结构、打包、导入路径、CI |

## 背景

`PROJECT_PLAN_V1.md` §6.3 给出的目录示意是 `apps/cli`、`apps/api`、`packages/core`、`packages/discovery` 等并列结构。该示意对**逻辑分层**是正确的，但若逐个目录都做成独立可安装的 Python 分发包（九个 distribution），在 P0 会带来具体成本：

- 每个包都要有自己的 `pyproject.toml`、版本号与依赖声明；
- 可编辑安装在 Windows 上需要多次 `pip install -e ./packages/xxx`，路径与依赖顺序易错；
- CI 需要矩阵化安装，调试成本高；
- 跨包类型检查需要配置 `mypy_path` 与 `PYTHONPATH`，否则 IDE 与 CI 行为不一致；
- 版本发布时要同步九个包的版本号。

同时，规划 §6.3 明确允许「Agent 可以根据工具链调整细节，但必须保持清晰的模块边界」。

## 备选方案

| 方案 | 优点 | 缺点 |
|---|---|---|
| A. 单一 distribution + `src/cryptaloom/<layer>` | 一次安装；边界由分包与 review 保证；IDE/mypy 开箱可用 | 所有层共享一个版本号；需要人工守住边界纪律 |
| B. 九个独立 distribution（真正的 monorepo 包） | 物理隔离强，可独立发布 | 安装/CI/类型检查复杂度显著上升，P0 收益不足 |
| C. 平铺单文件 `main.py` | 最简单 | 直接违反「禁止所有逻辑堆进单个 main.py」 |

## 决策

采用 **方案 A**：

```text
src/cryptaloom/
├── core/        # 已实现（P0）
├── discovery/   # 空包边界
├── semantic/
├── inventory/
├── policies/
├── migration/
├── validation/
├── adapters/
├── api/
└── cli/
```

约定：

1. **一个** `pyproject.toml`、**一个**版本号（`src/cryptaloom/__init__.py`）、**一个** `py.typed`；
2. 子包名与规划中的逻辑层一一对应，禁止在子包内反向 import 上层（`core` 永不 import `discovery`）；
3. 跨层交互通过 `core` 中的数据契约或显式接口传递，不直接调用对方内部实现；
4. 前端仍为独立 workspace（`apps/web`），因为它使用完全不同的工具链；
5. 若未来某一层需要独立发布（例如规则 SDK），届时新立 ADR 拆包。

## 后果

### 正面

- `pip install -e .` 一次完成，Windows 与 Linux 行为一致；
- mypy strict 与 ruff 的 import 规则可以覆盖全部子包；
- CI 简单，矩阵只需覆盖 Python 版本与 OS。

### 负面 / 代价

- 无法按层独立发版或独立锁定依赖；
- 层间边界依赖代码评审与 import 规则（当前 ruff 未启用 `flake8-tidy-imports` 的禁止规则，后续可加）；
- 打包体积随层增加一起增长（对本地工具影响可忽略）。

### 需要后续处理

- [ ] v0.4 若引入 SQLite 迁移，评估 `inventory` 是否需要独立依赖（如 Alembic）
- [ ] 评估启用 `flake8-tidy-imports` 或自定义 CI 脚本检查跨层 import 方向
- [ ] 若规则 SDK 对外开放，重新评估拆包

## 验证方式

- `python -c "import cryptaloom.discovery"` 成功且 `LAYER_STATUS == "p0-placeholder"`（见 `tests/unit/test_package.py`）；
- `pip install -e . --no-deps` 在 Windows 与 Linux CI 均成功；
- `python -m cryptaloom --version` 输出与包版本一致。

## 参考

- `docs/archive/PROJECT_PLAN_V1.md` §6.2、§6.3
- [`../architecture/overview.md`](../architecture/overview.md) §4
