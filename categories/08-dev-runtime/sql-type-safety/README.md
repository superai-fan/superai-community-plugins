# SQL Type Safety Linter (`sql-type-safety`)

Offline SQL schema and query type-safety linter, zero network calls, zero third-party dependencies.

离线 SQL 表结构与查询类型安全审计器，零网络调用，零第三方依赖。

## Features / 功能特性

- **TS001 Floating-Point Money**: Flags `FLOAT`/`DOUBLE`/`REAL` used on monetary columns (`amount`, `price`, `balance`, `fee`, `cost`, `total`, `tax`).
- **TS002 32-Bit ID Overflow Risk**: Flags `INT`/`INTEGER` on primary-key or `*_id` columns that should use `BIGINT` or `UUID`.
- **TS003 Timezone-Naive Timestamp**: Flags `TIMESTAMP` / `DATETIME` without `WITH TIME ZONE` (`TIMESTAMPTZ`).
- **TS004 Narrow `VARCHAR` Length**: Warns on risky short lengths for `email` (< 254), `url` (< 512), `code`/`slug` (< 32).
- **TS005 Missing `NOT NULL` on Key/Flag Columns**: Highlights nullable primary/foreign keys or boolean flags.
- **TS006 Legacy `CHAR`/`TEXT` Misuse**: Flags `CHAR(n)` padding traps on variable identifiers or `TEXT` primary keys.
- **TS007 Implicit Join-Key Type Mismatch**: Compares column types across joined tables and flags incompatible pairs (e.g. `INT` vs `VARCHAR`, `INT` vs `BIGINT`).

## Tools / 工具列表

| Tool | Description / 说明 |
|------|--------------------|
| `lint_schema_types` | Audit `CREATE TABLE` DDL for TS001–TS006 column type safety issues. |
| `check_join_type_safety` | Parse `CREATE TABLE` schemas plus `JOIN ... ON` queries to flag TS007 key mismatches. |
| `extract_column_catalog` | Extract normalized table/column/type metadata from SQL DDL. |
| `suggest_type_upgrades` | Generate `ALTER TABLE` remediation SQL for high-risk column types. |
| `score_schema_precision` | Compute precision hygiene score and risk breakdown across tables. |

## CLI Usage / 命令行用法

```bash
python -m src.sql_type_safety --list-tools
python -m src.sql_type_safety --tool lint_schema_types --args '{"ddl": "CREATE TABLE orders (id INT PRIMARY KEY, amount FLOAT, created_at TIMESTAMP);"}'
```

## Python API Example / Python API 示例

```python
from src import PLUGIN_ID, handle_tool

ddl = "CREATE TABLE invoices (id INT PRIMARY KEY, total_amount DOUBLE, email VARCHAR(50));"
res = handle_tool("lint_schema_types", {"ddl": ddl})
assert res["ok"] is True
print(PLUGIN_ID, res["result"]["score"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
