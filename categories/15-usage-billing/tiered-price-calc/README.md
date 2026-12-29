# SaaS Graduated, Volume & Hybrid Pricing Engine / 阶梯/打包/混合计费定价引擎

`superai-tiered-price-calc` is a pure Python stdlib MCP plugin using exact `Decimal` arithmetic for SaaS graduated, volume, stairstep/package, and hybrid base-plus-overage billing with proration, coupons, tax rounding, and tier migration previews.

`superai-tiered-price-calc` 是一个纯 Python 标准库实现的 MCP 插件，使用 `Decimal` 精确计算阶梯计费、总量折扣计费、分档打包价及基础费+超额混合计费，并支持按日折算、优惠券、税额舍入与套餐迁移对比。

## Tools / 工具列表

1. **`calculate_tiered_charge`** — Compute line-item totals across `graduated`, `volume`, `stairstep`, or `hybrid_overage` pricing models with exact band breakdown.
   - 计算累进阶梯、总量单价、固定分档打包及基础套餐+超额计费的逐档明细与总价。
2. **`build_invoice_total`** — Apply percentage or fixed coupon discounts, mid-cycle proration factor, and tax rate with half-up cent rounding.
   - 计算叠加优惠券、按日折算系数及税率后的完整账单金额（精确到分）。
3. **`calculate_proration`** — Compute unused credit on an old plan and prorated charge on a new plan for mid-cycle upgrades or downgrades.
   - 计算周期中套餐升级或降级时的旧套餐退还抵扣、新套餐应付金额及净差额。
4. **`preview_tier_migration`** — Compare a customer's monthly bill across multiple candidate pricing plans/models to show cheapest option and savings.
   - 对比同一用量在多个候选计费方案下的月度账单，识别最优方案与迁移差额。

## CLI Usage / 命令行用法

```bash
python -m src.tiered_price_calc --list-tools

python -m src.tiered_price_calc --tool calculate_tiered_charge --args '{"quantity":1200,"model":"graduated","tiers":[{"up_to":500,"unit_price":0.05},{"up_to":1000,"unit_price":0.04},{"up_to":null,"unit_price":0.02}]}'
```

## Testing / 测试

```bash
python -m pytest -q
```

## Security & Privacy / 安全与隐私

- 100% Python 3.12 stdlib, zero external dependencies, zero network access.
- All pricing math runs locally using exact `Decimal` arithmetic.
