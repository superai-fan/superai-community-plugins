# Paired Bootstrap & Permutation Eval Lab (`superai-eval-bootstrap-ci`)

**English** | Pure Python 3.12 stdlib MCP plugin for rigorous paired model comparisons: deterministic seeded bootstrap confidence intervals, paired sign-flip permutation p-values, paired Cohen's d effect sizes, and win/tie/loss summaries.

**中文** | 纯 Python 3.12 标准库 MCP 插件，用于严谨的成对模型评测对比：确定性自助法置信区间、符号翻转置换检验 p 值、配对 Cohen's d 效应量与胜平负汇总。

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `paired_bootstrap_ci` | Estimate mean delta and 95% bootstrap CI between A and B / 估计模型 A/B 均值差与自助法置信区间 |
| `permutation_significance` | Run paired sign-flip permutation test returning exact-like p-value / 运行符号置换检验计算双尾/单尾 p 值 |
| `compute_effect_size` | Compute paired Cohen's d and win/tie/loss breakdown / 计算配对 Cohen's d 效应量与胜平负占比 |
| `compare_score_vectors` | Full paired statistical report (CI, p-value, effect, verdict) / 输出成对统计完整结论报告 |

## CLI Usage / 命令行用法

```bash
python -m src.eval_bootstrap_ci --list-tools
python -m src.eval_bootstrap_ci --tool compare_score_vectors --args '{"scores_a":[0.5,0.6,0.4,0.5],"scores_b":[0.8,0.9,0.7,0.8]}'
```
