# Paired Eval Significance Tester / 成对评测显著性检验器

Pure-Python 3.12 stdlib statistical significance toolkit for paired LLM benchmarks: exact McNemar test on binary pass/fail outcomes, paired t-test approximation with Cohen's d effect size, seeded bootstrap confidence intervals, and clear win/tie verdicts.
纯 Python 3.12 标准库成对评测显著性检验工具，支持二值通过/失败 McNemar 精确检验、配对 t 检验、Cohen's d 效应量、可复现 Bootstrap 置信区间与胜出结论。

- Homepage: <https://superai.fan/plugins/eval-pair-t-test>
- License: MIT

## Features / 核心功能

- **Exact McNemar Test**: Computes two-sided exact binomial p-value from discordant `(A pass / B fail)` vs `(A fail / B pass)` counts plus odds ratio.
  **McNemar 精确检验**：基于不一致对数量计算精确双侧 p 值与胜负优势比。
- **Paired t-Test & Cohen's d**: Evaluates mean score delta, paired standard error, t-statistic, normal-approximation two-sided p-value, and standardized effect size (`negligible`/`small`/`medium`/`large`).
  **配对 t 检验与效应量**：计算均分差、t 统计量、双侧 p 值与 Cohen's d 效应强度评级。
- **Seeded Bootstrap CI**: Produces reproducible percentile confidence intervals for `(B - A)` mean deltas.
  **可复现 Bootstrap 置信区间**：为配对均值差提供确定性置信区间估计。
- **Multi-Pair Leaderboard Check**: Runs paired significance checks across multiple model pairs with Bonferroni-adjusted alpha threshold.
  **多对模型多重检验校正**：支持 Bonferroni 校正的批量模型对比。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `paired_t_test` | Run paired t-test, Cohen's d, seeded bootstrap CI, and verdict on continuous score arrays. |
| `mcnemar_test` | Run exact two-sided McNemar test on paired binary pass/fail arrays. |
| `paired_bootstrap_ci` | Compute reproducible percentile bootstrap CI for paired score differences. |
| `compare_model_suite` | Compare a map of `{model: scores}` pairwise with Bonferroni-adjusted significance. |

## CLI Usage / 命令行用法

```bash
python -m src.eval_pair_t_test --list-tools
python -m src.eval_pair_t_test --tool mcnemar_test --args '{"pass_a": [1, 0, 1, 0, 0, 0], "pass_b": [1, 1, 1, 1, 1, 1]}'
```

## Python API Example / Python 调用示例

```python
from src.eval_pair_t_test import handle_tool

out = handle_tool("paired_t_test", {"scores_a": [0.5, 0.55, 0.6, 0.52, 0.58], "scores_b": [0.75, 0.8, 0.82, 0.78, 0.79]})
print(out["ok"], out["result"]["verdict"], out["result"]["cohens_d"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
