# Graph-Database Modeling Review Skill / 图数据库建模与查询评审技能包

Offline graph-database modeling and query review skill built with pure Python 3.12 stdlib and zero network calls.

基于纯 Python 3.12 标准库的离线图数据库建模与查询评审技能包，零网络调用，覆盖超级节点风险、遍历深度上限、属性与边建模权衡、索引约束及备份恢复检查。

## Features / 核心特性
- **Supernode risk detector**: Flag extreme node degrees, hub fan-out skew, and missing bucketing/filtering strategies.
- **Traversal query auditor**: Catch unbounded variable-length paths, missing `LIMIT`/timeouts, string-interpolated queries, and full-label scans.
- **Schema & index checker**: Verify unique node-key constraints, consistent edge directions, and absence of large property blobs.
- **Backup & ops review**: Check encrypted snapshots, restore drill cadence, and read-replica scaling.
- **Markdown sign-off report**: Combine all sections into a clear graph-DB architecture review report.

## Tools / 工具列表
| Tool | Description |
| --- | --- |
| `audit_supernode_risk` | Audit max node degree, hub skew, and supernode mitigation strategies. |
| `audit_traversal_queries` | Check bounded hop depth, limits, timeouts, parameterization, and indexed entry nodes. |
| `audit_graph_schema_indexes` | Verify node-key constraints, edge direction hygiene, and property size bounds. |
| `audit_graph_backup_ops` | Audit graph snapshot backups, encryption, restore drills, and read scaling. |
| `render_graph_db_review` | Render a Markdown graph-database modeling & query review report. |

## CLI Usage / 命令行用法
```text
python -m src.graph_db_skill --list-tools
python -m src.graph_db_skill --tool audit_supernode_risk --args '{"node_labels":[{"label":"User","max_degree":1200,"avg_degree":18,"bucketed":false}]}'
```

## Python API / Python 调用示例
```python
from src.graph_db_skill import handle_tool

res = handle_tool(
    "audit_traversal_queries",
    {"queries": [{"name": "friends_2hop", "max_hops": 2, "has_limit": True, "timeout_ms": 1000, "parameterized": True, "uses_index_entry": True}]},
)
print(res["result"]["status"])
```

## License / 许可证
MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
