# SaaS MRR, NRR & Cohort Retention Modeler / SaaS 留存队列与净收入留存建模器

`superai-sub-churn-cohort` is a pure Python stdlib MCP plugin for SaaS subscription analytics: monthly cohort retention matrices, MRR movement waterfalls (new, expansion, contraction, churn), Net/Gross Revenue Retention (NRR/GRR), and LTV/CAC payback tables.

`superai-sub-churn-cohort` 是一个纯 Python 标准库实现的 MCP 插件，用于 SaaS 订阅分析：构建月度留存队列矩阵、MRR 变动瀑布（新增/增购/缩减/流失）、NRR/GRR 留存率及 LTV/CAC 回本周期表。

## Tools / 工具列表

1. **`compute_mrr_waterfall`** — Compute ending MRR, net new MRR, quick ratio, GRR, and NRR across a sequence of monthly movement records.
   - 计算各月新增、增购、缩减、流失与期末 MRR，输出 Quick Ratio、GRR 与 NRR。
2. **`build_cohort_retention`** — Build logo-retention and revenue-retention cohort matrices from `(cohort_month, active_month, account_id, mrr)` snapshots.
   - 基于账户月度快照构建客户留存率与收入留存率队列矩阵。
3. **`calculate_ltv_cac_table`** — Compute gross-margin-adjusted LTV, LTV:CAC ratio, and CAC payback months across customer segments or plan tiers.
   - 按客群或套餐档位计算考虑毛利率的 LTV、LTV:CAC 与回本月份。
4. **`forecast_mrr_runrate`** — Project 12–24 month MRR and ARR trajectory under target new-MRR growth, expansion, and churn assumptions.
   - 在目标新增、增购与流失假设下预测 12–24 个月 MRR/ARR 走势。

## CLI Usage / 命令行用法

```bash
python -m src.sub_churn_cohort --list-tools

python -m src.sub_churn_cohort --tool calculate_ltv_cac_table --args '{"segments":[{"name":"smb","arpu_usd":49,"gross_margin_pct":75,"monthly_churn_pct":4,"cac_usd":200}]}'
```

## Testing / 测试

```bash
python -m pytest -q
```

## Security & Privacy / 安全与隐私

- 100% Python 3.12 stdlib, zero external dependencies, zero network access.
- Executes locally on caller-provided subscription metrics.
