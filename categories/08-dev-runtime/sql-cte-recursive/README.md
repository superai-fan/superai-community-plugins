# SQL Recursive CTE Safety Linter (`sql-cte-recursive`)

Offline SQL `WITH RECURSIVE` safety and cycle linter, zero network calls, zero third-party dependencies.

离线 SQL `WITH RECURSIVE` 递归查询安全与环路审计器，零网络调用，零第三方依赖。

## Features / 功能特性

- **RC001 Missing Termination / Depth Guard**: Flags recursive members lacking a `WHERE depth < N`, `CYCLE`, or `MAXRECURSION` stop guard.
- **RC002 `UNION ALL` Without Cycle Protection**: Flags `UNION ALL` recursion with neither a `CYCLE` clause nor visited-path filter.
- **RC003 Missing Anchor/Recursive Split**: Detects `WITH RECURSIVE` CTEs lacking a `UNION [ALL]` anchor + recursive member.
- **RC004 Unbounded Path-String Concatenation**: Flags string-concat path tracking (`path || '/' || id`) with no length/depth cap.
- **RC005 Outer Query Missing `LIMIT` / `TOP`**: Advises bounding result set size on recursive queries in interactive workloads.
- **RC006 Missing Self-Reference**: Flags `WITH RECURSIVE` CTEs that never actually reference themselves (wasteful keyword).

## Tools / 工具列表

| Tool | Description / 说明 |
|------|--------------------|
| `audit_recursive_sql` | Run RC001–RC006 safety checks on SQL containing `WITH RECURSIVE`. |
| `audit_recursive_batch` | Scan multiple `{name, sql}` queries and rank recursion safety scores. |
| `extract_recursive_ctes` | Parse anchor/recursive members, union kind, depth guards, and `CYCLE` clauses. |
| `suggest_safe_guards` | Generate concrete depth-limit and `CYCLE` guard templates for unsafe CTEs. |
| `score_recursion_risk` | Return safety score, risk tier, and rule summary for a recursive SQL query. |

## CLI Usage / 命令行用法

```bash
python -m src.sql_cte_recursive --list-tools
python -m src.sql_cte_recursive --tool audit_recursive_sql --args '{"sql": "WITH RECURSIVE tree AS (SELECT id, parent_id FROM nodes UNION ALL SELECT n.id, n.parent_id FROM nodes n JOIN tree t ON n.parent_id = t.id) SELECT * FROM tree;"}'
```

## Python API Example / Python API 示例

```python
from src import PLUGIN_ID, handle_tool

sql = """
WITH RECURSIVE graph AS (
    SELECT id, parent_id, 0 AS depth FROM nodes WHERE parent_id IS NULL
    UNION ALL
    SELECT n.id, n.parent_id, g.depth + 1 FROM nodes n JOIN graph g ON n.parent_id = g.id
)
SELECT * FROM graph;
"""

res = handle_tool("audit_recursive_sql", {"sql": sql})
assert res["ok"] is True
print(PLUGIN_ID, res["result"]["score"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
