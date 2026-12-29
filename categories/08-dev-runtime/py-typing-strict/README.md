# Python Strict Typing Readiness (`py-typing-strict`)

Pure-Python AST `mypy` / `pyright` strict-mode readiness checker, zero network calls, zero third-party dependencies.

纯 Python AST `mypy` / `pyright` 严格模式类型检查就绪度分析器，零网络调用，零第三方依赖。

## Features / 功能特性

- **TS001 Untyped Function Definition**: Flags functions missing parameter or return type annotations.
- **TS002 Bare Generic Container**: Flags unparameterized `list`, `dict`, `set`, `tuple`, `List`, `Dict`, `Set`, `Tuple`, `Callable`.
- **TS003 Explicit `Any` Usage**: Tracks `Any` annotations that weaken strict-mode guarantees.
- **TS004 Unscoped `# type: ignore`**: Flags blanket `# type: ignore` comments lacking an error code `[code]`.
- **TS005 Implicit Optional Default**: Detects parameters defaulting to `None` whose annotation omits `None` / `Optional`.
- **TS006 Legacy `typing.List`/`Optional` Style**: Advises migrating to PEP 585/604 (`list[...]`, `T | None`) on Python 3.10+.
- **Rollout Wave Planner**: Ranks files in a batch into Wave 1 (ready now), Wave 2 (quick fixes), and Wave 3 (refactor needed).

## Tools / 工具列表

| Tool | Description / 说明 |
|------|--------------------|
| `audit_strict_readiness` | Run TS001–TS006 checks on a Python source string and return strictness score. |
| `audit_readiness_batch` | Scan multiple `{path, source}` files and produce a prioritized strict-mode rollout plan. |
| `audit_type_ignores` | Inventory all `# type: ignore` comments and flag unscoped suppressions. |
| `score_annotation_coverage` | Compute parameter and return annotation coverage ratios per function. |
| `plan_strict_waves` | Group files into Wave 1/2/3 strict-mode adoption batches. |

## CLI Usage / 命令行用法

```bash
python -m src.py_typing_strict --list-tools
python -m src.py_typing_strict --tool audit_strict_readiness --args '{"source": "def load_items(raw: list) -> dict:\n    return {}\n"}'
```

## Python API Example / Python API 示例

```python
from src import PLUGIN_ID, handle_tool

code = """
from typing import Any, List

def combine(items: List, limit: int = None) -> Any:
    return items[:limit]  # type: ignore
"""

res = handle_tool("audit_strict_readiness", {"source": code})
assert res["ok"] is True
print(PLUGIN_ID, res["result"]["score"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
