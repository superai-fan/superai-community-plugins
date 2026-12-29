# SQL Query Anti-Pattern Linter / SQL 查询反模式与索引破坏审计器

Pure-Python 3.12 stdlib offline linter detecting non-SARGable SQL predicates, correctness traps, and pagination/join anti-patterns.
纯 Python 3.12 标准库离线 SQL 查询性能与正确性反模式审计插件。

- Homepage: <https://superai.fan/plugins/sql-anti-pattern>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **SARGability & Index-Breakers (`SA001`–`SA003`)**: Detects leading-wildcard `LIKE '%term'`, function calls wrapping indexed columns in `WHERE` (`LOWER(email) = ...`), and wide `OR` branches across distinct columns.
  **索引失效检查**：识别前导通配符 `LIKE`、列上函数与跨列 `OR` 条件。
- **Correctness Traps (`SA004`–`SA005`)**: Flags `NOT IN (SELECT ...)` NULL-poisoning traps and `= NULL` / `!= NULL` comparisons.
  **正确性陷阱**：识别 `NOT IN` 子查询空值陷阱与错误 `= NULL` 比较。
- **Smells & Pagination (`SA006`–`SA008`)**: Detects `SELECT *`, `SELECT DISTINCT` masking missing join keys, large `OFFSET` pagination, and `UNION` (vs `UNION ALL`).
  **坏味道与分页检查**：识别 `SELECT *`、`DISTINCT`、大偏移 `OFFSET` 与去重 `UNION`。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `lint_query` | Run all anti-pattern checks (`SA001`–`SA008`) on a SQL query string. |
| `lint_batch` | Audit multiple named SQL queries and rank worst-scoring queries first. |
| `check_sargability` | Return only index-breaking SARGability findings (`SA001`–`SA003`). |
| `check_correctness` | Return only NULL/logic correctness traps (`SA004`–`SA005`). |
| `explain_rule` | Explain a rule code (`SA001`–`SA008`) or list all rules. |

## CLI Usage / 命令行用法

```bash
python -m src.sql_anti_pattern --list-tools
python -m src.sql_anti_pattern --tool lint_query --args '{"sql": "SELECT * FROM users WHERE LOWER(email) = '\''a@example.test'\'';"}'
```

## Python API Example / Python 调用示例

```python
from src.sql_anti_pattern import handle_tool

out = handle_tool("lint_query", {"sql": "SELECT id FROM items WHERE name LIKE '%widget';"})
print(out["ok"], out["result"]["findings"][0]["code"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
