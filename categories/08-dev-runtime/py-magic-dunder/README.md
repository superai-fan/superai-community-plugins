# Python Dunder Contract Auditor (`py-magic-dunder`)

Pure-Python AST dunder-method contract auditor for Python data-model protocols, zero network calls, zero third-party dependencies.

纯 Python AST 魔术方法契约审计器，零网络调用，零第三方依赖。

## Features / 功能特性

- **DM001 `__eq__` Without `__hash__`**: Flags classes defining `__eq__` without explicitly setting `__hash__` (silently becomes unhashable).
- **DM002 Incomplete Context Manager**: Flags classes defining `__enter__` without `__exit__` (or `__aenter__` without `__aexit__`), and vice versa.
- **DM003 Invalid `__exit__` / `__aexit__` Signature**: Checks for the required 4-parameter `(self, exc_type, exc_val, exc_tb)` signature.
- **DM004 `__str__` Without `__repr__`**: Advises defining `__repr__` alongside `__str__` for unambiguous debugging.
- **DM005 Partial Ordering Protocol**: Flags classes implementing `__lt__` without `@total_ordering` or sibling comparisons (`__le__`, `__gt__`, `__ge__`).
- **DM006 Unexpected Dunder Signature Arity**: Checks parameter counts on `__eq__`, `__len__`, `__iter__`, `__repr__`, `__hash__`, `__contains__`.
- **DM007 `__del__` Finalizer Risk**: Warns against fragile `__del__` finalizers recommending context managers instead.

## Tools / 工具列表

| Tool | Description / 说明 |
|------|--------------------|
| `audit_dunder_contracts` | Run DM001–DM007 checks across all classes in Python source. |
| `audit_dunder_batch` | Scan multiple `{path, source}` Python files and rank contract scores. |
| `extract_dunder_inventory` | List every dunder method per class with argument count and protocol membership. |
| `check_protocol_pairs` | Focus on paired protocols (`__eq__`/`__hash__`, `__enter__`/`__exit__`, ordering). |
| `suggest_dunder_stubs` | Emit recommended stub snippets for missing companion dunder methods. |

## CLI Usage / 命令行用法

```bash
python -m src.py_magic_dunder --list-tools
python -m src.py_magic_dunder --tool audit_dunder_contracts --args '{"source": "class Item:\n    def __eq__(self, other):\n        return self is other\n"}'
```

## Python API Example / Python API 示例

```python
from src import PLUGIN_ID, handle_tool

code = """
class TokenBox:
    def __enter__(self):
        return self
"""

res = handle_tool("audit_dunder_contracts", {"source": code})
assert res["ok"] is True
print(PLUGIN_ID, res["result"]["score"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
