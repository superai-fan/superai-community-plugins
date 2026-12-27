# LLM Agent Benchmark & Rubric Harness / 智能体评测基准与量表引擎

`superai-eval-bench-harness` is a pure-stdlib MCP plugin for offline LLM and agent evaluation, statistical ranking, agreement analysis, and regression diffing.

本插件为纯 Python 3.12 标准库实现的离线智能体评测引擎，提供多规则量表打分、无偏 pass@k 估计、成对排序、标注一致性及版本回归分析。

## Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `score_responses` | Scores candidate outputs against weighted exact, contains, regex, keyword ratio, length, numeric range, and JSON-schema rubrics. | 基于精确匹配、包含、正则、关键词覆盖、长度、数值范围与 JSON Schema 加权量表对输出打分。 |
| `estimate_pass_at_k` | Computes exact unbiased pass@k via combinatorics with Wilson confidence intervals and macro averages. | 使用组合数精确计算无偏 pass@k 指标、Wilson 置信区间与宏平均值。 |
| `rank_pairwise` | Ranks models from pairwise comparisons using both Elo and Bradley-Terry MM updates, with Condorcet cycle checks. | 基于成对胜负记录执行 Elo 与 Bradley-Terry（MM 迭代）排序，并检测 Condorcet 循环。 |
| `agreement_and_regression` | Computes Cohen's kappa with confusion matrix and diffs baseline vs candidate runs with McNemar test and release verdict. | 计算 Cohen's kappa 一致性与混淆矩阵，并对比基线/候选版本的回归情况及 McNemar 统计量。 |

## CLI Usage / 命令行用法

```bash
python -m src.eval_bench_harness --list-tools
python -m src.eval_bench_harness --tool estimate_pass_at_k --args '{"tasks":[{"id":"t1","n":10,"c":3}],"k_values":[1,3,5]}'
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
