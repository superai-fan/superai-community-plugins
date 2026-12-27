# BKT Skill Mastery Estimator / 贝叶斯知识追踪器

Pure-Python (stdlib only, zero network) Bayesian Knowledge Tracing (BKT) estimator modeling `P(L0)`, `P(T)`, `P(G)`, and `P(S)` for skill mastery tracking, practice forecasting, parameter fitting, and fit auditing.

纯 Python（仅标准库、零网络）贝叶斯知识追踪（BKT）模型工具，支持 `P(L0)/P(T)/P(G)/P(S)` 参数更新、达标练习次数预测、参数拟合、拟合评估与多技能看板。

## Features / 核心特性

- **Exact BKT Forward Posterior**: Computes step-by-step mastery probability `P(L_t)` and next-item correctness probability `P(C_{t+1})`.
- **Attempts-to-Mastery Forecast**: Uses seeded Monte Carlo trajectories to estimate median/p90 attempts needed to hit the mastery threshold.
- **Grid-Search MLE Fitting**: Estimates interpretable BKT parameters from multiple learner sequences while enforcing `P(G) + P(S) < 1`.
- **Goodness-of-Fit Metrics**: Evaluates log-loss, Brier score, and binary accuracy on held-out sequences.
- **Multi-Skill Dashboard**: Tracks mastery across many concepts simultaneously and prioritizes the weakest skills.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
|------|------------------|-----------|
| `update_mastery` | Trace posterior mastery over a response sequence | 计算作答序列的后验掌握度轨迹 |
| `forecast_mastery` | Forecast attempts needed to reach mastery threshold | 预测达成掌握阈值所需练习次数 |
| `fit_parameters` | Fit BKT params from labeled learner sequences | 基于作答日志拟合 BKT 参数 |
| `evaluate_fit` | Score log-loss, Brier score, and accuracy | 评估模型在测试序列上的拟合度 |
| `batch_skill_dashboard` | Summarize mastery across multiple skills | 输出多技能掌握度看板与排序 |

## CLI Usage / 命令行用法

```bash
python -m src.bkt_mastery_sim --list-tools
python -m src.bkt_mastery_sim --tool update_mastery --args '{"responses":[0,1,1,1],"p_init":0.2,"p_learn":0.15,"p_guess":0.2,"p_slip":0.1}'
```

## Python API / Python 调用示例

```python
from src import handle_tool

res = handle_tool("update_mastery", {
    "responses": [1, 0, 1, 1, 1],
    "p_init": 0.25,
    "p_learn": 0.2,
    "p_guess": 0.2,
    "p_slip": 0.1,
})
print(res["result"]["final_mastery"], res["result"]["is_mastered"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
