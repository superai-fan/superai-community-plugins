# SQL DDL Schema Diff Kit / SQL 表结构差异与安全迁移工具

Pure-Python 3.12 stdlib offline SQL `CREATE TABLE` / `CREATE INDEX` DDL schema differ and safe migration-step generator.
纯 Python 3.12 标准库离线 SQL 表结构差异对比、破坏性变更告警与安全迁移脚本生成插件。

- Homepage: <https://superai.fan/plugins/sql-ddl-diff-kit>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Schema Snapshot Parser**: Parses `CREATE TABLE` and `CREATE INDEX` DDL statements into comparable maps of columns, types, nullability, defaults, PKs, and indexes.
  **DDL 快照解析**：提取表、列类型、可空性、默认值、主键与索引结构。
- **Destructive Change Detection**: Flags dropped tables, dropped columns, type changes, tightened `NOT NULL` constraints without defaults, and dropped indexes.
  **破坏性变更告警**：识别删表、删列、类型变动、新增非空约束及删除索引。
- **Safe Migration Drafts**: Emits expand-first SQL migration steps (`ADD COLUMN`, `CREATE INDEX CONCURRENTLY`, commented destructive drops for manual review).
  **安全迁移草案**：生成向后兼容的扩张阶段 SQL 并标注需人工复核的破坏性操作。
- **Risk Scoring & Verdict**: Classifies overall migration risk (`low`/`medium`/`high`/`critical`) with rollback readiness notes.
  **风险评估与分级**：输出迁移风险等级与回滚提示。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `diff_ddl` | Compare v1 vs v2 SQL DDL snapshots for table, column, and index changes. |
| `parse_snapshot` | Parse SQL DDL text into a normalized schema snapshot dictionary. |
| `draft_migration` | Draft safe SQL migration steps from v1 to v2 with review warnings. |
| `check_destructive` | Return only destructive/breaking DDL changes and risk verdict. |
| `summarize_risk` | Return a concise risk score and change-count summary comparing two DDLs. |

## CLI Usage / 命令行用法

```bash
python -m src.sql_ddl_diff_kit --list-tools
python -m src.sql_ddl_diff_kit --tool diff_ddl --args '{"old_ddl": "CREATE TABLE items (id INT PRIMARY KEY);", "new_ddl": "CREATE TABLE items (id INT PRIMARY KEY, title TEXT);"}'
```

## Python API Example / Python 调用示例

```python
from src.sql_ddl_diff_kit import handle_tool

out = handle_tool("draft_migration", {"old_ddl": "CREATE TABLE users (id INT PRIMARY KEY);", "new_ddl": "CREATE TABLE users (id INT PRIMARY KEY, email VARCHAR(120));"})
print(out["ok"], out["result"]["migration_sql"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
