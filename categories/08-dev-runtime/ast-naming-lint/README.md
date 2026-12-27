# AST PEP 8 Naming Linter (`ast-naming-lint`)

Pure-Python AST PEP 8 naming, shadowing, and export consistency linter, zero network calls, zero third-party dependencies.

纯 Python AST PEP 8 命名规范、内置遮蔽与 `__all__` 导出一致性检查器，零网络调用，零第三方依赖。

## Features / 功能特性

- **NM001 Function/Method/Arg `snake_case`**: Flags camelCase or uppercase function/parameter names.
- **NM002 Class `CapWords`**: Flags non-CamelCase class declarations (e.g. `class user_model:`).
- **NM003 Module Constant `UPPER_CASE`**: Flags lowercase top-level literal constants when not prefixed with `_`.
- **NM004 Builtin Shadowing**: Detects variables, parameters, or functions shadowing Python builtins (`list`, `dict`, `id`, `type`, `input`, etc.).
- **NM005 Ambiguous Single-Letter Names**: Flags `l`, `O`, and `I` variables that look like digits.
- **NM006 `__all__` Consistency**: Flags names listed in `__all__` that are undefined in the module, plus duplicate entries.
- **NM007 Invalid `self` / `cls` First Arg**: Flags instance methods not starting with `self` and `@classmethod` not starting with `cls`.

## Tools / 工具列表

| Tool | Description / 说明 |
|------|--------------------|
| `lint_naming` | Run NM001–NM007 naming and export checks on a Python source string. |
| `lint_naming_batch` | Audit multiple `{path, source}` Python files and rank naming scores. |
| `find_builtin_shadows` | List every local, parameter, or top-level binding that shadows a Python builtin. |
| `check_dunder_all` | Validate `__all__` entries against defined/imported module symbols. |
| `suggest_renames` | Produce canonical PEP 8 rename suggestions for flagged identifiers. |

## CLI Usage / 命令行用法

```bash
python -m src.ast_naming_lint --list-tools
python -m src.ast_naming_lint --tool lint_naming --args '{"source": "def BadFunc(id):\n    l = 1\n    return id + l\n"}'
```

## Python API Example / Python API 示例

```python
from src import PLUGIN_ID, handle_tool

code = """
class user_record:
    def fetch(this, list):
        return list
"""

res = handle_tool("lint_naming", {"source": code})
assert res["ok"] is True
print(PLUGIN_ID, res["result"]["score"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
