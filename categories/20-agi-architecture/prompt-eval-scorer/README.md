# Prompt Eval Scorer (`superai-prompt-eval-scorer`)

Pure-Python 3.12 standard-library offline prompt and output evaluation harness.

- **Homepage**: https://superai.fan
- **Repository**: https://github.com/superai-fan
- **License**: MIT (`Copyright (c) 2026 SuperAI Open-Source Community`)

## Features (English)

- Supports `exact`, `regex`, `json_schema`, `keywords`, `rubric`, `length`, and `toxicity` graders with per-grader weights.
- Runs A/B prompt variant comparison matrices and reports pass rates, mean scores, and winner selection.
- Computes unbiased `pass@k` estimates using exact combinatorics (`math.comb`) plus aggregate score percentiles.

## 功能特点（中文）

- 提供 `exact`、`regex`、`json_schema`、`keywords`、`rubric`、`length`、`toxicity` 等可加权离线评分器。
- 支持多版本提示词 A/B 对比矩阵运行，输出通过率、均分及最优版本结论。
- 使用组合数（`math.comb`）精确计算无偏 `pass@k` 指标与聚合分位统计。

## Tools

| Tool | Description |
| --- | --- |
| `evaluate_outputs` | Grade a batch of model outputs against configurable offline graders and return aggregate metrics. |
| `run_ab_matrix` | Evaluate multiple prompt variants over shared test cases and compare pass rates and scores. |
| `compute_pass_at_k` | Calculate unbiased pass@k across repeated sample results per task. |

## CLI Usage

```bash
python src/prompt_eval_scorer.py --list-tools
python src/prompt_eval_scorer.py --tool compute_pass_at_k --args '{"tasks": [{"n": 5, "c": 2}], "k_values": [1, 3]}'
```
