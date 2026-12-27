# Python Boolean Simplifier (`py-bool-simplifier`)

Pure-Python AST conditional and boolean logic analyzer, zero network calls, zero third-party dependencies.

纯 Python AST 条件与布尔逻辑复杂度分析器，零网络调用，零第三方依赖。

## Features / 功能特性

- **BL001 Deep Nested Conditionals**: Flags `if` nesting depths exceeding threshold (default: 3).
- **BL002 De Morgan Candidates**: Detects `not (a and b)`, `not (a or b)`, and compound negated comparisons.
- **BL003 Double Negation**: Finds `not (not x)` expressions that can collapse to `bool(x)` or `x`.
- **BL004 Redundant Boolean Comparison**: Flags `== True`, `!= False`, `is True` vs direct truthiness or explicit checks.
- **BL005 Negated Comparison**: Detects `not (x == y)`, `not (x in y)`, `not (x is y)` with cleaner `!=` / `not in` / `is not` rewrites.
- **BL006 Guard-Clause Opportunity**: Identifies arrow-shaped functions whose body is wrapped inside a single outer `if` block.
- **BL007 Duplicate Branch Operand**: Flags repeated sub-expressions inside `and` / `or` chains (`a and b and a`).
- **BL008 Long Boolean Expression**: Detects overly complex conditions exceeding operand budget (default: 4 terms).

## Tools / 工具列表

| Tool | Description / 说明 |
|------|--------------------|
| `analyze_conditionals` | Run all BL001–BL008 checks on Python source code and emit findings, nesting stats, and score. |
| `find_de_morgan_candidates` | Extract negated boolean expressions and generate simplified De Morgan rewrites. |
| `suggest_guard_clauses` | Detect deeply nested or single-wrapper `if` blocks and emit early-return flattening hints. |
| `score_branch_complexity` | Compute per-function max nesting depth, branch count, boolean operand count, and risk tier. |
| `simplify_expression` | Parse a standalone Python boolean expression and return normalized AST simplification suggestions. |

## CLI Usage / 命令行用法

```bash
python -m src.py_bool_simplifier --list-tools
python -m src.py_bool_simplifier --tool simplify_expression --args '{"expression": "not (flag_a or flag_b)"}'
```

## Python API Example / Python API 示例

```python
from src import PLUGIN_ID, handle_tool

code = """
def check_item(item):
    if item is not None:
        if item.active == True:
            if not (item.expired or item.blocked):
                return True
    return False
"""

res = handle_tool("analyze_conditionals", {"source": code})
assert res["ok"] is True
print(PLUGIN_ID, res["result"]["summary"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
