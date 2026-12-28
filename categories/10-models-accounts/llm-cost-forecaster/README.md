# LLM Spend Forecaster / 大模型月度费用预测器

Pure-Python 3.12 stdlib scenario-based LLM FinOps forecaster modeling input/output/cache-read token mixes, traffic growth curves, multi-tier model routing, and monthly P50/P95 spend projections.
纯 Python 3.12 标准库大模型月度费用预测器，支持输入/输出/缓存读取占比建模、流量增长曲线、多层级路由成本对比及月度 P50/P95 支出预测。

- Homepage: <https://superai.fan/plugins/llm-cost-forecaster>
- License: MIT

## Features / 核心功能

- **Token-Mix & Cache Pricing**: Computes per-request and monthly spend across uncached input, cached-read input, cache writes, and output tokens.
  **Token 结构与缓存计价**：精细计算未缓存输入、缓存读取、缓存写入与输出 Token 费用。
- **Growth Curves & P50/P95 Bands**: Projects 1–36 months under linear, exponential, or logistic traffic growth with analytical variance multipliers for P50/P95 spend bounds.
  **增长曲线与 P50/P95 区间**：支持线性、指数与 S 型增长预测 1–36 个月成本及波动上界。
- **Multi-Tier Routing Mix**: Models blended spend when routing traffic across `fast`, `balanced`, and `flagship` tiers vs an all-flagship baseline.
  **多层级分流节省**：对比轻量/均衡/旗舰分层路由与全量旗舰基线的月度节省。
- **Budget Runway Check**: Finds the exact month where projected spend crosses a monthly budget cap.
  **预算触顶预警**：定位预测费用首次突破月度预算上限的月份。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `forecast_monthly_spend` | Project multi-month P50/P95 LLM spend across growth curves and token mixes. |
| `model_tier_routing_cost` | Compute blended unit/monthly cost and savings for a multi-tier routing split. |
| `compare_budget_scenarios` | Compare named workload scenarios side-by-side against a monthly cap. |
| `estimate_unit_economics` | Compute per-request, per-1k-requests, and gross-margin unit economics. |

## CLI Usage / 命令行用法

```bash
python -m src.llm_cost_forecaster --list-tools
python -m src.llm_cost_forecaster --tool forecast_monthly_spend --args '{"monthly_requests": 100000, "months": 6, "growth_mode": "compound", "monthly_growth_rate": 0.15}'
```

## Python API Example / Python 调用示例

```python
from src.llm_cost_forecaster import handle_tool

out = handle_tool("estimate_unit_economics", {"avg_input_tokens": 1500, "avg_output_tokens": 400, "cache_hit_ratio": 0.5, "revenue_per_request": 0.02})
print(out["ok"], out["result"]["gross_margin_pct"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
