# Knapsack DP Solver / 背包动态规划求解器

Pure-Python combinatorial optimization toolkit implementing 0/1, bounded, and unbounded knapsack DP, subset-sum with closest-target fallback, coin-change optimization, and fractional greedy knapsack with full solution reconstruction.

纯 Python 组合优化工具箱，实现 0/1 背包、有界/完全背包动态规划、子集和与最近可达值、零钱兑换最优解与方案计数，以及分数贪心背包与上界对比。

## Features / 核心功能

- **0/1 Knapsack (`solve_knapsack_01`)**: Classic exact DP maximizing value under integer capacity with chosen items, total weight, unused capacity, and value density.
- **Bounded & Unbounded Knapsack (`solve_knapsack_bounded`)**: Handles per-item quantity limits (via binary-split optimization) or unlimited repeats (`mode="unbounded"`).
- **Subset Sum (`solve_subset_sum`)**: Decides whether an exact subset sums to `target`, returning a witness subset or the closest reachable sum <= `target`.
- **Coin Change (`solve_coin_change`)**: Finds minimum coins and exact denomination counts to reach `amount`, plus optional total combination count.
- **Fractional Greedy (`solve_fractional_knapsack`)**: Continuous greedy relaxation returning exact optimal fractional allocation and optional integrality gap vs 0/1 DP.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `solve_knapsack_01` | Exact 0/1 knapsack DP with item reconstruction | 精确 0/1 背包动态规划与方案还原 |
| `solve_knapsack_bounded` | Bounded (binary-split) or unbounded knapsack DP | 有界（二进制拆分）与完全背包求解 |
| `solve_subset_sum` | Subset-sum decision, witness, and closest sum | 子集和判定、见证子集与最接近可达值 |
| `solve_coin_change` | Min-coin change reconstruction and combination count | 最少硬币找零还原与组合数统计 |
| `solve_fractional_knapsack` | Fractional greedy knapsack and 0/1 gap check | 分数贪心背包与 0/1 整数间隙对比 |

## CLI Usage / 命令行用法

```bash
python -m src.knapsack_dp_solver --list-tools
python -m src.knapsack_dp_solver --tool solve_knapsack_01 --args '{"capacity": 7, "items": [{"name":"a","weight":1,"value":1},{"name":"b","weight":3,"value":4},{"name":"c","weight":4,"value":5},{"name":"d","weight":5,"value":7}]}'
```

## Python API Example / Python 调用示例

```python
from src.knapsack_dp_solver import handle_tool

res = handle_tool("solve_coin_change", {"coins": [1, 5, 10, 25], "amount": 63})
print(res["result"]["min_coins"])  # 6
```

## License / 许可证

MIT License. Copyright (c) 2026 SuperAI Open-Source Community.
