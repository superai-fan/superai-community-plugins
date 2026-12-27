# Quarterly Credit Pool & Rollover Simulator (`budget-rollover`)

Bilingual FinOps budgeting simulator for managing multi-quarter AI and cloud credit pools: rollover carry-over caps, cross-team reallocation transfers, use-it-or-lose-it expiry alerts, and net utilization KPIs.

季度预算结转与部门额度调剂模拟器：支持多季度结转比例与上限模拟、富余部门向超支部门的自动调剂建议、临期作废风险预警与全年组合净利用率统计。

## Tools / 工具列表

1. **`simulate_quarterly_rollover`** (`模拟多季度预算结转与作废`): Runs quarter-by-quarter budget balances applying carry-over ratio and max-rollover caps, tracking carried, expired, and overspent dollars.
2. **`plan_cross_team_transfers`** (`生成跨部门额度调剂方案`): Matches teams projected under budget (donors) against teams projected over budget (recipients) using greedy transfer matching with safety reserves.
3. **`audit_expiry_alerts`** (`预警临期作废信用额度`): Evaluates remaining credit pools and days to quarter end, emitting severity alerts (`critical`, `warning`, `watch`, `ok`) and daily burn needed to avoid forfeiture.
4. **`compare_rollover_policies`** (`对比不同结转上限政策效果`): Compares candidate `(rollover_pct, max_carry_ratio)` policies over the same quarterly spend series to minimize expirations and overspends.

## CLI Usage / 命令行用法

```bash
python -m src.budget_rollover --list-tools
python -m src.budget_rollover --tool simulate_quarterly_rollover --args '{"quarters":[{"quarter":"Q1","allocation_usd":10000,"actual_spend_usd":8000},{"quarter":"Q2","allocation_usd":10000,"actual_spend_usd":11500}]}'
```

## Testing / 测试

```bash
python -m pytest -q
```
