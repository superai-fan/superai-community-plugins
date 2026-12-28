# ETL Column Lineage Analyzer / 字段级数据血缘图分析器

Pure-Python 3.12 stdlib column-level SQL and ETL data-lineage DAG analyzer with upstream/downstream tracing, orphan detection, and change blast-radius reports.
纯 Python 3.12 标准库字段级 SQL/ETL 数据血缘 DAG 分析器，支持上下游追溯、孤立节点与循环检测及变更影响面报告。

- Homepage: <https://superai.fan/plugins/etl-lineage-graph>
- License: MIT

## Features / 核心功能

- **Lineage Graph Builder**: Models `table.column` edges and optional transform tags into directed table and column graphs.
  **血缘图构建**：基于 `table.column` 边与转换标记构建表级与字段级有向图。
- **Upstream & Downstream Tracing**: Discovers exact origin source columns and downstream impacted tables or dashboards with hop depth.
  **上下游追溯**：按跳数定位全部上游源字段及下游受影响表与报表节点。
- **Orphan & Cycle Detection**: Flags dead intermediate columns never reaching terminal consumers and detects circular derivation loops.
  **孤立与循环检测**：识别未流入消费端的冗余转换与循环派生依赖。
- **Change Blast-Radius Report**: Quantifies impact scope before altering source columns and emits Markdown summary.
  **变更影响面报告**：在字段变更前评估波及表/看板数量并导出 Markdown 报告。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `build_lineage_graph` | Build and summarize a column- and table-level lineage DAG. |
| `trace_upstream` | Trace all upstream origin columns feeding a target column. |
| `trace_downstream` | Trace all downstream impacted columns and tables from a source. |
| `detect_orphans_and_cycles` | Detect dead intermediate transforms and circular lineage loops. |
| `emit_blast_radius_report` | Emit a Markdown and JSON blast-radius report for changed columns. |

## CLI Usage / 命令行用法

```bash
python -m src.etl_lineage_graph --list-tools
python -m src.etl_lineage_graph --tool trace_downstream --args '{"edges": [{"source": "raw.price", "target": "stg.price"}, {"source": "stg.price", "target": "mart.rev"}], "node": "raw.price"}'
```

## Python API Example / Python 调用示例

```python
from src.etl_lineage_graph import handle_tool

edges = [
    {"source": "raw_orders.amt", "target": "stg_orders.amount", "transform": "cast_decimal"},
    {"source": "stg_orders.amount", "target": "dash_rev.total", "transform": "sum"},
]
out = handle_tool("trace_downstream", {"edges": edges, "node": "raw_orders.amt"})
print(out["ok"], out["result"]["impacted_tables"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
