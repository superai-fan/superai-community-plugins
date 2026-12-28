# Prompt Optimization Savings & Payback Lab (`llm-prompt-roi`)

Bilingual FinOps ROI lab for quantifying prompt-compression and context-trimming engineering investments, factoring in traffic growth, maintenance hours, and quality-regression retry buffers.

提示词优化省费与研发回本测算实验室：面向提示词瘦身、上下文裁剪与缓存优化项目，量化令牌降幅、研发投入、月度流量增长与质量回归缓冲，输出净收益、回本天数与优先排序。

## Tools / 工具列表

1. **`calculate_prompt_roi`** (`测算提示词优化 ROI 与回本天数`): Computes baseline vs optimized spend, engineering investment, quality-regression retry buffer, monthly net savings, payback days, and 12-month ROI / NPV.
2. **`project_monthly_cashflow`** (`推演月度现金流与累计回本曲线`): Generates a month-by-month cashflow schedule incorporating compounding traffic growth, ongoing maintenance cost, and break-even month.
3. **`sensitivity_matrix`** (`生成省费率与流量增长敏感性矩阵`): Sweeps token-reduction percentage vs traffic-growth rate combinations to visualize best-case, base-case, and worst-case payback horizons.
4. **`rank_optimization_backlog`** (`多项目优化需求按回本与 ROI 排序`): Evaluates a backlog of prompt-optimization initiatives and ranks them by payback speed, annualized net savings, and effort efficiency.

## CLI Usage / 命令行用法

```bash
python -m src.llm_prompt_roi --list-tools
python -m src.llm_prompt_roi --tool calculate_prompt_roi --args '{"monthly_requests":500000,"avg_input_tokens":1800,"avg_output_tokens":300,"input_price_per_1m":3.0,"output_price_per_1m":15.0,"input_reduction_pct":35,"engineering_hours":24,"hourly_rate_usd":120}'
```

## Testing / 测试

```bash
python -m pytest -q
```
