# Meeting Agenda Opt / 周期会议合并优化器

Pure Python 3.12 stdlib recurring-meeting series consolidator. Detects topic and attendee overlap across recurring series, quantifies calendar fragmentation and short focus blocks, flags async-conversion candidates, and computes monthly attendee-hour savings.

纯 Python 3.12 标准库实现的周期性会议合并优化插件。检测例会议题与参会人重叠、评估日程碎片化程度、识别可转异步例会并计算月度参会工时节省。

## Features / 功能特性

- **Overlap Detection / 重叠度分析**: Computes Jaccard topic overlap and attendee overlap across recurring meeting series.
- **Calendar Fragmentation / 日程碎片化评估**: Measures focus-block interruptions, short gaps (< 45 min), and focus ratio over working hours.
- **Async Candidate Finder / 异步化候选识别**: Flags status-sync / FYI-only recurring meetings eligible for async written updates.
- **Consolidation & Savings / 合并方案与工时节省**: Clusters mergeable series and estimates monthly attendee-hours saved.
- **Optimization Report / 优化报告**: Renders Markdown recommendations or structured JSON plans.

## Tools / 工具列表

| Tool | Description / 说明 |
| --- | --- |
| `detect_series_overlap` | Find recurring series with high topic and attendee overlap / 识别议题与参会人重叠例会 |
| `measure_calendar_fragmentation` | Compute daily focus blocks and fragmentation index / 评估日程碎片化与专注时长 |
| `find_async_candidates` | Flag status-update series convertible to async threads / 识别可转异步的状态同步会议 |
| `plan_series_consolidation` | Propose merges/async conversions and monthly hours saved / 规划合并方案与工时节省 |
| `render_consolidation_report` | Output Markdown or JSON meeting-opt report / 输出 Markdown 或 JSON 报告 |

## CLI Usage / 命令行用法

```bash
python -m src.meeting_agenda_opt --list-tools
python -m src.meeting_agenda_opt --tool find_async_candidates --args '{"series":[{"name":"Weekly Status Sync","duration_min":30,"cadence_per_month":4,"attendees":["Alice","Bob","Carol"],"topics":["status","updates"]}]}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

out = handle_tool(
    "detect_series_overlap",
    {
        "series": [
            {"name": "API Sync", "attendees": ["Alice", "Bob"], "topics": ["api", "latency"]},
            {"name": "API Perf Review", "attendees": ["Alice", "Bob"], "topics": ["api", "latency"]},
        ]
    },
)
print(out["result"]["overlap_pairs"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
