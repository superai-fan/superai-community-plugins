# Simplex Assign Opt / 二分匹配与指派优化器

Pure-Python combinatorial assignment and matching solver featuring Hungarian/Kuhn-Munkres optimal assignment (rectangular supported), Gale-Shapley deferred acceptance stable matching, stability auditing, and bottleneck min-max assignment.

纯 Python 组合指派与匹配求解器，支持匈牙利算法（兼容非方阵）、Gale-Shapley 延迟接受稳定匹配、阻塞对检测以及最小最大瓶颈指派。

## Features / 核心功能

- **Hungarian Assignment (`hungarian_assign`)**: O(n^3) exact Kuhn-Munkres solver for `minimize` cost or `maximize` profit on square or rectangular matrices.
- **Bottleneck Assignment (`bottleneck_assign`)**: Binary search over cost thresholds with Hopcroft-Karp-style augmenting DFS to minimize the maximum assigned edge cost.
- **Stable Matching (`stable_matching`)**: Gale-Shapley deferred acceptance algorithm returning proposer-optimal stable pairs and preference rank metrics.
- **Verify Stability (`verify_stability`)**: Audit any proposed matching against preference tables and list all blocking pairs if unstable.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `hungarian_assign` | Exact min-cost / max-profit bipartite assignment | 匈牙利算法求最小成本或最大收益指派 |
| `bottleneck_assign` | Minimize maximum edge weight in assignment | 求解最小最大瓶颈指派 |
| `stable_matching` | Run Gale-Shapley stable matching | 执行 Gale-Shapley 稳定匹配 |
| `verify_stability` | Check matching for blocking pairs | 校验匹配方案并找出所有阻塞对 |

## CLI Usage / 命令行用法

```bash
python -m src.simplex_assign_opt --list-tools
python -m src.simplex_assign_opt --tool hungarian_assign --args '{"matrix": [[9,2,7],[6,4,3],[5,8,1]], "objective": "minimize"}'
```

## Python API Example / Python 调用示例

```python
from src.simplex_assign_opt import handle_tool

res = handle_tool("hungarian_assign", {"matrix": [[9, 2, 7], [6, 4, 3], [5, 8, 1]]})
print(res["result"]["total_cost"])  # 9.0
```

## License / 许可证

MIT License. Copyright (c) 2026 SuperAI Open-Source Community.
