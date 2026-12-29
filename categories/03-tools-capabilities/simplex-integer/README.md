# Simplex Integer ILP / 整数规划分支定界求解器

Pure-Python Branch-and-Bound integer linear programming (ILP) and 0-1 mixed-integer programming (MIP) solver powered by an embedded two-phase simplex LP relaxation engine.

纯 Python 整数线性规划（ILP）与 0-1 混合整数规划（MIP）分支定界求解器，内置两阶段单纯形 LP 松弛定界引擎，输出剪枝统计、最优间隙与约束验证。

## Features / 核心功能

- **Solve ILP/MIP (`solve_ilp`)**: Best-bound Branch-and-Bound supporting `maximize`/`minimize`, `<=`, `>=`, `=` constraints, arbitrary `int_vars` subset, and binary variables (`binary_vars`).
- **LP Relaxation Bound (`solve_relaxation`)**: Evaluate the root continuous LP relaxation objective, fractional variables, and integrality check.
- **Verify Solution (`verify_solution`)**: Validate any candidate assignment against constraints, integrality/binary domains, and objective value.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `solve_ilp` | Branch-and-bound ILP/0-1 MIP solver with pruning log | 分支定界求解整数/0-1 混合整数规划 |
| `solve_relaxation` | Compute continuous LP relaxation bound & fractional vars | 求解连续 LP 松弛上/下界与分数变量 |
| `verify_solution` | Verify candidate solution against constraints & domains | 验证候选解的约束可行性与整数性 |

## CLI Usage / 命令行用法

```bash
python -m src.simplex_integer --list-tools
python -m src.simplex_integer --tool solve_ilp --args '{"sense":"maximize","c":[5,4],"constraints":[{"a":[1,1],"op":"<=","b":5},{"a":[10,6],"op":"<=","b":45}],"int_vars":[0,1]}'
```

## Python API Example / Python 调用示例

```python
from src.simplex_integer import handle_tool

res = handle_tool(
    "solve_ilp",
    {"sense": "maximize", "c": [5, 4], "constraints": [{"a": [1, 1], "op": "<=", "b": 5}, {"a": [10, 6], "op": "<=", "b": 45}], "int_vars": [0, 1]},
)
print(res["result"]["objective"], res["result"]["x"])  # 23.0 [3, 2]
```

## License / 许可证

MIT License. Copyright (c) 2026 SuperAI Open-Source Community.
