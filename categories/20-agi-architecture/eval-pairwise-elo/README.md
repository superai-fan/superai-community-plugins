# Pairwise Arena Elo & Bradley-Terry Lab (`superai-eval-pairwise-elo`)

**English** | Pure Python 3.12 stdlib MCP plugin that ranks models from pairwise blind-arena comparisons using online Elo updates, iterative Bradley-Terry MLE ratings, seeded bootstrap confidence intervals, and upset match logging.

**中文** | 纯 Python 3.12 标准库 MCP 插件，基于模型两两对战结果计算在线 Elo 评分、迭代 Bradley-Terry 极大似然排位、确定性自助法置信区间并检测爆冷对局。

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `compute_online_elo` | Replay matches sequentially updating Elo ratings and K-factor / 顺序回放对局计算在线 Elo 评分 |
| `fit_bradley_terry` | Fit order-independent Bradley-Terry ratings centered at 1200 / 拟合与对局顺序无关的 Bradley-Terry 排位 |
| `bootstrap_bt_ci` | Estimate Bradley-Terry 95% confidence bands via bootstrap / 通过自助法重采样估计 Bradley-Terry 置信区间 |
| `detect_match_upsets` | Flag surprising defeats where expected win prob was high / 检测高胜率方意外落败的爆冷对局 |

## CLI Usage / 命令行用法

```bash
python -m src.eval_pairwise_elo --list-tools
python -m src.eval_pairwise_elo --tool fit_bradley_terry --args '{"matches":[{"model_a":"m1","model_b":"m2","winner":"a"}]}'
```
