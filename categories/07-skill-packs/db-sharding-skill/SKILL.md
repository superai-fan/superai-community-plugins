---
name: db-sharding-skill
description: Bilingual horizontal database sharding and partitioning design skill for evaluating shard-key cardinality, hot-shard risk, cross-shard joins, resharding plans, and operational checklists.
---

# Database Sharding & Partitioning Skill / 数据库分库分表架构设计技能包

## When to Use / 适用场景
- Planning horizontal sharding or range/hash partitioning for fast-growing relational or NoSQL tables.
- Reviewing an existing sharded cluster for skew, scatter-gather bottlenecks, or upcoming shard splits.
- 在评估分库分表方案、选择分片键、排查热点分片倾斜或规划在线重分片迁移时使用。

## Workflow / 标准评审流程
1. **Evaluate Shard Key / 评估分片键**: Call `evaluate_shard_key` to score cardinality, monotonic hot-write risk (e.g., auto-increment/timestamp), immutability, and query filter alignment.
2. **Quantify Hot-Shard Skew / 量化热点倾斜**: Call `detect_hot_shard_risk` on simulated or live shard loads to compute peak/average ratio, top-shard share, and Gini skew index.
3. **Audit Cross-Shard Queries / 审计跨分片查询**: Call `audit_cross_shard_queries` to catch frequent scatter-gather scans, cross-shard joins, and distributed transaction anti-patterns.
4. **Check Resharding Readiness / 检查重分片就绪度**: Call `plan_resharding_readiness` to verify virtual buckets/consistent hashing, dual-write backfill, cutover parity checks, and rollback path.
5. **Render Sharding Review / 输出评审报告**: Call `render_sharding_review` to generate a Markdown sign-off report with `READY`, `CONDITIONAL`, or `BLOCKED` status.

## Review Rubric / 评审检查表
- [ ] **High cardinality & immutable shard key**: Enough distinct values (>= 10x shard count), never updated in place, and not raw monotonically increasing timestamps/IDs under hash-free range routing.
- [ ] **Bounded skew**: Peak-to-average shard load ratio <= 1.5x (block above 2.5x).
- [ ] **Query alignment**: Dominant OLTP read/write patterns include the shard key; cross-shard joins and scatter-gather queries stay rare.
- [ ] **Safe resharding**: Virtual shards or consistent hashing with dual-write reconciliation and rollback procedure documented before launch.
- [ ] **Unique ID strategy**: Globally unique IDs (UUIDv7/Snowflake/composite) avoid cross-shard sequence collisions.

## Example / 调用示例
```json
{
  "tool": "evaluate_shard_key",
  "args": {
    "key_name": "tenant_id",
    "cardinality": 50000,
    "shard_count": 32,
    "strategy": "hash",
    "is_monotonic": false,
    "is_mutable": false,
    "query_coverage_pct": 92.0
  }
}
```
