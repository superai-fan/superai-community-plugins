# Headcount Growth & SaaS Spend Forecaster / 团队扩容与 SaaS 订阅支出预测器

`superai-seat-tier-forecast` is a pure Python stdlib MCP plugin for forecasting 12-to-24 month multi-tier SaaS license budgets across hiring curves, annual prepay discounts, step-tier cliffs, and scenario variance bands.

`superai-seat-tier-forecast` 是一个纯 Python 标准库实现的 MCP 插件，用于结合团队招聘曲线、年付折扣、分档阶梯跃升点及情景波动带预测 12–24 个月 SaaS 席位支出。

## Tools / 工具列表

1. **`forecast_seat_spend`** — Project month-by-month headcount, tier allocation, cliff upgrades, and total spend over 12–24 months.
   - 按月预测团队人数、各档位席位分布、阶梯跃升点与月度/累计总支出。
2. **`compare_prepay_vs_monthly`** — Compare monthly billing against annual prepay discounts accounting for unused ramp seats and attrition risk.
   - 对比按月付费与年付预缴折扣的总成本，量化扩容空置席位与人员流失风险。
3. **`detect_tier_cliffs`** — Identify upcoming seat counts where moving into the next discount band or enterprise tier changes per-seat unit cost or triggers a minimum-seat jump.
   - 识别即将触发的阶梯折扣或企业版最低席位跃升点。
4. **`build_variance_bands`** — Generate low, base, and high budget scenarios around hiring-rate and attrition uncertainty.
   - 输出基于招聘速度与流失率不确定性的低/中/高预算波动带。

## CLI Usage / 命令行用法

```bash
python -m src.seat_tier_forecast --list-tools

python -m src.seat_tier_forecast --tool compare_prepay_vs_monthly --args '{"initial_seats":40,"monthly_hires":4,"monthly_seat_price_usd":30,"annual_discount_pct":18}'
```

## Testing / 测试

```bash
python -m pytest -q
```

## Security & Privacy / 安全与隐私

- 100% Python 3.12 stdlib, zero external dependencies, zero network access.
- All forecasts run locally on caller-provided hiring and pricing parameters.
