# Channel Cost Optimizer / 全渠道消息成本与回退优化器

Offline omnichannel messaging cost and fallback-waterfall optimizer built with pure Python 3.12 stdlib (zero network calls).

纯 Python 3.12 标准库实现的离线全渠道消息成本与回退路由优化工具，零网络调用。

## Features / 核心特性

- **Exact unit-rate modeling / 精确单价建模**: Calculates total attempts, delivered counts, spend, and cost-per-delivered (CPA) across email, SMS, push, IM, and voice.
- **Waterfall optimization / 回退瀑布流优选**: Finds the lowest-cost failover chain that meets a target end-to-end delivery SLA.
- **Channel mix comparison / 渠道组合对比**: Ranks named routing policies side by side on spend, delivery rate, and residual failures.
- **Volume budget simulation / 放量预算模拟**: Projects spend across multiple monthly volume tiers with optional volume discounts.
- **Markdown report export / 成本报告导出**: Produces executive-ready routing cost summaries.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `calculate_channel_costs` | Simulate a fallback waterfall chain and compute spend and blended CPA. | 模拟回退瀑布流并计算总成本与混合送达单价。 |
| `optimize_fallback_waterfall` | Find the cheapest channel ordering meeting a minimum delivery SLA. | 搜索满足最低送达 SLA 的最省钱回退链路。 |
| `compare_channel_mixes` | Compare multiple named waterfall strategies on cost and delivery rate. | 横向对比多套回退策略的成本与送达率。 |
| `simulate_volume_budget` | Project monthly spend across volume tiers with volume-discount steps. | 按放量阶梯与折扣模拟月度消息预算。 |
| `render_cost_report_markdown` | Render a concise Markdown breakdown of waterfall steps and spend. | 导出简洁的 Markdown 瀑布流成本明细报告。 |

## CLI Usage / 命令行用法

```text
python src/channel_cost_calc.py --list-tools
python src/channel_cost_calc.py --tool calculate_channel_costs --args '{"volume":10000,"waterfall":["push","email","sms"]}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

result = handle_tool(
    "calculate_channel_costs",
    {"volume": 10000, "waterfall": ["push", "email", "sms"]},
)
print(result["ok"], result["result"]["total_cost"])
```

## License / 开源协议

MIT License - Copyright (c) 2026 SuperAI Open-Source Community.
