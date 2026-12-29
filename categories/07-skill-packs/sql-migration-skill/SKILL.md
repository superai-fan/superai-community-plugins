---
name: sql-migration-skill
description: Zero-downtime SQL schema migration planning and review skill: lint locking or destructive DDL, generate expand-contract rollout plans, synthesize rollback scripts, score migration risk, and render execution runbooks. / 零停机 SQL Schema 迁移规划与审查技能包，支持锁表与破坏性 DDL 检查、Expand-Contract 方案、回滚脚本、风险评估与执行手册生成。
---

# SQL Migration Skill / 零停机 SQL 迁移技能包

Use this skill whenever preparing, reviewing, or approving production SQL schema migrations (PostgreSQL, MySQL, SQLite, or ANSI SQL).
当准备、评审或审批生产环境 SQL Schema 变更（PostgreSQL、MySQL、SQLite 等）时使用本技能。

## Zero-Downtime Principles / 零停机原则

1. **Expand, Dual-Write, Backfill, Cutover, Contract**: Never drop or rename columns in place while running application versions still reference them.
2. **Bound Lock Wait Times**: Always configure `lock_timeout` and `statement_timeout` before DDL so blocked operations fail fast instead of stalling connection pools.
3. **Avoid Long Table Rewrites**: Prefer `CREATE INDEX CONCURRENTLY`, `ADD CONSTRAINT ... NOT VALID` + `VALIDATE CONSTRAINT`, and nullable expand columns on hot tables.
4. **Reversible by Design**: Every production migration needs a tested rollback script or verified snapshot restoration path.

## Recommended Workflow / 推荐工作流

1. **Lint DDL (`lint_sql_migration`)**: Detect destructive ops (`DROP TABLE`, `DROP COLUMN`, `TRUNCATE`), locking ops (missing `CONCURRENTLY`, `ALTER COLUMN TYPE`, direct `SET NOT NULL`, missing `NOT VALID`), and unsafe `UPDATE`/`DELETE` statements lacking `WHERE`.
2. **Plan Expand-Contract (`plan_expand_contract`)**: Generate phased rollout steps (`rename_column`, `change_type`, `add_not_null`, `drop_column`, `add_index`, `split_table`) with SQL templates and invariants.
3. **Synthesize Rollback (`generate_rollback`)**: Build inverse SQL for reversible statements and explicitly flag irreversible operations.
4. **Score Risk Gate (`score_migration_risk`)**: Combine DDL risk with table row count, peak window, backup confirmation, timeout guards, and rollback readiness to produce `approve`, `review_required`, or `block`.
5. **Emit Runbook (`render_migration_runbook`)**: Produce a shareable Markdown execution runbook with pre-flight checklist, step list, rollback block, and abort criteria.

## Pre-Flight Review Checklist / 变更评审清单

- [ ] SQL tested against staging clone with representative row volume.
- [ ] `lock_timeout` / `statement_timeout` configured at top of migration session.
- [ ] Postgres index builds use `CONCURRENTLY` (outside transaction blocks).
- [ ] New `NOT NULL` or foreign-key constraints added safely (`NOT VALID` -> validate).
- [ ] Destructive drops separated into a later contract release after traffic cutover.
- [ ] Rollback SQL generated and irreversible steps backed by verified snapshot.
- [ ] Monitoring dashboards open for lock waits, replication lag, and 5xx error ratio.

## Example / 示例

```python
from src.sql_migration_skill import handle_tool

res = handle_tool(
    "lint_sql_migration",
    {
        "dialect": "postgres",
        "sql": "CREATE INDEX idx_orders_user ON orders (user_id);\nALTER TABLE orders DROP COLUMN legacy_code;",
    },
)
print(res["result"]["risk_level"], len(res["result"]["findings"]))
```

## Anti-Patterns to Avoid / 应避免的反模式

- Running `ALTER TABLE ... RENAME COLUMN` simultaneously with application deploys.
- Executing unindexed full-table `UPDATE` backfills in a single giant transaction.
- Adding `NOT NULL` directly on large active tables without validating in two steps.
- Deploying destructive `DROP` statements without a prior verified backup and soak period.
