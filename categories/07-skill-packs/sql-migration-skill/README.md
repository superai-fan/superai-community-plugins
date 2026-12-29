# SQL Migration Skill / 零停机 SQL 迁移技能包

Pure-Python 3.12 stdlib zero-downtime SQL schema migration linter, expand-contract planner, rollback generator, and runbook builder.
纯 Python 3.12 标准库实现的零停机 SQL Schema 迁移审查、Expand-Contract 规划、回滚脚本生成与执行手册技能包。

- Homepage: <https://superai.fan/plugins/sql-migration-skill>
- License: MIT

## Features / 核心功能

- **DDL Risk Linting**: Detects locking and destructive statements (`DROP TABLE/COLUMN`, `TRUNCATE`, missing `CONCURRENTLY`, `ALTER TYPE`, direct `SET NOT NULL`, unguarded `UPDATE`/`DELETE`, `LOCK TABLE`).
  **DDL 风险审查**：识别锁表、重写表与破坏性变更并给出安全替代建议。
- **Expand-Contract Planner**: Produces 5-phase zero-downtime migration plans tailored to common schema refactors.
  **Expand-Contract 规划器**：针对常见表结构重构生成五阶段零停机方案。
- **Rollback Synthesizer**: Generates inverse rollback SQL and flags irreversible data-destroying operations.
  **回滚脚本生成**：自动推导可逆语句的回滚 SQL 并标记不可逆变更。
- **Risk Gate Scoring**: Combines DDL severity, estimated row count, backup readiness, timeouts, and traffic window into a gate verdict (`approve`/`review_required`/`block`).
  **风险门禁评分**：结合表规模、备份与超时配置给出审批门禁结论。
- **Runbook Rendering**: Exports a clean Markdown migration runbook ready for change-review tickets.
  **执行手册导出**：生成可直接用于变更评审单的 Markdown 手册。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `lint_sql_migration` | Inspect SQL statements for locking, rewrite, and destructive risks. |
| `plan_expand_contract` | Generate a phased zero-downtime expand-contract plan for a refactor. |
| `generate_rollback` | Synthesize best-effort rollback SQL and mark irreversible statements. |
| `score_migration_risk` | Compute risk score, grade, and gate decision for a migration change. |
| `render_migration_runbook` | Render a complete Markdown zero-downtime migration runbook. |

## CLI Usage / 命令行用法

```bash
python -m src.sql_migration_skill --list-tools
python -m src.sql_migration_skill --tool lint_sql_migration --args '{"dialect": "postgres", "sql": "CREATE INDEX idx_a ON users (email);"}'
```

## Python API Example / Python 调用示例

```python
from src.sql_migration_skill import handle_tool

out = handle_tool(
    "plan_expand_contract",
    {"operation": "rename_column", "table": "orders", "column": "legacy_id", "new_column": "external_id"},
)
print(out["ok"], len(out["result"]["phases"]))
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
