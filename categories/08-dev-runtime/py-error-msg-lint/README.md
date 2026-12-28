# Python Error Message Linter (`py-error-msg-lint`)

Pure-Python AST linter for exception and assertion message quality, zero network calls, zero third-party dependencies.

纯 Python AST 异常与断言信息质量检查器，零网络调用，零第三方依赖。

## Features / 功能特性

- **EM001 Empty Raise Argument**: Flags `raise ValueError()` or bare `raise ValueError` without diagnostic message.
- **EM002 Vague Generic Message**: Flags low-signal strings such as `"error"`, `"failed"`, `"invalid"`, or `"something went wrong"`.
- **EM003 Too-Short Message**: Detects terse error strings shorter than the configured minimum length (default: 12 chars).
- **EM004 Sensitive Variable Interpolation**: Flags f-strings or format calls that interpolate sensitive-looking variable names inside error messages.
- **EM005 Missing Context Variables**: Flags static literal messages raised inside multi-argument functions with no contextual interpolation.
- **EM006 Broad Exception Class**: Flags `raise Exception(...)` / `raise BaseException(...)` instead of specific subclasses.
- **EM007 Silent Assert**: Flags `assert <cond>` checks without diagnostic message strings.

## Tools / 工具列表

| Tool | Description / 说明 |
|------|--------------------|
| `lint_error_messages` | Run EM001–EM007 AST checks on a single Python source string. |
| `lint_error_batch` | Lint multiple `{path, source}` Python files and rank quality scores. |
| `extract_error_catalog` | Build an inventory of all `raise` and `assert` statements with exception class and message metadata. |
| `score_diagnostic_clarity` | Compute message clarity metrics (average length, context ratio, generic ratio). |
| `suggest_error_rewrites` | Emit concrete rewrite suggestions for low-quality error messages. |

## CLI Usage / 命令行用法

```bash
python -m src.py_error_msg_lint --list-tools
python -m src.py_error_msg_lint --tool lint_error_messages --args '{"source": "def load(item_id):\n    raise ValueError(\"failed\")\n"}'
```

## Python API Example / Python API 示例

```python
from src import PLUGIN_ID, handle_tool

code = """
def fetch_order(order_id):
    if not order_id:
        raise ValueError("invalid")
"""

res = handle_tool("lint_error_messages", {"source": code})
assert res["ok"] is True
print(PLUGIN_ID, res["result"]["score"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
