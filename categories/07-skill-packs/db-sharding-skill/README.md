# Database Sharding & Partitioning Skill / 数据库分库分表架构设计技能包

Offline horizontal sharding and partitioning design-review skill built with pure Python 3.12 stdlib and zero network calls.

基于纯 Python 3.12 标准库的离线数据库分库分表与分区设计评审技能包，零网络调用，涵盖分片键基数评估、热点倾斜检测、跨分片查询审计、重分片就绪度检查与评审报告生成。

## Features / 核心特性
- **Shard-key evaluator**: Score cardinality multiplier, monotonicity/hot-write risk, immutability, nullability, and query alignment.
- **Hot-shard skew analyzer**: Compute max/mean ratio, top-shard traffic share, Gini skew coefficient, and overloaded shard IDs.
- **Cross-shard query auditor**: Flag scatter-gather dominance, cross-shard joins, and multi-shard transactions.
- **Resharding readiness checklist**: Verify virtual buckets, dual-write backfill, reconciliation, routing cache TTL, and rollback plan.
- **Markdown sign-off report**: Emit an architecture review report with `READY` / `CONDITIONAL` / `BLOCKED` gate status.

## Tools / 工具列表
| Tool | Description |
| --- | --- |
| `evaluate_shard_key` | Evaluate shard-key cardinality, routing strategy, mutability, and query alignment. |
| `detect_hot_shard_risk` | Measure shard skew (max/avg ratio, Gini index, top share) and flag hot shards. |
| `audit_cross_shard_queries` | Audit query mix for scatter-gather scans, cross-shard joins, and distributed txns. |
| `plan_resharding_readiness` | Check operational readiness for online shard splits and migrations. |
| `render_sharding_review` | Render a Markdown sharding architecture design-review report. |

## CLI Usage / 命令行用法
```text
python -m src.db_sharding_skill --list-tools
python -m src.db_sharding_skill --tool detect_hot_shard_risk --args '{"shards":[{"id":"s0","load":100},{"id":"s1","load":110},{"id":"s2","load":95}]}'
```

## Python API / Python 调用示例
```python
from src.db_sharding_skill import handle_tool

res = handle_tool(
    "evaluate_shard_key",
    {"key_name": "tenant_id", "cardinality": 10000, "shard_count": 16, "strategy": "hash", "query_coverage_pct": 95},
)
print(res["result"]["status"])
```

## License / 许可证
MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
