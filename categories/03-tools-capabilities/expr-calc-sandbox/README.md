# Safe AST Expression Calculator / 安全 AST 表达式计算沙盒

Pure-Python 3.12 stdlib expression calculator built strictly on `ast.parse(..., mode="eval")` node walking with allowlisted operators and functions, zero dynamic code execution, and zero network calls.
纯 Python 3.12 标准库安全表达式计算沙盒，仅允许白名单 AST 节点、运算符与数学函数，彻底杜绝任意代码执行与资源滥用。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Strict AST Allowlist**: Supports arithmetic (`+`, `-`, `*`, `/`, `//`, `%`, `**`), comparisons, chained comparisons, boolean logic (`and`, `or`, `not`), and ternary expressions (`a if cond else b`).
  **严格 AST 白名单**：支持算术、比较、链式比较、布尔逻辑与三元条件表达式。
- **Resource Guards**: Caps AST node count, exponent magnitude, and nesting depth to prevent CPU/memory spikes.
  **资源安全限制**：限制节点数量、幂指数上限与递归深度。
- **Math Functions & Variables**: Built-in `abs`, `round`, `min`, `max`, `sum`, `sqrt`, `sin`, `cos`, `tan`, `log`, `log10`, `exp`, `floor`, `ceil`, `clamp`, `pow`, constants `pi`, `e`, `tau`, plus caller-supplied variable bindings.
  **数学函数与变量绑定**：支持常用数学函数、常量与批量计算。
- **Inspection & Batch Runs**: Extracts referenced variable/function names, pinpoints syntax errors with column carets, and runs multiple expressions sequentially with shared variables.
  **静态检查与批量计算**：提取依赖变量、定位语法错误并支持批处理计算。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `compute_expression` | Safely compute a math or boolean expression with optional variables and precision rounding. |
| `batch_compute` | Compute an ordered list of named expressions sharing variables sequentially. |
| `inspect_expression` | Validate syntax and extract referenced variables, functions, and AST node count. |
| `check_condition` | Compute a boolean predicate across a list of record objects and return matching indices. |
| `list_functions` | List all allowlisted math functions and constants. |

## CLI Usage / 命令行用法

```bash
python -m src.expr_calc_sandbox --list-tools
python -m src.expr_calc_sandbox --tool compute_expression --args '{"expression": "sqrt(a**2 + b**2)", "variables": {"a": 3, "b": 4}}'
```

## Python API Example / Python 调用示例

```python
from src.expr_calc_sandbox import handle_tool

out = handle_tool("compute_expression", {"expression": "round(pi * r ** 2, 2)", "variables": {"r": 5}})
print(out["ok"], out["result"]["value"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
