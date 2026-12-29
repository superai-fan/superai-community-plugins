# Mid-Cycle Upgrade/Downgrade Proration (`sub-proration-eng`)

Bilingual `Decimal`-exact SaaS subscription proration engine for calculating second-level mid-cycle plan upgrades, downgrades, seat changes, unused-time credits, and multi-event period invoices.

计费周期中升降配按秒折算引擎：使用 `Decimal` 高精度定点算术避免浮点误差，精准计算周期内任意时刻的套餐切换、席位增减、未用时段抵扣与多事件汇总账单。

## Tools / 工具列表

1. **`calculate_plan_proration`** (`计算单次升降配按秒折算`): Computes exact unused credit on the old plan, prorated charge on the new plan, net due/credit balance, and invoice line items using ISO-8601 UTC timestamps.
2. **`calculate_seat_proration`** (`计算席位增减按秒折算`): Prorates mid-cycle seat additions or removals with exact remaining-fraction arithmetic and optional immediate-charge vs credit-memo mode.
3. **`simulate_multi_change_cycle`** (`汇总同周期多次变更账单`): Replays an ordered timeline of plan and seat changes across a billing cycle, emitting reconciled invoice lines and total cycle spend.
4. **`preview_proration_schedule`** (`预览未来切换日期的折算金额表`): Generates a day-by-day preview of net due/credit if a customer upgrades or downgrades on upcoming days in the current cycle.

## CLI Usage / 命令行用法

```bash
python -m src.sub_proration_eng --list-tools
python -m src.sub_proration_eng --tool calculate_plan_proration --args '{"period_start":"2026-01-01T00:00:00Z","period_end":"2026-02-01T00:00:00Z","change_at":"2026-01-16T12:00:00Z","old_plan_price":"100.00","new_plan_price":"250.00"}'
```

## Testing / 测试

```bash
python -m pytest -q
```
