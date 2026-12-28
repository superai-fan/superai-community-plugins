# Python Static Performance Hotspot Linter / Python 性能热点反模式审计器

Pure-Python 3.12 stdlib AST static analyzer for Python loop, allocation, regex, and algorithmic performance anti-patterns.
纯 Python 3.12 标准库 AST 静态性能反模式审计插件，识别循环开销、重复编译与嵌套平方复杂度隐患。

- Homepage: <https://superai.fan/plugins/py-perf-hotspot>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Loop String Concatenation (`PF001`)**: Flags string `+=` accumulation inside `for`/`while` loops and suggests `"".join(parts)`.
  **循环字符串拼接**：识别循环内 `+=` 拼接并建议 `join`。
- **Repeated `re.compile()` / `json.loads()` (`PF002`)**: Detects expensive `re.compile(...)` calls executed repeatedly inside loops or functions instead of module-level constants.
  **重复编译检测**：提示将 `re.compile()` 提升至模块顶层复用。
- **Linear Membership in Loops (`PF003`)**: Flags `x in [...]` literal list scans inside loops where a `set`/`frozenset` offers O(1) lookup.
  **线性成员查找**：提示将循环内列表字面量改为集合 O(1) 查询。
- **Nested Loops & Comprehensions (`PF004`–`PF006`)**: Flags nested `for` loops (O(n^2) risk), `len(list(...))` / `list(dict.keys())` wasted allocations, and unnecessary `sorted(...)[0]` (suggesting `min`/`max`).
  **嵌套循环与冗余分配**：识别平方级嵌套循环、冗余 `list(...)` 包装与 `sorted(...)[0]`。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `audit_performance` | Run all static performance checks (`PF001`–`PF006`) on one Python source. |
| `audit_files` | Batch-audit multiple Python source files with aggregate grades. |
| `find_nested_loops` | List nested loop hotspots (`PF004`) with nesting depth estimates. |
| `find_loop_allocs` | Return loop-level string concat, regex compile, and list-scan findings. |
| `explain_rule` | Explain a rule code (`PF001`–`PF006`) or list all rules. |

## CLI Usage / 命令行用法

```bash
python -m src.py_perf_hotspot --list-tools
python -m src.py_perf_hotspot --tool audit_performance --args '{"source": "def f(xs):\n    return sorted(xs)[0]\n"}'
```

## Python API Example / Python 调用示例

```python
from src.py_perf_hotspot import handle_tool

out = handle_tool("audit_performance", {"source": "def build(xs):\n    s = ''\n    for x in xs:\n        s += x\n    return s\n"})
print(out["ok"], out["result"]["findings"][0]["code"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
