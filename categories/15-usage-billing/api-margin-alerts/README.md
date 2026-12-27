# Per-Customer Gross Margin & Whale Monitor (`api-margin-alerts`)

Bilingual FinOps plugin for tracking tenant-level gross margin, detecting negative-margin accounts, auditing Pareto top-10% consumption concentration, and modeling pricing remediation plans.

单客毛利监控与高消耗大户预警器：面向多租户 AI 与 API 业务，核算每个客户的收入与算力/模型直接成本，自动识别负毛利账户、头部大户集中度风险并测算调价修复方案。

## Tools / 工具列表

1. **`evaluate_tenant_margins`** (`核算单客毛利并分级预警`): Computes per-tenant gross profit, gross margin percentage, COGS-to-revenue ratio, alert severity (`critical`, `warning`, `watch`, `healthy`), and portfolio summary KPIs.
2. **`detect_whale_concentration`** (`检测高消耗大户与帕累托集中度`): Computes top-10% / top-N share of revenue, COGS, and consumption volume, Lorenz-style Gini index, and concentration risk grade.
3. **`recommend_pricing_fixes`** (`生成负毛利修复与调价建议`): For underwater or thin-margin tenants, calculates the exact flat uplift, usage overage fee, or COGS reduction required to reach a target gross margin.
4. **`simulate_portfolio_repricing`** (`仿真组合调价与毛利改善效果`): Models a proposed price uplift or COGS efficiency improvement with configurable churn risk, comparing baseline vs projected gross profit.

## CLI Usage / 命令行用法

```bash
python -m src.api_margin_alerts --list-tools
python -m src.api_margin_alerts --tool evaluate_tenant_margins --args '{"tenants":[{"tenant_id":"acme","revenue_usd":1000,"ai_cogs_usd":650,"compute_cogs_usd":150}]}'
```

## Testing / 测试

```bash
python -m pytest -q
```
