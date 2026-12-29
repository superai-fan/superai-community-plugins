# NRR, GRR & Cohort Expansion/Contraction Lab (`saas-net-dollar`)

Bilingual `Decimal`-exact SaaS revenue retention analyzer computing GRR, NRR, logo retention, expansion/contraction/churn bridges, SaaS Quick Ratio, and segment breakdowns.

净收入留存 NRR/GRR 与队列扩张分析器：使用 `Decimal` 高精度定点算术核算 SaaS 队列的 NRR、GRR、客户数留存率、增购与缩减桥接明细及速动比率。

## Tools / 工具列表

1. **`compute_retention_bridge`** (`计算 NRR/GRR 与 MRR 变动桥`): Takes account-level starting and ending MRR (plus optional new/reactivated MRR) to calculate exact GRR, NRR, logo churn, expansion, contraction, churn, and Quick Ratio.
2. **`analyze_segment_retention`** (`按客群或套餐分层核算 NRR/GRR`): Breaks down retention KPIs by `segment` or plan tier to expose hidden SMB churn masked by enterprise expansion.
3. **`project_nrr_compounding`** (`推演不同 NRR 下的队列复利走势`): Projects a cohort's ARR/MRR trajectory over N years given constant annual NRR and GRR benchmarks.
4. **`flag_contraction_accounts`** (`识别高额缩减与流失账户清单`): Ranks downgraded and churned accounts by MRR lost with percentage drop and recovery priority.

## CLI Usage / 命令行用法

```bash
python -m src.saas_net_dollar --list-tools
python -m src.saas_net_dollar --tool compute_retention_bridge --args '{"accounts":[{"account_id":"a1","start_mrr":"1000","end_mrr":"1200"},{"account_id":"a2","start_mrr":"500","end_mrr":"0"}]}'
```

## Testing / 测试

```bash
python -m pytest -q
```
