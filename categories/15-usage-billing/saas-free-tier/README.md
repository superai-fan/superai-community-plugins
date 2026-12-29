# Freemium Conversion & Free-Tier COGS Sim (`saas-free-tier`)

Bilingual monetization lab simulating freemium AI/SaaS unit economics: free-user compute COGS, paid conversion rates, abuse/whale share, quota caps, and break-even conversion thresholds.

免费版获客成本与付费转化平衡模拟器：量化免费用户直接算力成本、滥用者占比与付费转化率之间的关系，输出盈亏平衡转化率、隐性获客成本（Implied CAC）及限额调整方案。

## Tools / 工具列表

1. **`model_freemium_economics`** (`模拟免费版组合毛利与盈亏平衡`): Calculates free-tier COGS, abuse overhead, paid revenue & margin, net portfolio gross profit, implied CAC per paid user, and break-even conversion rate.
2. **`sweep_conversion_rates`** (`扫描不同付费转化率下的收益曲线`): Sweeps candidate conversion percentages to find profitable vs subsidy-burning regimes.
3. **`compare_free_quota_caps`** (`对比不同免费配额上限对利润的影响`): Evaluates how tightening or loosening monthly free-tier quotas shifts abuse cost, conversion probability, and net gross profit.
4. **`simulate_abuse_mitigation`** (`测算防滥用拦截节省成本`): Quantifies monthly COGS saved when rate limits or verification gates block automated free-tier abusers.

## CLI Usage / 命令行用法

```bash
python -m src.saas_free_tier --list-tools
python -m src.saas_free_tier --tool model_freemium_economics --args '{"monthly_active_free_users":50000,"free_cogs_per_user_usd":0.40,"conversion_rate_pct":3.5,"paid_arpu_usd":39.0}'
```

## Testing / 测试

```bash
python -m pytest -q
```
