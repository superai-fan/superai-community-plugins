---
name: db-perf-audit-skill
description: Database performance review skill guiding indexing, N+1, pagination, pooling, vacuum/bloat, and locking checklists; audits SQL query hygiene, scores compliance, prioritizes bottlenecks, and renders optimization plans. / 数据库性能评审技能包，涵盖索引、N+1、分页、连接池、VACUUM 与锁竞争评审及行动计划生成。
---

# DB Performance Audit Skill / 数据库性能评审技能包

Use this skill during query reviews, scale-readiness checks, or incident follow-ups targeting relational database performance bottlenecks.
在 SQL 评审、容量评估或数据库性能故障复盘时使用本技能。

## Six Review Domains / 六大评审域

1. **Indexing (`indexing`)**: Composite key column ordering, covering indexes, unused/duplicate index cleanup, avoiding function-wrapped predicates.
2. **N+1 Avoidance (`n_plus_one`)**: Batch fetches, eager joins, query-count budgets per API call.
3. **Pagination (`pagination`)**: Keyset/cursor pagination over deep `OFFSET`, deterministic `ORDER BY` tie-breakers.
4. **Connection Pooling (`pooling`)**: Bounded pool size, idle/statement timeouts, avoiding holding connections across network I/O.
5. **Vacuum & Bloat (`vacuum_bloat`)**: Autovacuum thresholds, dead-tuple monitoring, periodic bloat/stats checks.
6. **Locking & Concurrency (`locking`)**: Short transactions, consistent row-lock ordering, `lock_timeout`, non-blocking DDL.

## Recommended Workflow / 推荐工作流

1. **Build Checklist (`build_perf_checklist`)**: Tailor checklist items to engine (`postgres`/`mysql`/`sqlite`) and workload (`oltp`/`analytics`/`mixed`).
2. **Audit Query Hygiene (`audit_query_hygiene`)**: Flag `SELECT *`, missing `LIMIT`, leading-wildcard `LIKE '%...'`, deep `OFFSET`, function-wrapped predicates, `NOT IN (SELECT ...)`, and N+1 loops.
3. **Score Compliance (`score_checklist_compliance`)**: Track `pass`/`partial`/`missing`/`na` status per control and compute domain scores.
4. **Prioritize Bottlenecks (`prioritize_bottlenecks`)**: Rank items by impact vs effort ROI into `quick_wins`, `major_projects`, `fill_ins`, and `defer`.
5. **Render Action Plan (`render_action_plan`)**: Emit a clean Markdown optimization plan ready for engineering sprints.

## Example / 示例

```python
from src.db_perf_audit_skill import handle_tool

audit = handle_tool(
    "audit_query_hygiene",
    {"queries": ["SELECT * FROM orders WHERE LOWER(email) = 'a@example.com' OFFSET 50000;"]},
)
print(audit["result"]["hygiene_score"], len(audit["result"]["findings"]))
```

## Anti-Patterns to Avoid / 应避免的反模式

- Using deep `OFFSET` pagination on high-churn tables instead of cursor/keyset predicates.
- Calling ORM lazy-loads inside loops without batching.
- Holding database transactions open while performing slow external HTTP calls.
