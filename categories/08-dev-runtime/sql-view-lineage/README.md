# SQL View Lineage DAG (`sql-view-lineage`)

Offline SQL `VIEW` and `MATERIALIZED VIEW` dependency DAG builder, zero network calls, zero third-party dependencies.

离线 SQL `VIEW` 与 `MATERIALIZED VIEW` 依赖血缘 DAG 构建器，零网络调用，零第三方依赖。

## Features / 功能特性

- **View Dependency Extraction**: Parses `CREATE [OR REPLACE] [MATERIALIZED] VIEW ... AS SELECT ... FROM/JOIN` statements across schemas.
- **Lineage Depth & Fan-In Hotspots**: Identifies deeply stacked view chains (default threshold: depth >= 3) and high fan-in base tables/views.
- **Cycle Detection**: Flags circular view references that break schema creation or materialized refreshes.
- **Topological Refresh Order**: Computes exact refresh wave levels and generates `REFRESH MATERIALIZED VIEW` SQL commands.
- **Impact Analysis & Mermaid Graph**: Traces downstream views affected when a base table or upstream view changes.

## Tools / 工具列表

| Tool | Description / 说明 |
|------|--------------------|
| `build_view_lineage` | Parse SQL DDL and return view nodes, base tables, edges, depths, and hotspot flags. |
| `compute_refresh_order` | Compute topological refresh order, parallel waves, and materialized-view refresh SQL. |
| `detect_view_cycles` | Detect direct or indirect circular dependencies among SQL views. |
| `trace_downstream_impact` | List every downstream view transitively impacted by modifying a target table or view. |
| `render_lineage_mermaid` | Emit a Mermaid `flowchart LR` distinguishing base tables, views, and materialized views. |

## CLI Usage / 命令行用法

```bash
python -m src.sql_view_lineage --list-tools
python -m src.sql_view_lineage --tool compute_refresh_order --args '{"sql": "CREATE VIEW v_base AS SELECT * FROM raw_orders; CREATE MATERIALIZED VIEW mv_daily AS SELECT * FROM v_base;"}'
```

## Python API Example / Python API 示例

```python
from src import PLUGIN_ID, handle_tool

sql = """
CREATE VIEW v_active AS SELECT * FROM orders WHERE status = 'open';
CREATE MATERIALIZED VIEW mv_summary AS SELECT * FROM v_active;
"""

res = handle_tool("compute_refresh_order", {"sql": sql})
assert res["ok"] is True
print(PLUGIN_ID, res["result"]["refresh_order"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
