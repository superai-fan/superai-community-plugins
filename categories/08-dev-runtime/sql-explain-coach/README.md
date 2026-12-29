# SQL Explain Plan Coach / SQL 执行计划诊断与索引顾问

Pure-Python 3.12 stdlib offline query plan (`EXPLAIN`) parser, bottleneck diagnostics, and composite B-tree index advisor for PostgreSQL, MySQL, and SQLite.
纯 Python 3.12 标准库离线 PostgreSQL / MySQL / SQLite 执行计划解析、性能瓶颈诊断与复合索引推荐插件。

- Homepage: <https://superai.fan/plugins/sql-explain-coach>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Multi-Dialect Parser**: Parses PostgreSQL text & JSON `EXPLAIN`/`EXPLAIN ANALYZE`, MySQL `EXPLAIN` tables, and SQLite `EXPLAIN QUERY PLAN` output.
  **多方言解析**：支持 PostgreSQL（文本/JSON）、MySQL 表格及 SQLite 执行计划。
- **Bottleneck Diagnostics (`QP001`–`QP007`)**: Detects sequential scans, high-cardinality nested loops, disk/temp sorts, row-estimate drift, heavy filters, and cost hotspots.
  **瓶颈诊断**：识别全表扫描、嵌套循环放大、临时/磁盘排序、行数误估与成本热点。
- **ESR Index Advisor**: Extracts equality, sort, and range columns from plan filters and optional SQL queries to recommend composite B-tree indexes.
  **复合索引推荐**：按 ESR（等值、排序、范围）原则生成可执行的 `CREATE INDEX` 建议。
- **Plan Comparison**: Diffs before/after plans to quantify cost reduction, resolved findings, and new regressions.
  **计划对比**：对比优化前后成本变化、消除问题与新增回退。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `parse_plan` | Parse Postgres/MySQL/SQLite `EXPLAIN` output into normalized plan nodes. |
| `diagnose_plan` | Diagnose performance anti-patterns (`QP001`–`QP007`) and compute health score. |
| `recommend_indexes` | Generate ESR-ordered composite B-tree index recommendations. |
| `compare_plans` | Compare before vs after query plans and report regression/improvement verdict. |
| `explain_finding` | Explain a finding code (`QP001`–`QP007`) or list all diagnostic rules. |

## CLI Usage / 命令行用法

```bash
python -m src.sql_explain_coach --list-tools
python -m src.sql_explain_coach --tool diagnose_plan --args '{"plan_text": "SCAN orders\nUSE TEMP B-TREE FOR ORDER BY\n"}'
```

## Python API Example / Python 调用示例

```python
from src.sql_explain_coach import handle_tool

out = handle_tool("diagnose_plan", {"plan_text": "Seq Scan on orders (cost=0.00..2500.00 rows=50000 width=64)"})
print(out["ok"], out["result"]["grade"], len(out["result"]["findings"]))
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
