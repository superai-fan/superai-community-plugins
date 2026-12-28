# Python Comprehension Loop Linter (`py-comprehen-lint`)

Pure-Python AST loop-refactor advisor for comprehensions and generator expressions, zero network calls, zero third-party dependencies.

纯 Python AST 循环与推导式重构顾问，零网络调用，零第三方依赖。

## Features / 功能特性

- **CL001 List Append Loop**: Flags `items = []; for row in data: items.append(...)` convertible to a list comprehension.
- **CL002 Set Add Loop**: Flags `seen = set(); for row in data: seen.add(...)` convertible to a set comprehension.
- **CL003 Dict Assign Loop**: Flags `mapping = {}; for row in data: mapping[key] = val` convertible to a dict comprehension.
- **CL004 Eager List inside Reduction**: Detects `any([...])`, `all([...])`, `sum([...])`, `min([...])`, `max([...])`, and `",".join([...])` allocating a temporary list.
- **CL005 Early-Exit `any()` / `all()` Loop**: Flags simple search loops returning `True`/`False` convertible to `any()` or `all()`.
- **CL006 Accumulation `sum()` Loop**: Flags `total = 0; for val in seq: total += val` convertible to `sum(...)`.
- **CL007 Overly Complex Comprehension**: Warns when a comprehension chains 3+ `for` clauses or nested comprehensions hurting readability.

## Tools / 工具列表

| Tool | Description / 说明 |
|------|--------------------|
| `lint_loops` | Run CL001–CL007 checks on a Python source string and return findings + score. |
| `lint_loops_batch` | Audit multiple `{path, source}` Python files and rank refactor opportunities. |
| `find_eager_allocations` | Focus exclusively on CL004 eager list allocations passed into reductions/joins. |
| `suggest_refactors` | Generate concrete comprehension/generator replacement snippets for every finding. |
| `score_pythonic_loops` | Compute loop-hygiene score, refactor count, and per-rule distribution. |

## CLI Usage / 命令行用法

```bash
python -m src.py_comprehen_lint --list-tools
python -m src.py_comprehen_lint --tool lint_loops --args '{"source": "def total(nums):\n    return sum([num * 2 for num in nums])\n"}'
```

## Python API Example / Python API 示例

```python
from src import PLUGIN_ID, handle_tool

code = """
def double_all(values):
    out = []
    for item in values:
        out.append(item * 2)
    return out
"""

res = handle_tool("suggest_refactors", {"source": code})
assert res["ok"] is True
print(PLUGIN_ID, res["result"]["refactors"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
