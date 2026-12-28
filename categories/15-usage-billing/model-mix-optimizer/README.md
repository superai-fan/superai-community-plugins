# Multi-Model Portfolio Cost-Quality Solver / 多模型组合配比成本质量求解器

`superai-model-mix-optimizer` is a pure Python stdlib MCP plugin for solving constrained multi-task, multi-model routing portfolios that maximize weighted quality within strict monthly USD and p95 latency caps.

`superai-model-mix-optimizer` 是一个纯 Python 标准库实现的 MCP 插件，用于在月度预算与 P95 延迟约束下优化多任务-多模型组合配比，实现加权质量最大化。

## Tools / 工具列表

1. **`solve_model_portfolio`** — Assign each task class to a model maximizing weighted quality under `monthly_budget_usd` and per-task `max_p95_ms` using greedy marginal-gain optimization.
   - 在月预算与延迟约束下，通过边际收益贪心求解最大化加权质量的组合配比。
2. **`evaluate_portfolio`** — Compute total monthly spend, blended p95 latency, weighted quality score, and per-task breakdowns for an explicit assignment map.
   - 评估给定任务-模型分配表的总成本、延迟与加权质量指标。
3. **`sweep_budget_quality_curve`** — Sweep monthly budget targets to produce the attainable quality-vs-spend frontier curve.
   - 扫描不同月预算档位，输出可达质量与支出前沿曲线。
4. **`recommend_model_downgrades`** — Identify task classes where downgrading one tier saves the most USD per quality point lost.
   - 识别单位质量损失换取最大省费金额的优先降级任务。

## CLI Usage / 命令行用法

```bash
python -m src.model_mix_optimizer --list-tools

python -m src.model_mix_optimizer --tool solve_model_portfolio --args '{"tasks":[{"id":"t1","monthly_requests":10000,"avg_input_tokens":500,"avg_output_tokens":200,"weight":1.0}],"models":[{"name":"mini","input_per_1m":0.3,"output_per_1m":1.2,"quality":0.8,"p95_ms":300},{"name":"pro","input_per_1m":3.0,"output_per_1m":12.0,"quality":0.95,"p95_ms":900}],"monthly_budget_usd":50}'
```

## Testing / 测试

```bash
python -m pytest -q
```

## Security & Privacy / 安全与隐私

- 100% Python 3.12 stdlib, zero external dependencies, zero network access.
- Executes locally on caller-provided task and model catalogs.
