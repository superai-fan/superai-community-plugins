# Plugin Price Calculator / 插件定价与分成模拟器

Marketplace revenue-share, bundle pricing, tier margin, and creator-payout scenario simulator. Pure Python 3.12 standard library, zero network calls.

插件市场分成结算、套装定价、档位毛利与创作者收益模拟器，纯 Python 3.12 标准库实现，零网络请求。

## Features / 核心功能

- Simulate gross revenue, payment fees, platform share, creator net payout, and effective take rate.
- Evaluate standalone vs bundled pricing, discount %, blended margin, and break-even conversion lift.
- Project multi-tier creator payouts across seat/usage plans with annual-commit discounts.
- Sweep bundle discount rates to pick the optimal discount respecting target margin floors.
- Render structured Markdown pricing and payout scenario reports.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `simulate_revenue_share` | Calculate platform fee, processing fee, and creator payout. | 计算平台抽成、支付手续费与创作者净收益。 |
| `price_bundle_tiers` | Model standalone vs bundle price, margin, and break-even lift. | 对比单买与套装定价、毛利率与盈亏平衡转化提升。 |
| `project_creator_payouts` | Project payouts across seat/usage tiers and billing cycles. | 预测席位与用量多档位及年付折扣下的创作者分成。 |
| `optimize_bundle_discount` | Sweep bundle discounts to respect a minimum margin floor. | 扫描套装折扣率以在毛利底线下寻找最优方案。 |
| `render_pricing_report` | Render a Markdown marketplace pricing and payout report. | 输出 Markdown 格式的定价与分成模拟报告。 |

## CLI Usage / 命令行用法

```bash
python -m src.plugin_price_calc --list-tools
python -m src.plugin_price_calc --tool simulate_revenue_share --args '{"gross_revenue": 10000, "platform_fee_pct": 15, "payment_fee_pct": 2.9}'
```

## Python API / Python 调用示例

```python
from src.plugin_price_calc import handle_tool

res = handle_tool(
    "simulate_revenue_share",
    {"gross_revenue": 5000, "platform_fee_pct": 12.0, "payment_fee_pct": 2.9, "fixed_fee_per_tx": 0.3, "tx_count": 200},
)
print(res["ok"], res["result"]["creator_payout"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
