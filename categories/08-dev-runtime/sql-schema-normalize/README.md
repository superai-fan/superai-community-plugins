# SQL Schema Normalizer & Advisor / SQL 表结构范式与反模式顾问

Pure-Python 3.12 stdlib offline relational DDL normalization reviewer, anti-pattern detector, and 1NF–3NF readiness scorer.
纯 Python 3.12 标准库离线关系型 DDL 范式检查、反模式诊断与 1NF–3NF 就绪度评分插件。

- Homepage: <https://superai.fan/plugins/sql-schema-normalize>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **DDL Schema Parser**: Parses `CREATE TABLE` and `CREATE INDEX` statements to extract columns, types, PKs, FKs, nullability, and indexed columns.
  **DDL 与索引解析**：提取表列类型、主键、外键、可空性及现有索引覆盖情况。
- **Anti-Pattern Audit (`SN001`–`SN008`)**: Detects missing PKs, unindexed FKs, wide tables, repeating-column groups (`tag1`, `tag2`, `tag3`), CSV-in-column smells, EAV tables, nullable join keys, and floating-point money columns.
  **反模式检测**：识别缺失主键、外键无索引、宽表、重复编号列、多值列、EAV 表、可空外键及浮点金额列。
- **1NF–3NF Readiness Score**: Scores each table across first, second, and third normal form hygiene with actionable refactor advice.
  **范式就绪评分**：按 1NF–3NF 原则逐表评分并给出拆分与改造建议。
- **Index & Refactor DDL Suggestions**: Emits `CREATE INDEX` statements for unindexed FK columns and concrete decomposition advice.
  **索引与重构建议**：自动生成缺失外键索引的 `CREATE INDEX` 语句。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `audit_normalization` | Run full 1NF–3NF and anti-pattern checks on SQL DDL text. |
| `find_antipatterns` | Filter findings by severity or rule code (`SN001`–`SN008`). |
| `suggest_fk_indexes` | Emit `CREATE INDEX` DDL for foreign-key columns lacking supporting indexes. |
| `score_normal_forms` | Return per-table 1NF, 2NF, and 3NF readiness scores. |
| `explain_rule` | Explain one rule code (`SN001`–`SN008`) or list all rules. |

## CLI Usage / 命令行用法

```bash
python -m src.sql_schema_normalize --list-tools
python -m src.sql_schema_normalize --tool audit_normalization --args '{"ddl": "CREATE TABLE notes (body TEXT);"}'
```

## Python API Example / Python 调用示例

```python
from src.sql_schema_normalize import handle_tool

out = handle_tool("audit_normalization", {"ddl": "CREATE TABLE invoices (id INT PRIMARY KEY, total_amount FLOAT);"})
print(out["ok"], out["result"]["grade"], len(out["result"]["findings"]))
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
