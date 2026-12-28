# Python Generator & Async-Gen AST (`py-coroutine-ast`)

Pure-Python AST generator and async-generator lifecycle auditor, zero network calls, zero third-party dependencies.

纯 Python AST 生成器与异步生成器生命周期审计器，零网络调用，零第三方依赖。

## Features / 功能特性

- **CG001 Explicit `raise StopIteration` Inside Generator (PEP 479)**: Flags `raise StopIteration` which turns into `RuntimeError` inside Python 3.7+ generators.
- **CG002 `yield` Inside `try ... finally` Cleanup Trap**: Flags `yield` wrapped in `try/finally` where delayed closing leaks resources or runs outside caller task scope.
- **CG003 Loop Forwarding Eligible for `yield from`**: Flags `for item in src: yield item` loops convertible to `yield from src`.
- **CG004 `yield` Inside `async def` With Value `return`**: Flags async generators using `return <value>` (SyntaxError / invalid semantics) or `yield from`.
- **CG005 Async Generator Used With Sync `for`**: Flags `for` iterating directly over a known module-local async generator instead of `async for`.
- **CG006 Unclosed `with` Holding Resource Across `yield`**: Warns when a context manager opens outside a `yield` and lacks explicit cleanup note or `contextlib.closing`.

## Tools / 工具列表

| Tool | Description / 说明 |
|------|--------------------|
| `audit_generators` | Run CG001–CG006 AST checks on sync and async generators in Python source. |
| `audit_generators_batch` | Scan multiple `{path, source}` Python files and rank lifecycle scores. |
| `extract_generator_inventory` | List every sync/async generator with `yield`, `yield from`, and `try/finally` counts. |
| `check_async_gen_usage` | Check `async for` vs sync `for` usage against defined async generators. |
| `summarize_lifecycle_risk` | Return severity counts, generator stats, and cleanup advice. |

## CLI Usage / 命令行用法

```bash
python -m src.py_coroutine_ast --list-tools
python -m src.py_coroutine_ast --tool audit_generators --args '{"source": "def stream(items):\n    for elem in items:\n        yield elem\n"}'
```

## Python API Example / Python API 示例

```python
from src import PLUGIN_ID, handle_tool

code = """
def gen(items):
    for item in items:
        yield item
    raise StopIteration()
"""

res = handle_tool("audit_generators", {"source": code})
assert res["ok"] is True
print(PLUGIN_ID, res["result"]["score"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
