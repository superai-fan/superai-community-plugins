# Annual Enterprise Seat True-Up Calculator (`saas-seat-trueup`)

Bilingual `Decimal`-exact enterprise SaaS billing engine for calculating quarterly and annual seat true-ups, comparing high-water-mark vs average-monthly vs period-end billing bases, applying volume rebates, and generating credit memos.

企业年付超额席位补差与阶梯核算器：使用 `Decimal` 高精度算术支持高水位线（HWM）、月均及期末席位三种结算口径，精确计算补差金额、批量返利与续约建议席位数。

## Tools / 工具列表

1. **`calculate_seat_trueup`** (`核算企业年付超额席位补差`): Computes billable overage seats, tiered charge, volume rebate, and net true-up invoice or credit memo under `high_water_mark`, `average_monthly`, or `ending_seats`.
2. **`compare_trueup_methods`** (`对比三种补差计费口径金额`): Runs `high_water_mark`, `average_monthly`, and `ending_seats` side by side showing spread between peak and average billing.
3. **`calculate_renewal_commit`** (`测算次年续约推荐承诺席位`): Suggests next-year committed seat count from historical peak/average usage with growth buffer and tiered discount savings.
4. **`reconcile_account_trueups`** (`批量汇总多客户补差对账单`): Totals true-up invoices and credit memos across a portfolio of enterprise accounts.

## CLI Usage / 命令行用法

```bash
python -m src.saas_seat_trueup --list-tools
python -m src.saas_seat_trueup --tool calculate_seat_trueup --args '{"committed_seats":100,"monthly_active_seats":[100,110,125,120],"annual_seat_price":"120.00"}'
```

## Testing / 测试

```bash
python -m pytest -q
```
