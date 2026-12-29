# SQL Partition & Pruning QA (`sql-partition-qa`)

Offline SQL table-partitioning and pruning advisor, zero network calls, zero third-party dependencies.

离线 SQL 表分区与裁剪顾问，零网络调用，零第三方依赖。

## Features / 功能特性

- **Partition DDL Parser**: Parses `PARTITION BY RANGE|LIST|HASH` clauses, keys, and partition definitions.
- **Skew & Hot-Partition Analysis**: Computes max/mean ratio, Gini coefficient, and empty/overweight partition warnings.
- **Pruning Predicate Audit**: Checks `WHERE` clauses for missing partition-key filters or non-sargable function wrappers (e.g. `YEAR(created_at)`).
- **Strategy Recommender**: Recommends RANGE, LIST, or HASH partitioning from cardinality, time-series flags, and retention goals.
- **Retention Drop Plan Generator**: Builds safe `DETACH`/`DROP PARTITION` SQL statements for expired partitions with rollback guards.

## Tools / 工具列表

| Tool | Description / 说明 |
|------|--------------------|
| `audit_partition_ddl` | Parse `CREATE TABLE ... PARTITION BY ...` DDL and flag structural key or bound risks. |
| `analyze_partition_skew` | Measure row/size skew ratio, Gini index, and outlier partitions. |
| `check_query_pruning` | Audit SQL queries against a partition key to detect missing or non-sargable pruning predicates. |
| `recommend_partition_strategy` | Recommend RANGE/LIST/HASH key design from table metadata. |
| `plan_retention_drops` | Generate dry-run `DROP`/`DETACH` statements for partitions older than the retention window. |

## CLI Usage / 命令行用法

```bash
python -m src.sql_partition_qa --list-tools
python -m src.sql_partition_qa --tool check_query_pruning --args '{"partition_key": "created_at", "queries": ["SELECT * FROM events WHERE status = 1"]}'
```

## Python API Example / Python API 示例

```python
from src import PLUGIN_ID, handle_tool

res = handle_tool(
    "analyze_partition_skew",
    {"partitions": [{"name": "p1", "rows": 100}, {"name": "p2", "rows": 9000}]},
)
assert res["ok"] is True
print(PLUGIN_ID, res["result"]["skew_ratio"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
