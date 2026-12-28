# Python Defensive Coding Linter (`py-security-lint`)

Pure-Python AST defensive coding and hygiene linter, zero network calls, zero third-party dependencies.

纯 Python AST 防御式安全编码与代码卫生检查器，零网络调用，零第三方依赖。

## Features / 功能特性

- **DS001 Assert Guard Risk**: Flags `assert` statements referencing auth/role/permission/admin checks (stripped under `-O`).
- **DS002 Weak Hash Algorithm**: Flags legacy non-cryptographic digest calls when not marked `usedforsecurity=False`.
- **DS003 Temp-File Race Pattern**: Flags deprecated temp-filename creation helpers vulnerable to race conditions.
- **DS004 Broad Handler / Silent Suppress**: Flags bare `except:` and broad catch-all handlers whose body only suppresses errors.
- **DS005 SQL String Formatting**: Flags f-strings or `%` / `.format()` SQL statements passed into cursor query methods.
- **DS006 Unsafe XML Parser Hint**: Flags standard-library XML parsing imports/calls lacking explicit entity-expansion protection.
- **DS007 Hardcoded Debug Flag Hint**: Flags `debug=True` in server entry calls.

## Tools / 工具列表

| Tool | Description / 说明 |
|------|--------------------|
| `lint_defensive_code` | Run DS001–DS007 defensive coding checks on a Python source string. |
| `lint_defensive_batch` | Scan multiple `{path, source}` Python files and rank riskiest modules. |
| `summarize_risk_profile` | Aggregate severity distribution, rule counts, and CWE-style category hints. |
| `check_sql_formatting` | Focus exclusively on DS005 formatted SQL query string patterns. |
| `suggest_remediations` | Emit concrete hardened code replacements for detected findings. |

## CLI Usage / 命令行用法

```bash
python -m src.py_security_lint --list-tools
python -m src.py_security_lint --tool lint_defensive_code --args '{"source": "def gate(is_admin):\n    assert is_admin\n    return True\n"}'
```

## Python API Example / Python API 示例

```python
from src import PLUGIN_ID, handle_tool

code = """
def query_user(cursor, user_id):
    cursor.execute(f"SELECT * FROM users WHERE id = {user_id}")
"""

res = handle_tool("lint_defensive_code", {"source": code})
assert res["ok"] is True
print(PLUGIN_ID, res["result"]["score"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
