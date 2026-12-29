# Simplex Transport Opt / 运输问题最优调配求解器

Pure-Python classical operations-research transportation solver implementing Northwest-Corner, Least-Cost, and Vogel's Approximation Method (VAM) initial solutions plus MODI / stepping-stone optimality iterations with dual potentials `(u, v)`. Automatically balances unequal supply/demand with a dummy node.

纯 Python 经典运筹运输问题求解器，支持西北角法、最小元素法、Vogel 逼近法（VAM）生成初始可行方案，以及 MODI 位势检验与闭回路迭代优化至最优解（自动补齐虚源/虚汇平衡）。

## Features / 核心功能

- **Solve Optimal (`solve_transport`)**: Generate initial basic feasible solution (`northwest`, `least_cost`, or `vam`), then iterate MODI/stepping-stone pivots until all reduced costs are non-negative.
- **Compare Initial Methods (`compare_initializers`)**: Benchmark initial cost of Northwest-Corner, Least-Cost, and VAM against the optimal MODI cost.
- **Check Balance (`balance_problem`)**: Validate supply/demand arrays and report dummy source/destination padding when unbalanced.
- **Evaluate Plan (`evaluate_plan`)**: Score any user-supplied shipment matrix for feasibility, row/column deviations, and total shipping cost.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `solve_transport` | Solve optimal transportation plan via MODI | 用表上作业法/MODI 求解最优运输调配方案 |
| `compare_initializers` | Compare NW-corner, least-cost, and VAM vs optimal | 对比西北角/最小元素/VAM 初始解与最优解 |
| `balance_problem` | Check supply/demand balance and dummy padding | 检查产销平衡并生成虚源/虚汇补齐信息 |
| `evaluate_plan` | Validate feasibility and compute cost of a plan | 校验调运矩阵可行性并计算总运费 |

## CLI Usage / 命令行用法

```bash
python -m src.simplex_transport --list-tools
python -m src.simplex_transport --tool solve_transport --args '{"supply":[20,30,25],"demand":[15,25,35],"costs":[[8,6,10],[9,12,13],[14,9,16]]}'
```

## Python API Example / Python 调用示例

```python
from src.simplex_transport import handle_tool

res = handle_tool(
    "solve_transport",
    {"supply": [20, 30, 25], "demand": [15, 25, 35], "costs": [[8, 6, 10], [9, 12, 13], [14, 9, 16]]},
)
print(res["result"]["total_cost"])
```

## License / 许可证

MIT License. Copyright (c) 2026 SuperAI Open-Source Community.
