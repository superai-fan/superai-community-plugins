# Python Dead Branch & Folding QA (`py-dead-branch`)

Pure-Python AST constant-folding and unreachable-branch detector, zero network calls, zero third-party dependencies.

纯 Python AST 常量折叠与不可达分支检测器，零网络调用，零第三方依赖。

## Features / 功能特性

- **DB001 Post-Terminator Unreachable Code**: Flags statements immediately following `return`, `raise`, `break`, or `continue` in the same block.
- **DB002 Constant Branch Condition**: Folds constant expressions (`if True:`, `if 1 == 2:`, `if not False:`) and flags always-taken or never-taken branches.
- **DB003 Duplicate `if`/`elif` Test**: Detects identical condition expressions appearing twice in the same `if`/`elif` chain.
- **DB004 Boolean Tautology / Contradiction**: Flags `x and not x`, `x or not x`, `x == x`, and `x != x`.
- **DB005 Empty Pass-Only Branch**: Flags redundant `if ...: pass` blocks with no `else` side effect.
- **Folded Expression Inspector**: Evaluates constant arithmetic/comparison sub-expressions safely via AST folding.

## Tools / 工具列表

| Tool | Description / 说明 |
|------|--------------------|
| `detect_dead_branches` | Run DB001–DB005 checks across Python source and return line-level findings + score. |
| `detect_dead_batch` | Scan multiple `{path, source}` Python files and rank dead-code scores. |
| `find_unreachable_stmts` | Focus exclusively on statements unreachable after `return`/`raise`/`break`/`continue`. |
| `fold_constants` | Safely fold constant arithmetic, comparison, and boolean expressions in source. |
| `summarize_branch_health` | Compute rule breakdown, unreachable line count, and cleanup priority tier. |

## CLI Usage / 命令行用法

```bash
python -m src.py_dead_branch --list-tools
python -m src.py_dead_branch --tool detect_dead_branches --args '{"source": "def demo(val):\n    return val\n    val = 2\n"}'
```

## Python API Example / Python API 示例

```python
from src import PLUGIN_ID, handle_tool

code = """
def check(flag):
    if 1 == 2:
        return "never"
    if flag:
        return 1
    elif flag:
        return 2
    return 0
"""

res = handle_tool("detect_dead_branches", {"source": code})
assert res["ok"] is True
print(PLUGIN_ID, res["result"]["finding_count"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
