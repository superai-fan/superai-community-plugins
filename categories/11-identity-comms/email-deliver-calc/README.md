# Email Warm-Up & Ramp Planner / 邮件预热与送达规划器

Pure-Python 3.12 stdlib planner for email domain and sender-pool warm-up ramps, hourly pacing curves, reputation safety ceilings, and pause triggers.
纯 Python 3.12 标准库邮件域名与发信池预热爬坡计划、小时 pacing 分配、信誉红线监控与自动暂停建议工具。

- Homepage: <https://superai.fan/plugins/email-deliver-calc>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Warm-Up Ramp Schedules**: Computes daily caps, hourly pacing, cumulative volume, and full-volume readiness day using safe multiplicative growth curves.
  **预热爬坡计划**：生成每日上限、每小时节奏、累计发信量与满量达标天数。
- **Safety Ceiling Evaluation**: Evaluates observed bounce, complaint, deferral, and open metrics to emit `proceed`, `hold`, or `pause` decisions.
  **安全红线评估**：依据退信率、投诉率与延迟信号输出放量、保持或暂停建议。
- **Hourly Pacing Curves**: Distributes daily quotas evenly or with a business-hour bell curve and calculates per-minute send limits.
  **小时节奏分配**：支持均匀与工作峰谷两种曲线并给出每分钟限速。
- **Profile Comparison & Markdown Export**: Compares conservative, standard, and aggressive readiness horizons and renders shareable schedule tables.
  **多方案对比与表格导出**：对比保守/标准/激进策略达标天数并输出 Markdown 预热计划。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `generate_warmup_schedule` | Generate a daily/hourly sender warm-up ramp schedule up to target volume. |
| `evaluate_warmup_health` | Evaluate observed bounce/complaint/open stats and emit proceed/hold/pause triggers. |
| `compute_hourly_pacing` | Split a daily email quota across active hours (`even` or `business_bell`). |
| `estimate_readiness_day` | Compare readiness days across conservative, standard, and aggressive multipliers. |
| `render_warmup_markdown` | Render a Markdown warm-up ramp schedule table. |

## CLI Usage / 命令行用法

```bash
python -m src.email_deliver_calc --list-tools
python -m src.email_deliver_calc --tool estimate_readiness_day --args '{"target_daily_volume": 10000, "start_volume": 50}'
```

## Python API Example / Python 调用示例

```python
from src.email_deliver_calc import handle_tool

out = handle_tool("generate_warmup_schedule", {"target_daily_volume": 5000, "start_volume": 50, "multiplier": 1.5})
print(out["ok"], out["result"]["readiness_day"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
