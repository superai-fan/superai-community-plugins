# Multi-Model Cascade & Confidence Routing Lab (`llm-routing-econ`)

Bilingual FinOps lab evaluating LLM cascade routing economics (`tier_1 -> tier_2 -> tier_3`), explicitly capturing double-pay escalation overhead, router classifier fees, latency expectations, and quality-weighted break-even acceptance rates.

多模型级联路由与置信度省费测算器：面向多档位大模型级联链路，精确核算首跳命中放行率、失败升级导致的重复计费成本、路由分类器开销及端到端平均延迟。

## Tools / 工具列表

1. **`evaluate_cascade_cost`** (`测算多级级联路由总成本与延迟`): Computes expected cost per request, monthly spend vs all-flagship baseline, wasted double-pay escalation spend, and expected end-to-end latency.
2. **`find_min_acceptance_rate`** (`求解二阶级联盈亏平衡放行率`): Solves the minimum cheap-tier acceptance rate required for a 2-tier cascade to beat calling the flagship model directly.
3. **`sweep_confidence_thresholds`** (`扫描最优置信度放行阈值`): Evaluates candidate `(tier1_accept_pct, router_cost)` operating points reporting net savings, escalation overhead, and latency delta.
4. **`compare_routing_topologies`** (`横向对比直连旗舰、双级与三级级联`): Compares `all_flagship`, `two_tier_cascade`, and `three_tier_cascade` side by side on monthly bill, savings %, and latency.

## CLI Usage / 命令行用法

```bash
python -m src.llm_routing_econ --list-tools
python -m src.llm_routing_econ --tool evaluate_cascade_cost --args '{"monthly_requests":500000,"tiers":[{"name":"flash","cost_per_call_usd":0.002,"accept_rate_pct":65,"latency_ms":250},{"name":"flagship","cost_per_call_usd":0.03,"accept_rate_pct":100,"latency_ms":1400}]}'
```

## Testing / 测试

```bash
python -m pytest -q
```
