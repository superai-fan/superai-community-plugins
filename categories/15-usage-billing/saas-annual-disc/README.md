# Monthly vs Annual Prepay Cashflow Modeler (`saas-annual-disc`)

Bilingual SaaS monetization lab comparing monthly billing vs discounted annual prepay across churn-adjusted LTV, CAC payback months, NPV, and day-1 cashflow advantage.

月付与年付折扣现金流与留存测算器：综合月度/年度流失率、资金折现率与获客成本，精准测算年付折扣对首日现金流、LTV、回本周期及多客群组合收益的影响。

## Tools / 工具列表

1. **`compare_monthly_vs_annual`** (`对比月付与年付 LTV 及现金流`): Models expected gross margin LTV, CAC payback months, discounted NPV, and day-1 cash advantage for one customer profile.
2. **`sweep_annual_discounts`** (`搜索最优年付折扣比例`): Evaluates candidate discount percentages (e.g., 10%–35%) factoring in discount-driven annual uptake curves to find the LTV- or cash-maximizing rate.
3. **`project_cohort_cashflow`** (`推演 12 个月客群现金流曲线`): Projects cumulative monthly cash collected for a cohort split between monthly and annual-prepay subscribers.
4. **`analyze_segment_discounts`** (`分客群测算差异化年付折扣`): Computes optimal discount targets across SMB, Mid-Market, and Enterprise segments with blended portfolio KPIs.

## CLI Usage / 命令行用法

```bash
python -m src.saas_annual_disc --list-tools
python -m src.saas_annual_disc --tool compare_monthly_vs_annual --args '{"monthly_price_usd":100,"monthly_churn_pct":5,"annual_discount_pct":20,"annual_renewal_pct":78}'
```

## Testing / 测试

```bash
python -m pytest -q
```
