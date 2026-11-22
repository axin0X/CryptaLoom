# ADR-0004：用 SQLite 做本地持久化

- 状态：Accepted
- 日期：2026-11-20
- 相关：PROJECT_PLAN §7、§10.1、§11.1；ADR-0005

## 背景

v0.1 需要保存项目、扫描运行记录和扫描条目（文件清单），并且必须满足：

1. **零外部依赖**：用户装完 `cryptaloom` 就能用，不需要另起数据库服务；
2. **单机单用户**：数据是本机的审计资产，不是多人共享的协作数据；
3. **可移植**：备份 = 拷一个文件，卸载 = 删一个文件；
4. **不能锁住用户的项目**：被审计的代码库是不可信输入，工具不得往里写文件（§10.1）；
5. **Windows 与 Linux 行为一致**（§10.4）。

候选方案：SQLite、内嵌键值库（如 `shelve`/LMDB）、JSON 文件、PostgreSQL。

## 决策

用 **SQLite**（Python 标准库 `sqlite3`，不引入 SQLAlchemy 或 Alembic），数据库文件位于用户数据目录：

| 平台 | 路径 |
|---|---|
| Windows | `%LOCALAPPDATA%\CryptaLoom\cryptaloom.sqlite3` |
| Linux | `$XDG_DATA_HOME/cryptaloom/` 或 `~/.local/share/cryptaloom/` |
| macOS | `~/Library/Application Support/CryptaLoom/` |

可用 `CRYPTALOOM_DATA_DIR` 或 `--data-dir` 覆盖。

具体约束：

### 1. 短连接，而不是长连接

每次工作单元开一个新连接，用完即关（`Database.connect()`），所有写操作走 `Database.transaction()`。

原因很具体：Windows 上只要还持有连接，文件就带锁，`cryptaloom data clear --purge-file` 会失败；而"删不掉自己的数据库"是最难解释给用户的一类 bug。代价是每次操作多一点开销，在本地单用户场景下无法感知（本项目实测 275 个测试 55 秒完成，含 20 个真实子进程 E2E）。

### 2. WAL + `busy_timeout` + `foreign_keys=ON`

```python
conn.execute("PRAGMA foreign_keys = ON")
conn.execute("PRAGMA busy_timeout = 5000")
conn.execute("PRAGMA journal_mode = WAL")
```

WAL 让正在写的扫描不阻塞 UI 读取（§12 v0.1「扫描过程不应让界面假死」）；`busy_timeout` 把"database is locked"从随机异常变成最多 5 秒的等待；`foreign_keys=ON` 保证删除项目时扫描记录级联删除，而不是留孤儿行。

### 3. 迁移写在 Python 里，不是 `.sql` 文件

`src/cryptaloom/storage/migrations.py` 用 `Migration(version, name, statements)` 元组列表描述 schema，由 `Database.migrate()` 在 `schema_migrations` 表上按版本号顺序应用。

放弃 `.sql` 文件的理由：wheel 安装时数据文件要在 `pyproject.toml` 里声明 package data，路径解析在 zipimport/可编辑安装/frozen 三种形态下各不相同——这是"能跑通开发机、装到用户机器上报 `FileNotFoundError`"的经典来源。把 DDL 放进 Python 模块，迁移随代码走，不存在找不到文件的情况。

规则：
- **只向前**，版本号连续，不复用；
- 每个迁移在一个事务里执行，失败整体回滚，不留半成品 schema；
- 数据库版本 **高于** 本构建支持的上限时直接报错并要求升级工具，而不是继续用（新版 schema 上跑旧代码会静默写坏数据）。

### 4. 只删行，不依赖删文件

`data clear` 用 `DELETE FROM ...` 清空四张表后 `VACUUM`，而不是删库重建：别的进程可能还开着连接，删文件会让它"复活"一个半删状态的库。`VACUUM` 必须在事务**外**执行（SQLite 不允许），因此实现里刻意分成两步。

## 后果

**得到的好处**

- 安装即用，无服务、无端口、无凭据；
- 事务语义让"扫描失败"不会留下写了一半的记录；
- 备份与迁移就是拷一个文件；
- 查询能力足够支撑 v0.2 之后的证据检索和聚合（`scan_entries` 已按 `scan_id` + `entry_type` 建索引）。

**承担的成本**

- 写入串行化：并发扫描靠应用层排队（v0.1 每个项目一次一个扫描），不是数据库解决；
- 无跨进程通知：UI 靠轮询 `GET /api/scans/{id}`，后续若要实时刷新再加 SSE，不动存储层；
- 需要自己写迁移执行器并维护版本连续性（见 `LATEST_VERSION` 与迁移单测）。

**明确不做的事**

- 不引入 ORM：schema 只有四张表，SQL 集中在一个文件里比一层映射更好读、更好解释；
- 不做自动降级：schema 版本超前时立刻失败并提示升级；
- 不在项目目录里放任何文件：被扫描的代码库可能只读，也可能是别人的仓库。

## 相关实现

- `src/cryptaloom/core/config.py`：数据目录解析（含 `CRYPTALOOM_DATA_DIR`）
- `src/cryptaloom/storage/migrations.py`：迁移定义与 `LATEST_VERSION`
- `src/cryptaloom/storage/db.py`：连接、事务、迁移执行、清库
- `src/cryptaloom/storage/repositories.py`：唯一写 SQL 的地方
- `tests/unit/test_migrations.py`、`tests/integration/test_repositories.py`
