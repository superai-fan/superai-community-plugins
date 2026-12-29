# SQL CTE & Alias Cleaner (`sql-cte-flatten`)

Offline SQL query normalizer and static cleaner, zero network calls, zero third-party dependencies.

离线 SQL 查询规范化与静态清理器，零网络调用，零第三方依赖。

## Features / 功能特性

- **CF001 Unused CTE Definition**: Flags `WITH tmp AS (...)` CTEs never referenced in any later CTE or main query.
- **CF002 Duplicate Identical Join**: Flags repeated `JOIN tbl ON cond` clauses referencing the same table and join key.
- **CF003 Unreferenced Table Alias**: Detects `FROM orders ord` aliases never qualified elsewhere in the query.
- **CF004 Pass-Through Wrapper CTE**: Flags trivial single-table `SELECT * FROM base` CTEs with no filter, join, or aggregation.
- **CF005 Redundant `DISTINCT` With `GROUP BY`**: Flags queries specifying both `SELECT DISTINCT` and `GROUP BY`.
- **SQL Keyword Normalizer**: Uppercases core SQL keywords and collapses erratic whitespace into a canonical layout.

## Tools / 工具列表

| Tool | Description / 说明 |
|------|--------------------|
| `audit_sql_hygiene` | Run CF001–CF005 cleanup checks on a SQL query and return findings + score. |
| `find_unused_ctes` | Identify unused and trivial pass-through CTE definitions with removal hints. |
| `check_table_aliases` | Inventory table aliases and flag unreferenced or duplicate alias names. |
| `normalize_sql` | Format SQL with canonical uppercase keywords and tidy line breaks. |
| `score_readability` | Produce a readability grade, CTE count, alias hygiene, and cleanup priority. |

## CLI Usage / 命令行用法

```bash
python -m src.sql_cte_flatten --list-tools
python -m src.sql_cte_flatten --tool find_unused_ctes --args '{"sql": "WITH dead_cte AS (SELECT 1 FROM items), live_cte AS (SELECT id FROM items) SELECT id FROM live_cte;"}'
```

## Python API Example / Python API 示例

```python
from src import PLUGIN_ID, handle_tool

sql = """
WITH unused_tmp AS (SELECT id FROM logs),
     raw_orders AS (SELECT * FROM orders)
SELECT DISTINCT ro.id FROM raw_orders ro GROUP BY ro.id;
"""

res = handle_tool("audit_sql_hygiene", {"sql": sql})
assert res["ok"] is True
print(PLUGIN_ID, res["result"]["score"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
