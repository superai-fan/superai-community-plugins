# Plugin Usage Meter & Billing / 插件用量计量与计费聚合器

Pure-Python 3.12 stdlib plugin metering aggregator, overage evaluator, exact `Decimal` invoice builder, and monthly spend forecaster.
纯 Python 3.12 标准库离线插件用量计量与计费插件，基于精确十进制运算生成超额明细、账单条目与月度费用预测。

- Homepage: <https://superai.fan/plugins/plugin-usage-meter>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Tenant & Plugin Rollup**: Aggregate raw invocation events (`calls`, `bytes_io`, `compute_ms`, `p95_ms`) across tenants and plugins.
  **租户与插件汇总**：多维度聚合调用次数、IO 字节、计算耗时与 p95 延迟。
- **Overage Detection**: Compare actual totals against `starter`, `growth`, or `enterprise` tier allowances to flag overages.
  **超额检测**：按套餐额度精准测算超额部分。
- **Exact Decimal Invoicing**: Calculate itemized invoice lines, subtotals, tax, and totals using `Decimal` arithmetic.
  **精确账单计算**：避免浮点误差，生成可审计明细账单与月度预测。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `rollup_usage_events` | Aggregate invocation events per tenant and per plugin. |
| `evaluate_tier_overages` | Compare usage totals against included tier quotas. |
| `calculate_invoice_lines` | Compute exact `Decimal` itemized invoice lines with tax. |
| `forecast_monthly_bill` | Extrapolate month-to-date usage to end-of-cycle spend. |
| `render_usage_invoice_md` | Render a Markdown invoice and overage summary. |

## CLI Usage / 命令行用法

```bash
python -m src.plugin_usage_meter --list-tools
python -m src.plugin_usage_meter --tool calculate_invoice_lines --args '{"tenant": "acme", "tier": "starter", "calls": 15000, "compute_units": 1200, "bytes_mb": 200}'
```

## Python API Example / Python 调用示例

```python
from src.plugin_usage_meter import handle_tool

out = handle_tool("calculate_invoice_lines", {"tenant": "acme", "tier": "starter", "calls": 15000, "compute_units": 500, "bytes_mb": 50})
print(out["ok"], out["result"]["total"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
