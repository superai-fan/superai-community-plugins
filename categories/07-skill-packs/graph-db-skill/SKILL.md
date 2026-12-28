---
name: graph-db-skill
description: Bilingual graph-database modeling and query review skill for auditing supernode risks, traversal bounds, property-vs-edge trade-offs, indexing, and backup checklists.
---

# Graph-Database Modeling Review Skill / 图数据库建模与查询评审技能包

## When to Use / 适用场景
- Modeling social, fraud, knowledge, or dependency graphs in Neo4j/Neptune/Memgraph/TigerGraph-style stores.
- Diagnosing explosive multi-hop latency, dense supernode hotspots, or missing index constraints.
- 在图数据库建模评审、超级节点排查、多跳查询上限治理与备份演练验收时使用。

## Workflow / 标准评审流程
1. **Audit Supernode Risk / 审计超级节点风险**: Call `audit_supernode_risk` to flag high-degree hub nodes, missing fan-out bucketing, and write contention traps.
2. **Audit Traversal Queries / 审计遍历查询**: Call `audit_traversal_queries` to enforce bounded hop depths, explicit `LIMIT` caps, query timeouts, parameterized queries, and indexed start nodes.
3. **Audit Schema & Indexes / 审计模型与索引**: Call `audit_graph_schema_indexes` to verify unique node-key constraints, clean edge semantics, and absence of large binary blobs inside properties.
4. **Audit Backup & Operations / 审计备份运维**: Call `audit_graph_backup_ops` for snapshot frequency, restore drill freshness, encryption, and read-replica scaling.
5. **Render Sign-Off Report / 输出评审报告**: Call `render_graph_db_review` to generate a Markdown review report (`READY`, `CONDITIONAL`, or `BLOCKED`).

## Review Rubric / 评审检查表
- [ ] **Supernodes bounded**: High-degree hubs bucketed or filtered by relationship type/time window.
- [ ] **Safe traversals**: Every variable-length query sets max hop depth, `LIMIT`, timeout, and uses parameterized bindings.
- [ ] **Indexed entry points**: Primary lookup properties backed by unique constraints/indexes; no large blobs in node properties.
- [ ] **Recoverable cluster**: Encrypted consistent backups tested via periodic restore drills.

## Example / 调用示例
```json
{
  "tool": "audit_traversal_queries",
  "args": {
    "queries": [
      {
        "name": "fraud_ring_lookup",
        "max_hops": 3,
        "has_limit": true,
        "timeout_ms": 1500,
        "parameterized": true,
        "uses_index_entry": true
      }
    ]
  }
}
```
