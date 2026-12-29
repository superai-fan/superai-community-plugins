# Usage-Based vs Seat-Based Pricing Modeler (`saas-usage-tiers`)

Bilingual pricing-strategy plugin that compares pure seat-based, pure usage-based, and base-plus-overage hybrid models across real customer cohorts, computing p25/p50/p90 bills, predictability ratios, and gross-margin impact.

按量计费与按席位混合定价对比建模器：帮助 SaaS 与 AI 产品团队在同一批客户席位/用量分布下对比纯席位、纯按量与混合定价的收入、可预测性及迁移冲击。

## Tools / 工具列表

1. **`compare_pricing_models`** (`横向对比三种定价模式`): Evaluates `seat`, `usage`, and `hybrid` models on a customer cohort, returning total MRR, gross margin, committed-revenue stability ratio, and per-model p25/p50/p90 bills.
2. **`analyze_customer_migration`** (`分析切换定价方案的客户涨跌冲击`): Compares each customer's current bill vs target pricing model, counting winners, losers, shock accounts (>25% increase), and net revenue delta.
3. **`optimize_hybrid_tier`** (`搜索最优保底加超额混合档位`): Sweeps candidate `(base_fee_usd, included_units, overage_per_unit)` tuples to maximize MRR or margin while keeping shock accounts below a cap.
4. **`usage_distribution_summary`** (`汇总客户用量与席位分位分布`): Computes p25/p50/p75/p90/p99, mean, coefficient of variation, and units-per-seat skew to indicate whether usage or seat pricing fits better.

## CLI Usage / 命令行用法

```bash
python -m src.saas_usage_tiers --list-tools
python -m src.saas_usage_tiers --tool compare_pricing_models --args '{"customers":[{"customer_id":"c1","seats":5,"usage_units":1200}]}'
```

## Testing / 测试

```bash
python -m pytest -q
```
