# Speculative Decoding Calculator / 投机解码加速比计算器

Offline analytical speculative-decoding performance model built with pure Python 3.12 stdlib and zero network calls.

基于纯 Python 3.12 标准库的离线投机解码性能解析建模插件，零网络依赖。

## Features / 核心功能

- Compute expected accepted tokens per verification step `E[T] = (1 - alpha^(gamma+1)) / (1 - alpha)` and net speedup vs autoregressive decoding.
- Sweep draft length `gamma` values to find the optimal lookahead depth under a fixed draft/target latency cost ratio `c`.
- Solve break-even acceptance rate `alpha` frontiers where speculative decoding outperforms standard target decoding.
- Compare candidate draft models on speedup, target calls saved, and memory/verification overhead trade-offs.

- 计算单步期望接受 Token 数与相对标准自回归解码的净加速比。
- 扫描不同草稿长度 `gamma`，在给定开销比 `c` 下寻找最优前瞻步长。
- 求解盈亏平衡接受率 `alpha` 边界，判断何时启用投机解码具有净收益。
- 横向对比多个候选草稿模型的加速比、目标模型调用节省率与额外开销。

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `calc_speedup` | Compute expected tokens/step, net speedup, and efficiency for `(alpha, gamma, cost_ratio)`. | 计算指定 `(alpha, gamma, cost_ratio)` 下的期望产出、加速比与效率。 |
| `sweep_gamma` | Sweep candidate `gamma` values and identify the optimal draft length. | 扫描候选草稿步长 `gamma` 并给出最优值与收益曲线。 |
| `find_breakeven_alpha` | Solve minimum acceptance rate `alpha` required for net speedup > target threshold. | 求解达到目标加速比所需的最小草稿接受率 `alpha`。 |
| `compare_draft_models` | Rank multiple draft-model candidates by net speedup and cost efficiency. | 按净加速比与开销效率对比并排序多个候选草稿模型。 |

## CLI Usage / 命令行用法

```bash
python -m src.speculative_dec --list-tools
python -m src.speculative_dec --tool calc_speedup --args '{"alpha": 0.75, "gamma": 4, "cost_ratio": 0.1}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

res = handle_tool("sweep_gamma", {"alpha": 0.8, "cost_ratio": 0.12, "max_gamma": 8})
assert res["ok"] is True
print(res["result"]["optimal_gamma"], res["result"]["best_speedup"])
```

## License / 许可证

MIT License. Copyright (c) 2026 SuperAI Open-Source Community.
