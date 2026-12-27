# CSV SQL Query Engine / CSV 内存 SQL 查询引擎

Pure-Python 3.12 stdlib in-memory SQLite (`:memory:`) query engine for CSV/TSV tables with strict read-only guardrails, type inference, profiling, and multi-format export.
纯 Python 3.12 标准库内存 SQLite CSV/TSV 查询引擎，具备只读 SQL 双重防护、自动类型推断、列统计画像与多格式导出能力，零外部依赖、零磁盘持久化、零联网调用。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **In-Memory Multi-Table SQL**: Load single or multiple CSV/TSV strings into an ephemeral `:memory:` SQLite database with automatic `INTEGER` / `REAL` / `TEXT` type inference.
  **内存多表 SQL**：自动将 CSV/TSV 载入临时内存数据库并推断列类型，支持 `SELECT`、`GROUP BY`、`JOIN`、CTE 与窗口函数。
- **Defense-in-Depth Read-Only Guard**: Combines lexical SQL validation (blocks DDL/DML/`PRAGMA`/`ATTACH`/multi-statement) with SQLite's `set_authorizer` callback.
  **双重只读防护**：词法拦截写操作与危险指令，并结合 SQLite `set_authorizer` 强制只读。
- **Column Profiling**: Computes row counts, null counts, distinct cardinality, min/max/mean for numeric columns, and top frequent values.
  **列数据画像**：输出缺失率、唯一值数量、数值统计与高频值分布。
- **Export Formats**: Render query results directly as `json`, `markdown`, or `csv`/`tsv`.
  **多格式导出**：支持输出 JSON、Markdown 表格、CSV 与 TSV。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `query_csv` | Load CSV/TSV table(s) into `:memory:` SQLite and run a safe read-only SQL query. |
| `profile_table` | Infer column types and compute profiling statistics for a CSV/TSV string. |
| `convert_tabular` | Convert CSV/TSV between `json`, `markdown`, `csv`, and `tsv`. |
| `check_sql_safety` | Inspect a SQL statement against the read-only guardrail without running it. |
| `join_tables` | Load two CSV/TSV tables and perform an INNER/LEFT/CROSS join on a key column. |

## CLI Usage / 命令行用法

```bash
python -m src.csv_sql_query --list-tools
python -m src.csv_sql_query --tool query_csv --args '{"csv_text": "dept,salary\neng,120\neng,140\nsales,90\n", "sql": "SELECT dept, AVG(salary) AS avg_sal FROM data GROUP BY dept ORDER BY avg_sal DESC"}'
```

## Python API Example / Python 调用示例

```python
from src.csv_sql_query import handle_tool

out = handle_tool(
    "query_csv",
    {"csv_text": "name,score\nAda,95\nLin,88\n", "sql": "SELECT * FROM data WHERE score >= 90", "output_format": "markdown"},
)
print(out["ok"], out["result"]["formatted"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
