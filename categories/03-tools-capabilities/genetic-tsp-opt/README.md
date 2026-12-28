# Genetic TSP & VRP Opt / 遗传算法 TSP 与路径优化器

Pure-Python Traveling Salesman Problem (TSP) and Capacitated Vehicle Routing Problem (CVRP) optimizer featuring nearest-neighbor construction, 2-opt improvement, simulated annealing, seeded Order-Crossover (OX) genetic algorithm, and Clarke-Wright savings VRP routing.

纯 Python 旅行商问题（TSP）与容量约束车辆路径（CVRP）优化工具，提供最近邻构造、2-opt 局部搜索、模拟退火、可复现顺序交叉遗传算法（GA）以及 Clarke-Wright 节约法路径规划。

## Features / 核心功能

- **Solve TSP (`solve_tsp`)**: Run `nearest_neighbor`, `two_opt`, `simulated_annealing`, or `genetic` (OX crossover + swap mutation + elitism + optional 2-opt polish) on `[x, y]` coordinates or full distance matrices.
- **Compare Solvers (`compare_solvers`)**: Benchmark all 4 heuristics on the same instance, returning length, improvement over nearest-neighbor, and best tour.
- **Evaluate Tour (`evaluate_tour`)**: Validate permutation completeness and compute per-leg distances plus total tour cost.
- **Capacitated VRP (`solve_vrp_savings`)**: Clarke-Wright savings heuristic respecting per-vehicle capacity limits from a designated depot node.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `solve_tsp` | Optimize TSP tour via NN, 2-opt, SA, or genetic algorithm | 使用 NN/2-opt/退火/遗传算法求解 TSP |
| `compare_solvers` | Benchmark all 4 TSP heuristics on the same instance | 对比四种 TSP 启发式算法的路径长度 |
| `evaluate_tour` | Validate tour permutation and compute leg distances | 校验回路合法性并计算各段距离 |
| `solve_vrp_savings` | Solve capacitated VRP via Clarke-Wright savings | 用 Clarke-Wright 节约法求解容量 VRP |

## CLI Usage / 命令行用法

```bash
python -m src.genetic_tsp_opt --list-tools
python -m src.genetic_tsp_opt --tool solve_tsp --args '{"points":[[0,0],[4,0],[4,3],[0,3]],"method":"two_opt"}'
```

## Python API Example / Python 调用示例

```python
from src.genetic_tsp_opt import handle_tool

res = handle_tool("solve_tsp", {"points": [[0, 0], [4, 0], [4, 3], [0, 3]], "method": "genetic", "seed": 7})
print(res["result"]["length"])  # 14.0
```

## License / 许可证

MIT License. Copyright (c) 2026 SuperAI Open-Source Community.
