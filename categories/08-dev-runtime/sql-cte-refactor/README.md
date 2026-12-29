# SQL CTE Readability Refactorer / SQL 子查询与 CTE 可读性重构器

Pure-Python 3.12 stdlib offline SQL subquery analyzer, unused CTE detector, maintainability scorer, and `WITH`-clause refactor outline generator.
纯 Python 3.12 标准库离线 SQL 子查询嵌套分析、未使用 CTE 检查、可维护性评分与 `WITH` 重构骨架生成插件。

- Homepage: <https://superai.fan/plugins/sql-cte-refactor>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Nested Subquery Analysis**: Computes exact parenthesized `SELECT` nesting depth and extracts derived tables from `FROM`/`JOIN` subqueries.
  **嵌套子查询分析**：精确计算 `SELECT` 嵌套深度并提取派生表。
- **Duplicate Subquery Detection**: Normalizes whitespace/case to detect repeated derived queries that can be lifted into a single reusable CTE.
  **重复派生表检测**：归一化比对识别可提取复用的重复子查询。
- **CTE Hygiene Audit**: Parses `WITH` definitions, flags unused CTEs, unreferenced aliases, and `SELECT *` smells inside CTE bodies.
  **CTE 卫生审计**：检测未引用的 CTE、缺失别名与 `SELECT *`。
- **Refactored `WITH` Outline**: Lifts top-level derived tables into named CTEs and produces a clean refactored SQL skeleton.
  **重构骨架生成**：自动将派生表提升为命名 CTE 并生成易读 SQL 骨架。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `analyze_sql_complexity` | Compute subquery depth, CTE count, duplicate subqueries, and maintainability score. |
| `find_unused_ctes` | Detect CTEs declared in `WITH` that are never referenced downstream. |
| `detect_duplicates` | Identify repeated normalized subqueries across a SQL statement. |
| `suggest_cte_outline` | Generate a refactored `WITH ...` outline lifting nested/derived subqueries. |
| `score_maintainability` | Return a 0-100 SQL readability and maintainability scorecard. |

## CLI Usage / 命令行用法

```bash
python -m src.sql_cte_refactor --list-tools
python -m src.sql_cte_refactor --tool analyze_sql_complexity --args '{"sql": "SELECT * FROM (SELECT id FROM users) u;"}'
```

## Python API Example / Python 调用示例

```python
from src.sql_cte_refactor import handle_tool

out = handle_tool("find_unused_ctes", {"sql": "WITH a AS (SELECT 1), b AS (SELECT 2) SELECT * FROM a;"})
print(out["ok"], out["result"]["unused_ctes"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
