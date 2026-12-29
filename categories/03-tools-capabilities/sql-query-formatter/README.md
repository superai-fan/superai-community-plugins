# SQL Query Formatter & Linter / 离线 SQL 格式化与审查器

Pure-Python 3.12 stdlib SQL lexer, formatter, minifier, linter, dialect checker, and reference extractor with zero external dependencies and zero database connections.
纯 Python 3.12 标准库离线 SQL 词法分析、格式化、压缩、反模式审查、方言检测与表列引用提取插件，零外部依赖、零数据库连接。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **SQL Lexer**: Tokenizes keywords, identifiers (quoted, backtick, bracket), strings, numbers, parameters, operators, line comments (`--`), and block comments (`/* ... */`).
  **词法分析器**：精确切分关键字、各类引号标识符、字符串字面量、占位符参数、运算符与单/多行注释。
- **Formatter & Minifier**: Configurable keyword case (`upper`/`lower`/`preserve`), indent width, trailing/leading commas, CTE/JOIN/CASE alignment, comment preservation, and safe literal-preserving minification.
  **格式化与压缩**：支持关键字大小写、缩进配置、前/后置逗号、CTE/JOIN/CASE 对齐、注释保留与安全压缩。
- **Anti-Pattern Linter & Dialect Checks**: Detects `SELECT *`, `UPDATE`/`DELETE` without `WHERE`, implicit cross joins, unaliased subqueries, `LIMIT` without `ORDER BY`, leading-wildcard `LIKE`, plus `postgres`, `mysql`, and `sqlite` dialect incompatibilities.
  **反模式审查与方言检测**：识别常见危险 SQL 反模式以及 PostgreSQL / MySQL / SQLite 方言兼容问题。
- **Reference Extraction**: Separates CTEs from physical tables, captures table aliases, join kinds, qualified columns, and statement types.
  **引用提取**：自动区分 CTE 与真实表名，提取别名、连接类型、限定列名及语句类型。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `format_sql` | Format SQL with keyword casing, indent, comma style, and comment preservation. |
| `minify_sql` | Minify SQL safely while preserving strings, identifiers, and optional block comments. |
| `lint_sql` | Lint SQL for anti-patterns and dialect compatibility (`ansi`/`postgres`/`mysql`/`sqlite`). |
| `extract_references` | Extract statement types, CTEs, tables, aliases, and column references. |
| `tokenize_sql` | Return structured lexer tokens with type, value, line, and column. |

## CLI Usage / 命令行用法

```bash
python -m src.sql_query_formatter --list-tools
python -m src.sql_query_formatter --tool lint_sql --args '{"sql": "DELETE FROM users;", "dialect": "postgres"}'
```

## Python API Example / Python 调用示例

```python
from src.sql_query_formatter import handle_tool

out = handle_tool("format_sql", {"sql": "select a, b from users where a = 1", "keyword_case": "upper"})
print(out["ok"], out["result"]["formatted"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
