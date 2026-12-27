# Bayesian & Frequentist A/B Calculator / 贝叶斯与频率派 A/B 检验计算器

Pure-Python 3.12 stdlib deterministic Bayesian Beta-Binomial and frequentist z/chi-square experimentation calculator with zero Monte Carlo jitter and zero network calls.
纯 Python 3.12 标准库确定性贝叶斯 Beta-二项与频率派 Z/卡方 A/B 实验计算插件，基于正则不完全 Beta 与 Gamma 数值积分实现，零外部依赖、零随机抖动、零联网调用。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Bayesian Beta-Binomial A/B Test**: Computes exact posterior means, credible intervals, probability to beat control `P(B > A)`, and expected loss for shipping either variant via deterministic Simpson integration.
  **贝叶斯 Beta-二项检验**：输出胜率、可信区间与双边预期损失。
- **Chi-Square Contingency Test**: Evaluates 2×2 or R×C count tables returning χ², degrees of freedom, regularized-gamma p-value, and Cramér's V effect size.
  **卡方独立性检验**：支持多变体/多维度列联表并给出效应量。
- **Frequentist Two-Proportion Z-Test**: Reports conversion rates, absolute/relative lift, CI, p-value, and achieved statistical power.
  **频率派双比例 Z 检验**：同步输出实测功效与置信区间。
- **MDE & Power Curves**: Computes Minimum Detectable Effects across sample-size schedules to size experiments accurately.
  **MDE 与功效曲线**：规划不同流量规模下的最小可检测提升幅度。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `beta_binomial_ab` | Run deterministic Bayesian Beta-Binomial A/B test with P(B > A) and expected loss. |
| `chi_square_test` | Run Pearson chi-square test of independence on an R×C contingency table. |
| `frequentist_prop_ab` | Run two-proportion z-test returning p-value, CI, lift, and achieved power. |
| `mde_curve` | Compute Minimum Detectable Effect across sample sizes for experiment planning. |
| `posterior_summary` | Summarize a single Beta(alpha, beta) posterior with exact credible interval. |

## CLI Usage / 命令行用法

```bash
python -m src.bayes_ab_calc --list-tools
python -m src.bayes_ab_calc --tool beta_binomial_ab --args '{"control_conv": 50, "control_total": 1000, "treat_conv": 72, "treat_total": 1000}'
```

## Python API Example / Python 调用示例

```python
from src.bayes_ab_calc import handle_tool

out = handle_tool("beta_binomial_ab", {"control_conv": 120, "control_total": 2000, "treat_conv": 155, "treat_total": 2000})
print(out["ok"], out["result"]["prob_treatment_beats_control"], out["result"]["decision"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
