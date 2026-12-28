# Markov Chain Sim / 马尔可夫链仿真分析器

Pure-Python discrete-time Markov chain (DTMC) analyzer supporting stochastic matrix validation, power-iterated stationary distributions, n-step transitions, absorbing-chain fundamental matrices, and seeded trajectory simulation.

纯 Python 离散时间马尔可夫链分析工具，支持随机矩阵校验、幂迭代平稳分布、n 步状态转移、吸收链基本矩阵（命中概率与期望吸收步数）以及可复现轨迹仿真。

## Features / 核心功能

- **Validate Chain (`validate_chain`)**: Verify square row-stochastic transition matrix, detect absorbing states, self-loops, and classify reachable structure.
- **Stationary Distribution (`stationary_distribution`)**: Power-iterate state distribution until L1 convergence, reporting residual norm, iteration count, and mixing estimate.
- **N-Step Forecast (`n_step_transition`)**: Compute matrix power `P^n` and evolve an initial state distribution over `n` discrete steps.
- **Absorbing Analysis (`absorbing_analysis`)**: Partition canonical form `(Q, R)`, solve fundamental matrix `N = (I - Q)^-1`, expected steps to absorption, and absorption probabilities `B = N R`.
- **Simulate Trajectory (`simulate_trajectory`)**: Seeded deterministic random walk producing path states, empirical visit frequencies, and first-passage counts.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `validate_chain` | Validate row-stochastic matrix and classify states | 校验行随机矩阵并识别吸收态/连通性 |
| `stationary_distribution` | Compute stationary distribution via power iteration | 幂迭代求解平稳分布与收敛残差 |
| `n_step_transition` | Compute P^n and evolve initial distribution | 计算 n 步转移矩阵与状态分布演化 |
| `absorbing_analysis` | Solve fundamental matrix, hitting probs, expected steps | 计算吸收链基本矩阵、命中概率与期望步数 |
| `simulate_trajectory` | Run seeded Markov chain Monte Carlo walk | 执行可复现的马尔可夫链随机游走仿真 |

## CLI Usage / 命令行用法

```bash
python -m src.markov_chain_sim --list-tools
python -m src.markov_chain_sim --tool stationary_distribution --args '{"matrix": [[0.9,0.1],[0.5,0.5]], "states": ["sunny","rainy"]}'
```

## Python API Example / Python 调用示例

```python
from src.markov_chain_sim import handle_tool

res = handle_tool("stationary_distribution", {"matrix": [[0.9, 0.1], [0.5, 0.5]]})
print(res["result"]["stationary"])  # [0.833333, 0.166667]
```

## License / 许可证

MIT License. Copyright (c) 2026 SuperAI Open-Source Community.
