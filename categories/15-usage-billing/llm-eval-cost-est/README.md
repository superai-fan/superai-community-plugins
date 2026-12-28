# Offline Benchmark & Judge Run Cost Planner (`llm-eval-cost-est`)

Bilingual FinOps planner for estimating offline LLM evaluation budgets across N prompts, K candidate models, M `pass@k` samples, optional LLM-judge grading calls (including pairwise comparison sweeps), batch API discounts, and prompt caching.

大模型评测集与裁判调用成本预算器：面向离线基准评测与回归测试，核算多模型、多采样（pass@k）与裁判打分（含两两对比）的令牌与费用明细，并支持预算裁剪建议。

## Tools / 工具列表

1. **`estimate_eval_sweep_cost`** (`测算多模型多采样评测总成本`): Calculates per-model generation cost, judge grading cost (pointwise or pairwise), total tokens, and grand total with batch and cache discounts.
2. **`plan_budget_constrained_eval`** (`在固定预算内规划最优评测规模`): Given a hard USD ceiling, solves the largest feasible `(prompts, samples_per_prompt)` configuration keeping judge grading included.
3. **`compare_judge_strategies`** (`对比点对点与两两裁判打分成本`): Compares `pointwise`, `pairwise_vs_baseline`, and `round_robin_pairwise` judge costs showing exact call counts and dollar deltas.
4. **`annualize_ci_eval_budget`** (`估算 CI 回归评测月度与年度预算`): Projects recurring cost across daily smoke suites, PR checks, and nightly full sweeps.

## CLI Usage / 命令行用法

```bash
python -m src.llm_eval_cost_est --list-tools
python -m src.llm_eval_cost_est --tool estimate_eval_sweep_cost --args '{"prompt_count":200,"samples_per_prompt":3,"models":[{"model_id":"m1","input_per_1m":3.0,"output_per_1m":15.0}]}'
```

## Testing / 测试

```bash
python -m pytest -q
```
