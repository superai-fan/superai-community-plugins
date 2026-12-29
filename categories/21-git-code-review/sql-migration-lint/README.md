# Database Migration Safety & Lock-Risk Linter (`sql-migration-lint`)

数据库迁移脚本锁表风险静态审计器 — Pure Python stdlib MCP plugin auditing SQL DDL migration scripts for destructive operations, blocking table locks, `NOT NULL` additions without defaults, missing `CONCURRENTLY` index builds, and missing rollback scripts.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `lint_sql_migration` | Scan SQL DDL for drop/truncate, blocking indexes, non-null adds without defaults, and missing lock timeouts. | 扫描 SQL DDL 中的删表/清空、阻塞建索引、无默认非空加列与缺少锁超时。 |
| `classify_lock_level` | Estimate worst-case lock level (`ACCESS_EXCLUSIVE`, `SHARE`, `NONE`) for statements in a migration. | 评估迁移语句的最坏锁表级别（排他锁/共享锁/无阻塞）。 |
| `audit_migration_pair` | Verify an up-migration has a corresponding non-empty down-migration rollback script. | 核验正向迁移脚本是否配备有效的回滚（down）脚本。 |
| `render_migration_report` | Generate a Markdown migration safety gate report with zero-downtime remediation advice. | 生成含零停机改造建议的 Markdown 迁移安全门禁报告。 |

## CLI Usage / 命令行用法

```bash
python -m src.sql_migration_lint --list-tools
python -m src.sql_migration_lint --tool lint_sql_migration --args '{"sql":"CREATE INDEX idx_u ON users (email);"}'
```

## Testing / 运行测试

```bash
python -m pytest -q
```

## Zero-Trust Notes / 零信任说明

- Pure Python 3.12 standard library only (`argparse`, `json`, `re`, `typing`).
- Pure static SQL text inspection; zero database connections or subprocess execution.
