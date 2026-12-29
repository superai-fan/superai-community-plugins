# SQL Query Complexity & Join QA (`sql-cte-material`)

Offline SQL query complexity and join-risk analyzer, zero network calls, zero third-party dependencies.

离线 SQL 查询复杂度与连接风险分析器，零网络调用，零第三方依赖。

## Features / 功能特性

- **QM001 Cartesian / Missing-ON Join**: Flags `CROSS JOIN` or `JOIN` clauses missing an `ON`/`USING` condition.
- **QM002 High Join Fan-Out**: Flags queries chaining 4+ joins (multiplicative row-explosion risk).
- **QM003 Non-Sargable Predicate**: Detects leading-wildcard `LIKE '%foo'`, `LOWER(col) =`, or `DATE(col) =` blocking index seeks.
- **QM004 Deep Subquery Nesting**: Measures nested `SELECT` depth and flags depth >= 3.
- **QM005 Repeated CTE Materialization Candidate**: Counts CTE references and suggests `AS MATERIALIZED` when referenced 2+ times.
- **QM006 `SELECT *` With Joins**: Warns when `SELECT *` pulls duplicate columns across joined tables.
- **Complexity Score & Rewrite Hints**: Returns a 0–100 health score, complexity points, and targeted rewrite advice.

## Tools / 工具列表

| Tool | Description / 说明 |
|------|--------------------|
| `analyze_query_complexity` | Run QM001–QM006 checks on a SQL query and return complexity score and metrics. |
| `audit_query_batch` | Score multiple `{name, sql}` queries and rank highest-risk SQL statements. |
| `check_cte_materialization` | Count CTE references and recommend `MATERIALIZED` vs `NOT MATERIALIZED` hints. |
| `detect_join_risks` | Focus on cartesian joins, missing `ON`, and excessive join chains. |
| `suggest_query_rewrites` | Generate concrete rewrite recommendations for flagged query bottlenecks. |

## CLI Usage / 命令行用法

```bash
python -m src.sql_cte_material --list-tools
python -m src.sql_cte_material --tool analyze_query_complexity --args '{"sql": "SELECT * FROM orders CROSS JOIN users WHERE LOWER(users.email) = '\''demo@example.com'\'';"}'
```

## Python API Example / Python API 示例

```python
from src import PLUGIN_ID, handle_tool

sql = """
WITH active_users AS (SELECT id FROM users WHERE status = 'active')
SELECT * FROM active_users u1 JOIN active_users u2 ON u1.id = u2.id;
"""

res = handle_tool("check_cte_materialization", {"sql": sql})
assert res["ok"] is True
print(PLUGIN_ID, res["result"]["ctes"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
