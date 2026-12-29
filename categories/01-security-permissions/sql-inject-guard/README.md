# SQL Parameterization & Injection Guard / SQL 参数化与注入风险守卫

Pure-Python 3.12 stdlib defensive Python AST and SQL parameterization scanner.
纯 Python 3.12 标准库防御性 Python AST 与 SQL 参数化安全审计插件。

- Homepage: <https://superai.fan/plugins/sql-inject-guard>
- License: MIT

## Features / 核心功能

- **Python AST Taint-Pattern Scanner**: Traces variable assignments and inline expressions passed into `execute`, `executemany`, `raw`, `query`, and `executescript`, flagging f-strings, `%` formatting, `.format()`, and `+` concatenation.
  **Python AST 污点模式扫描**：追踪变量与内联表达式流入查询接口的路径，识别 f-string、`%`、`.format()` 与 `+` 拼接风险。
- **SQL Snippet Risk Review**: Audits raw SQL template strings for placeholder mismatches, unquoted dynamic identifiers (`ORDER BY`/`GROUP BY`/`LIMIT`), and dangerous multi-statement cues.
  **SQL 模板静态审查**：检查占位符风险、动态排序/分页字段与多语句安全隐患。
- **Parameterized Rewrite Hints**: Generates safe bound-parameter equivalents (`?`, `%s`, `:name`) for sqlite3, psycopg/MySQL, and SQLAlchemy styles.
  **参数化改写建议**：输出适配 sqlite3、`%s` 与具名参数的安全绑定改写示例。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `scan_python_sql` | Parse Python source via AST and flag unsafe dynamic SQL query calls. |
| `scan_sql_snippets` | Audit raw SQL snippet strings for unsafe interpolation and risky clauses. |
| `suggest_parameterized` | Convert placeholder styles and suggest bound-parameter rewrites. |
| `audit_query_builders` | Evaluate a dict of filename->Python source files for SQL parameterization hygiene. |
| `explain_rules` | Return active rule catalog, severities, and remediation principles. |

## CLI Usage / 命令行用法

```bash
python -m src.sql_inject_guard --list-tools
python -m src.sql_inject_guard --tool explain_rules --args '{}'
```

## Python API Example / Python 调用示例

```python
from src.sql_inject_guard import handle_tool

out = handle_tool("scan_python_sql", {
    "code": "def find(cur, name):\n    cur.execute('SELECT id FROM users WHERE name = ?', (name,))\n"
})
print(out["ok"], out["result"]["verdict"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
