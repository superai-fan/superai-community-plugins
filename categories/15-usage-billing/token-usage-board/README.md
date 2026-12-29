# Token Usage Board / Token 用量看板引擎

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](https://github.com/superai-fan)

- **Plugin ID**: `superai-token-usage-board`
- **Category**: `用量与计费`
- **Execution Mode**: `local_bridge`
- **Compatibility**: `superai`, `mcp`, `SuperAI`
- **Homepage**: [https://superai.fan/plugins/token-usage-board](https://superai.fan/plugins/token-usage-board)

## Overview / 概述

**Token Usage Board** is a pure-Python 3.12 stdlib token consumption ledger and dashboard generator. It aggregates input, output, cached, and reasoning token usage across daily, weekly, model, and project dimensions, calculates trend metrics and spike anomalies, and renders self-contained Markdown and inline SVG bar charts.

**Token 用量看板引擎**是基于纯 Python 3.12 标准库的本地 Token 消耗台账与可视化看板工具，支持输入、输出、缓存与推理 Token 的按天/按周/按模型/按项目汇总、趋势分析、异常峰值检测，以及零外部依赖的 Markdown 与内联 SVG 柱状图渲染。

## Features / 核心功能

- Multi-dimensional rollups: daily, ISO weekly, model, and project totals.
- Cache-hit ratio, reasoning-token share, moving averages, and period-over-period deltas.
- Self-contained Markdown tables and escaped inline SVG horizontal/vertical bar charts.
- Configurable anomaly detection using median-ratio and z-score thresholds.

## MCP / SuperAI Tools

| Tool Name | Purpose |
|---|---|
| `rollup_usage` | Aggregate token ledger records into totals, dimensions, and trend stats. |
| `render_dashboard` | Render Markdown tables and a self-contained inline SVG bar chart. |
| `detect_usage_anomalies` | Identify daily usage spikes and dominant model/project drivers. |

## CLI Usage / 命令行用法

```bash
python src/token_usage_board.py --list-tools
python src/token_usage_board.py --tool rollup_usage --args '{"records":[{"date":"2026-01-01","model":"model-a","project":"core","input_tokens":1000,"output_tokens":300,"cached_tokens":200,"reasoning_tokens":50,"cost_usd":0.02}]}'
```

## Python API Example / Python 调用示例

```python
from src.token_usage_board import handle_tool

records = [
    {"date": "2026-01-01", "model": "model-a", "project": "app", "input_tokens": 1200, "output_tokens": 400, "cached_tokens": 300, "reasoning_tokens": 100, "cost_usd": 0.03},
    {"date": "2026-01-02", "model": "model-b", "project": "ops", "input_tokens": 2500, "output_tokens": 800, "cached_tokens": 500, "reasoning_tokens": 0, "cost_usd": 0.05},
]
res = handle_tool("render_dashboard", {"records": records, "group_by": "daily"})
print(res["result"]["markdown"])
```

## License / 许可证

Released under the MIT License. Maintained by the [SuperAI Open-Source Community](https://github.com/superai-fan) ([https://superai.fan](https://superai.fan)).
