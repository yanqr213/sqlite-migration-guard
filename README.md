# SQLite Migration Guard

SQLite Migration Guard 是一个零运行时依赖的 SQLite migration CLI 和小型 Python 库。它帮助小型后端、桌面应用、CLI 工具、FastAPI/Django 单体服务把数据库变更放进可审计的流程里：先计划，再应用，再用 checksum 和 schema snapshot 做漂移检查。

它适合这些场景：

- 你的项目使用 SQLite，但不想引入完整 ORM migration 系统。
- 你希望在 CI 里验证 migration 文件没有被改写或删除。
- 你需要给发布流程生成 JSON/Markdown migration 报告。
- 你希望保存 schema snapshot，并在测试库、预发库或本地库上检查漂移。

它不是 ORM，也不会自动生成 SQL。你仍然手写 SQL migration，这个工具负责顺序、记录、校验和报告。

## 功能

- 按 `<version>__<name>.sql` 约定加载 migration 文件，例如 `001__create_users.sql`。
- 使用 SHA-256 checksum 记录已应用 SQL，发现改写后拒绝继续 apply。
- 支持 `plan`、`apply`、`apply --dry-run`、`snapshot`、`drift`。
- 所有 CLI 输出支持稳定 JSON，适合 CI 消费；计划、应用结果和漂移报告也支持 Markdown。
- migration 记录表默认是 `schema_migrations`，可以通过 `--table` 改名。
- 只使用 Python 标准库，适合受限 CI、内网项目和嵌入式工具链。

## 快速开始

```powershell
python -m pip install -e .
sqlite-migration-guard --db .\app.sqlite --migrations .\examples\migrations plan --format markdown
sqlite-migration-guard --db .\app.sqlite --migrations .\examples\migrations apply
sqlite-migration-guard --db .\app.sqlite --migrations .\examples\migrations snapshot --output .\schema-snapshot.json
sqlite-migration-guard --db .\app.sqlite --migrations .\examples\migrations drift --baseline .\schema-snapshot.json
```

也可以直接用模块方式运行：

```powershell
python -m sqlite_migration_guard --db .\app.sqlite --migrations .\examples\migrations plan
```

## Migration 文件规则

文件名必须是：

```text
<version>__<name>.sql
```

示例：

```text
001__create_users.sql
002__create_projects.sql
20260607_1200__add_project_status.sql
```

同一个目录里 version 必须唯一。文件按文件名排序后执行。已经应用过的 migration 如果文件内容发生变化，`plan` 会报告 checksum mismatch，`apply` 会拒绝继续执行。

## CLI

### 生成计划

```powershell
sqlite-migration-guard --db .\app.sqlite --migrations .\migrations plan
sqlite-migration-guard --db .\app.sqlite --migrations .\migrations --format markdown plan
```

退出码：

- `0`：计划有效，没有 checksum 或缺失文件漂移。
- `2`：发现 checksum mismatch 或已应用 migration 文件缺失。
- `1`：输入错误、目录不存在或 JSON/snapshot 读取失败。

### 应用 migration

```powershell
sqlite-migration-guard --db .\app.sqlite --migrations .\migrations apply
sqlite-migration-guard --db .\app.sqlite --migrations .\migrations apply --dry-run
sqlite-migration-guard --db .\app.sqlite --migrations .\migrations apply --limit 1
```

每个 migration 在事务中执行。失败时会 rollback 当前 migration，并停止后续 migration。

### 保存 schema snapshot

```powershell
sqlite-migration-guard --db .\app.sqlite --migrations .\migrations snapshot --output .\schema-snapshot.json
```

snapshot 会读取 `sqlite_master` 中的 table、index、trigger 和 view，排除 SQLite 内部对象。

### 检查 schema drift

```powershell
sqlite-migration-guard --db .\app.sqlite --migrations .\migrations drift --baseline .\schema-snapshot.json
sqlite-migration-guard --db .\app.sqlite --migrations .\migrations --format markdown drift --baseline .\schema-snapshot.json
```

`drift` 会发现：

- baseline 中存在但当前库缺失的对象。
- 当前库中存在但 baseline 没有的新对象。
- 同名同类型对象 SQL 定义变化。

发现漂移时退出码为 `2`。

## Python API

```python
from sqlite_migration_guard import MigrationGuard
from sqlite_migration_guard.core import snapshot_to_dict

guard = MigrationGuard("app.sqlite", "migrations")
plan = guard.plan()

if plan.ok:
    results = guard.apply()

snapshot = snapshot_to_dict(guard.snapshot())
```

## CI 示例

```yaml
name: database

on: [push, pull_request]

jobs:
  migrations:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - run: python -m pip install sqlite-migration-guard
      - run: sqlite-migration-guard --db /tmp/app.sqlite --migrations ./migrations plan
      - run: sqlite-migration-guard --db /tmp/app.sqlite --migrations ./migrations apply
      - run: sqlite-migration-guard --db /tmp/app.sqlite --migrations ./migrations drift --baseline ./schema-snapshot.json
```

如果你把 snapshot 作为仓库文件维护，CI 可以在 migration 应用后检查最终 schema 是否符合预期。

## 本地测试

```powershell
python -m pip install -e .
python -m unittest discover -s tests -v
```

## 限制

- 不自动生成 migration。
- 不支持 down migration；建议通过新的 forward migration 修复。
- 不做跨数据库抽象，只面向 SQLite。
- `executescript` 会执行 migration 文件里的全部 SQL，请只运行你信任的 migration。
- snapshot 对 SQL 文本做了轻量空白归一化，不是完整 SQL AST diff。

# English

SQLite Migration Guard is a dependency-free SQLite migration CLI and small Python library. It helps small backends, desktop apps, CLI tools, and monolith services put database changes behind an auditable flow: plan first, apply deliberately, then guard with checksums and schema snapshots.

It is useful when:

- You use SQLite and do not want to bring in a full ORM migration system.
- You want CI to detect edited or deleted migration files.
- You need JSON or Markdown reports for release reviews.
- You want to store a schema snapshot and detect drift in local, test, or staging databases.

It is not an ORM and it does not generate SQL. You keep writing SQL migrations; this tool handles ordering, recording, validation, and reporting.

## Features

- Loads migration files named like `<version>__<name>.sql`.
- Records SHA-256 checksums and refuses to apply when applied SQL was edited.
- Commands for `plan`, `apply`, `apply --dry-run`, `snapshot`, and `drift`.
- Stable JSON output for CI, plus Markdown reports for plans, apply results, and drift.
- Configurable migration table name, defaulting to `schema_migrations`.
- Python standard library only.

## Quick Start

```powershell
python -m pip install -e .
sqlite-migration-guard --db .\app.sqlite --migrations .\examples\migrations plan --format markdown
sqlite-migration-guard --db .\app.sqlite --migrations .\examples\migrations apply
sqlite-migration-guard --db .\app.sqlite --migrations .\examples\migrations snapshot --output .\schema-snapshot.json
sqlite-migration-guard --db .\app.sqlite --migrations .\examples\migrations drift --baseline .\schema-snapshot.json
```

## Migration Naming

Use this filename format:

```text
<version>__<name>.sql
```

Versions must be unique in a migrations directory. Files are applied in sorted filename order. If an already-applied migration file changes, `plan` reports a checksum mismatch and `apply` refuses to continue.

## Exit Codes

- `0`: command succeeded and no drift was found.
- `1`: input, filesystem, SQL, or JSON error.
- `2`: plan or schema drift was detected.

## Testing

```powershell
python -m pip install -e .
python -m unittest discover -s tests -v
```

## Limits

- No migration generation.
- No down migrations.
- SQLite only.
- Migration SQL is executed with `executescript`; run only trusted migration files.
- Snapshot comparison normalizes whitespace lightly, but it is not a full SQL AST comparison.
