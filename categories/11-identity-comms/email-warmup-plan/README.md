# Email Warmup Ramp Planner / 多ISP邮件预热爬坡规划器

Offline multi-ISP and domain sender warm-up ramp planner built with pure Python 3.12 stdlib (zero network calls).

纯 Python 3.12 标准库实现的离线多 ISP 与域名发件预热爬坡规划工具，零网络调用。

## Features / 核心特性

- **Per-ISP daily ramp curves / 分ISP每日放量曲线**: Builds controlled exponential daily volume schedules with conservative, balanced, and aggressive profiles capped at each ISP's target daily volume.
- **Safety checkpoint gates / 安全门禁检查**: Evaluates actual daily bounce, complaint, and open rates against ceilings, issuing `advance`, `hold`, `step_back`, or `pause` verdicts.
- **Cross-ISP comparison / 多ISP对比**: Compares completion days and cumulative warm-up volumes across ISP profiles.
- **Completion day estimator / 达标天数测算**: Computes exact day index when each ISP reaches target daily throughput.
- **Markdown schedule export / 排期报告导出**: Produces clean daily warm-up calendars in Markdown.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `build_warmup_schedule` | Generate a daily volume ramp schedule for an ISP/domain target. | 为指定 ISP/域名目标量生成每日预热放量计划。 |
| `evaluate_warmup_checkpoint` | Check daily bounce, complaint, and open rates for ramp gating. | 检查当日退信、投诉与打开率并给出推进/熔断决策。 |
| `compare_isp_ramps` | Compare warm-up completion schedules across multiple ISP targets. | 横向对比多个 ISP 的预热达标周期与累计发送量。 |
| `estimate_completion_day` | Calculate days needed to reach full daily send volume safely. | 计算安全达到目标日发量所需的预热天数。 |
| `render_warmup_markdown` | Render a concise Markdown daily warm-up ramp schedule. | 导出简洁的 Markdown 每日预热放量计划表。 |

## CLI Usage / 命令行用法

```text
python src/email_warmup_plan.py --list-tools
python src/email_warmup_plan.py --tool build_warmup_schedule --args '{"target_daily":10000,"start_daily":100,"profile":"balanced"}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

res = handle_tool("build_warmup_schedule", {"target_daily": 10000, "start_daily": 100, "profile": "balanced"})
print(res["ok"], res["result"]["days_to_target"])
```

## License / 开源协议

MIT License - Copyright (c) 2026 SuperAI Open-Source Community.
