# Monte Carlo Risk / 蒙特卡洛风险仿真引擎

Deterministic seeded pure-Python Monte Carlo simulation engine supporting normal, lognormal, triangular, PERT, uniform, and Poisson distributions, VaR/CVaR tail-risk estimation, percentile fan paths, tornado sensitivity ranking, and PERT project schedule simulation.

纯 Python 可复现蒙特卡洛风险仿真引擎，支持正态、对数正态、三角、PERT、均匀及泊松分布采样，计算 VaR/CVaR 尾部风险、多步分位扇形曲线、龙卷风敏感性排序与 PERT 工期概率预测。

## Features / 核心功能

- **Distribution Sampling (`sample_distribution`)**: Generate seeded draws and summary stats (mean, std, skewness, P5–P95 percentiles, histogram bins).
- **VaR / CVaR & Fan (`simulate_var_cvar`)**: Multi-horizon geometric/arithmetic return simulation producing VaR, CVaR (Expected Shortfall), loss probability, and P5/P25/P50/P75/P95 fan bands.
- **Tornado Sensitivity (`tornado_sensitivity`)**: One-way low/base/high swing analysis ranking risk drivers by output variance impact.
- **PERT Schedule (`project_pert_schedule`)**: Simulate 3-point `(optimistic, likely, pessimistic)` task durations, returning P50/P80/P90/P95 totals and optional deadline hit probability.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `sample_distribution` | Seeded sampling from normal/lognormal/triangular/PERT/Poisson | 多分布可复现随机采样与统计分布摘要 |
| `simulate_var_cvar` | Estimate VaR, CVaR, loss probability, and percentile fan | 计算 VaR/CVaR、亏损概率与分位扇形路径 |
| `tornado_sensitivity` | Rank factors by one-way low/high output swing | 单因素低/基准/高摆幅龙卷风敏感性排序 |
| `project_pert_schedule` | PERT 3-point schedule Monte Carlo simulation | 三点估算 PERT 工期蒙特卡洛仿真 |

## CLI Usage / 命令行用法

```bash
python -m src.monte_carlo_risk --list-tools
python -m src.monte_carlo_risk --tool simulate_var_cvar --args '{"initial_value":100000,"mu":0.08,"sigma":0.2,"steps":1,"trials":5000,"seed":42}'
```

## Python API Example / Python 调用示例

```python
from src.monte_carlo_risk import handle_tool

res = handle_tool(
    "project_pert_schedule",
    {"tasks": [{"name": "design", "low": 2, "mode": 4, "high": 9}, {"name": "build", "low": 5, "mode": 8, "high": 16}], "target": 15, "seed": 7},
)
print(res["result"]["p80"])
```

## License / 许可证

MIT License. Copyright (c) 2026 SuperAI Open-Source Community.
