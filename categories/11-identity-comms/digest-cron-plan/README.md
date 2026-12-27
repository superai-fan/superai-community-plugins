# Digest Cron Planner / 全球摘要定时投递规划器

Offline global notification digest scheduler implemented in pure Python 3.12 stdlib (zero network calls).

纯 Python 3.12 标准库实现的离线全球通知摘要定时投递规划工具，零网络调用。

## Features / 核心特性

- **Timezone-aligned scheduling / 时区对齐排期**: Maps each user cohort's preferred local hour and frequency (`daily`/`weekly`) into UTC cron buckets.
- **Queue spike smoothing / 队列削峰平滑**: Redistributes overloaded UTC hours across adjacent allowed slots to reduce peak-to-average ratio.
- **Throughput bounds / 吞吐边界估算**: Calculates required messages-per-second, batch sizes, and worker counts from hourly peaks and SLA completion windows.
- **Alignment drift auditing / 时区偏差审计**: Checks how many users deviate from their target local delivery hour after smoothing.
- **Markdown schedule export / 调度计划导出**: Renders hourly load tables and smoothing metrics in Markdown.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `build_digest_schedule` | Map timezone cohorts to target UTC hourly digest buckets. | 将跨时区用户分群映射到目标 UTC 小时桶。 |
| `smooth_delivery_spikes` | Redistribute peak UTC buckets across a jitter window to cap load. | 在抖动窗口内平滑峰值小时桶以限制队列尖峰。 |
| `estimate_throughput_bounds` | Estimate msgs/sec, batch counts, and worker concurrency needed. | 估算所需每秒消息数、批次数与工作线程数。 |
| `audit_timezone_alignment` | Audit local-hour drift between target and scheduled UTC buckets. | 审计平滑后目标本地时间与实际投递小时的偏差。 |
| `render_schedule_markdown` | Export the hourly distribution and smoothing scorecard as Markdown. | 导出 Markdown 格式小时分布与削峰评分卡。 |

## CLI Usage / 命令行用法

```text
python src/digest_cron_plan.py --list-tools
python src/digest_cron_plan.py --tool build_digest_schedule --args '{"cohorts":[{"tz_offset":0,"users":1200,"local_hour":9}]}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

result = handle_tool(
    "build_digest_schedule",
    {"cohorts": [{"tz_offset": 0, "users": 1200, "local_hour": 9}]},
)
print(result["ok"], result["result"]["peak_users"])
```

## License / 开源协议

MIT License - Copyright (c) 2026 SuperAI Open-Source Community.
