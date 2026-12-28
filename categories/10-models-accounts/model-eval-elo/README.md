# Model Elo Leaderboard Engine / 模型盲测 Elo 排行榜引擎

Pure-Python 3.12 stdlib calculator for pairwise blind-comparison LLM leaderboards: computes Elo ratings, Bradley-Terry maximum-likelihood ratings, win/loss/draw matrices, seeded bootstrap confidence intervals, and minimum sample size estimates.
纯 Python 3.12 标准库成对盲测排行榜引擎，支持 Elo 与 Bradley-Terry 评分、胜负平矩阵、可复现 Bootstrap 置信区间与区分模型所需的最小样本量估算。

- Homepage: <https://superai.fan/plugins/model-eval-elo>
- License: MIT

## Features / 核心功能

- **Online Elo & Order-Invariant Bradley-Terry**: Supports standard sequential Elo updates as well as iterative Bradley-Terry MLE fitting that eliminates match-order bias.
  **Elo 与顺序无关 Bradley-Terry**：同时提供在线 Elo 更新与消除顺序偏差的 Bradley-Terry 迭代极大似然拟合。
- **Seeded Bootstrap Confidence Intervals**: Estimates 95% (or custom) rating uncertainty intervals per model with deterministic seeds.
  **可复现 Bootstrap 置信区间**：为每个模型计算稳定的评分置信区间，方便判断排名是否显著分开。
- **Win/Loss/Draw Matrix**: Emits complete pairwise battle matrices and head-to-head win probabilities.
  **胜负平矩阵**：输出两两对战胜负平记录与预期胜率。
- **Sample-Size Planner**: Estimates minimum pairwise comparisons needed to detect a given win-rate edge or Elo delta at specified alpha and power.
  **最小样本量估算**：在给定显著性水平与功效下计算区分两模型所需的最小盲测次数。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `compute_leaderboard` | Fit Elo or Bradley-Terry ratings with optional bootstrap CIs and win/loss/draw matrix. |
| `head_to_head_matrix` | Build pairwise win/loss/draw counts and win rates from battle logs. |
| `predict_win_probability` | Predict expected win probability between two Elo ratings. |
| `estimate_sample_size` | Estimate minimum pairwise battles to separate two models at target alpha and power. |

## CLI Usage / 命令行用法

```bash
python -m src.model_eval_elo --list-tools
python -m src.model_eval_elo --tool predict_win_probability --args '{"rating_a": 1250, "rating_b": 1150}'
```

## Python API Example / Python 调用示例

```python
from src.model_eval_elo import handle_tool

matches = [{"a": "m1", "b": "m2", "winner": "a"}, {"a": "m1", "b": "m2", "winner": "a"}]
out = handle_tool("compute_leaderboard", {"matches": matches, "method": "bradley_terry", "bootstrap_samples": 100})
print(out["ok"], out["result"]["leaderboard"][0]["model"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
