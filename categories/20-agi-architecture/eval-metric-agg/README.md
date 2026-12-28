# Multi-Benchmark Weighted Leaderboard Eng (`superai-eval-metric-agg`)

**English** | Pure Python 3.12 stdlib MCP plugin that aggregates heterogeneous model benchmarks (0–100 accuracy, F1, pass@1, Elo, lower-is-better latency) via min-max, z-score, or Borda-rank normalization with deterministic bootstrap confidence intervals and sensitivity checks.

**中文** | 纯 Python 3.12 标准库 MCP 插件，支持 Min-Max、Z-Score 与 Borda 排名归一化来聚合准确率、F1、Elo、延迟等异构评测指标，输出加权榜单、确定性自助法置信区间与权重敏感度分析。

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `aggregate_leaderboard` | Rank models across mixed metrics with chosen normalization / 按所选归一化方式聚合多基准加权榜单 |
| `normalize_metric_table` | Inspect normalized per-metric score matrix (0-100/z/rank) / 输出各基准归一化得分矩阵 |
| `bootstrap_rank_ci` | Estimate score CI and win-rate #1 probability via bootstrap / 通过自助法重采样估计综合分置信区间与夺冠概率 |
| `analyze_weight_sensitivity` | Check if #1 winner changes under +/- weight perturbations / 检测权重扰动下榜首模型是否发生反转 |

## CLI Usage / 命令行用法

```bash
python -m src.eval_metric_agg --list-tools
python -m src.eval_metric_agg --tool aggregate_leaderboard --args '{"models":[{"name":"m1","scores":{"acc":0.8,"elo":1200}},{"name":"m2","scores":{"acc":0.85,"elo":1150}}],"method":"minmax"}'
```
