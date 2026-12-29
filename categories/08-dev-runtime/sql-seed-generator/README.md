# SQL Seed Fixture Generator / SQL 确定性测试数据生成器

Pure-Python 3.12 stdlib offline DDL parser, foreign-key topological sorter, and deterministic SQL `INSERT` / JSON fixture generator.
纯 Python 3.12 标准库离线 DDL 解析、外键拓扑排序与确定性 SQL `INSERT` / JSON 测试夹具生成插件。

- Homepage: <https://superai.fan/plugins/sql-seed-generator>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **CREATE TABLE DDL Parser**: Parses column types, `PRIMARY KEY`, `NOT NULL`, `UNIQUE`, `DEFAULT`, `ENUM(...)`, `CHECK (col IN (...))`, inline and table-level `FOREIGN KEY ... REFERENCES`.
  **DDL 约束解析**：提取列类型、主键、非空、唯一、默认值、枚举、检查约束及外键引用。
- **FK Topological Ordering**: Orders parent tables before child tables via Kahn's algorithm and flags circular FK dependencies cleanly.
  **外键拓扑排序**：自动保证父表先于子表插入，并检测循环外键引用。
- **Reproducible Seed Rows**: Uses seeded `random.Random` to emit deterministic `INSERT INTO` SQL or structured JSON fixtures respecting uniqueness and valid FK references.
  **确定性数据生成**：基于固定种子输出可复现且满足唯一性与外键一致性的测试数据。
- **Boundary Cases**: Optionally mixes nullables, zero/max-length strings, and enum extremes into generated datasets for thorough QA testing.
  **边界值用例**：可按需生成空值、边界长度字符串与枚举极值记录。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `parse_ddl` | Parse one or more `CREATE TABLE` DDL statements into structured table schemas. |
| `order_tables` | Topologically order tables parent-first and detect foreign-key cycles. |
| `generate_inserts` | Generate reproducible SQL `INSERT INTO` statements respecting FK/UNIQUE/CHECK constraints. |
| `generate_json_fixtures` | Emit deterministic fixture rows as JSON grouped in topological insert order. |
| `generate_boundary_cases` | Generate edge-case rows (NULLs, empty/max strings, zero/min/max values) per table. |

## CLI Usage / 命令行用法

```bash
python -m src.sql_seed_generator --list-tools
python -m src.sql_seed_generator --tool generate_inserts --args '{"ddl": "CREATE TABLE users (id INT PRIMARY KEY, email VARCHAR(120) UNIQUE NOT NULL);", "rows_per_table": 2, "seed": 7}'
```

## Python API Example / Python 调用示例

```python
from src.sql_seed_generator import handle_tool

out = handle_tool("generate_inserts", {"ddl": "CREATE TABLE items (id INT PRIMARY KEY, name VARCHAR(40));", "rows_per_table": 2})
print(out["ok"], len(out["result"]["statements"]))
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
