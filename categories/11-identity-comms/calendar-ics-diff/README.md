# Calendar ICS Snapshot Differ / ICS 日历快照差异对比器

Offline pure-stdlib RFC 5545 `.ics` calendar snapshot differ (zero network calls).

纯 Python 3.12 标准库实现的离线 RFC 5545 `.ics` 日历快照差异对比与变更日志生成工具，零网络调用。

## Features / 核心特性

- **Line-unfolding ICS parser / 折行解析**: Parses `VEVENT` components with `UID`, `SUMMARY`, `DTSTART`, `DTEND`, `LOCATION`, `STATUS`, `SEQUENCE`, and `ATTENDEE` lists.
- **Full change classification / 全维度差异分类**: Separates `added`, `removed`, `cancelled`, `rescheduled`, `updated`, and `unchanged` events keyed by `UID`.
- **Time-shift summary / 改期偏移统计**: Computes exact start-time shift minutes and duration deltas for rescheduled events.
- **Attendee churn tracking / 参会人变动分析**: Reports added and removed attendees per event and net invitation delta.
- **Markdown changelog export / 变更日志导出**: Emits concise release-style Markdown calendar changelogs.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `parse_ics_events` | Parse raw `.ics` text into structured `VEVENT` records keyed by `UID`. | 将 `.ics` 文本解析为按 `UID` 索引的日程事件。 |
| `diff_ics_calendars` | Compare two `.ics` snapshots for added, cancelled, moved, and updated events. | 对比两份 `.ics` 快照的新增、取消、改期与更新项。 |
| `summarize_time_shifts` | Compute exact start-time shifts and duration deltas in minutes. | 计算改期事件的开始时间偏移与时长变化（分钟）。 |
| `detect_attendee_churn` | Track added and removed attendees across matched event UIDs. | 统计同 UID 日程的参会人新增与退出变动。 |
| `render_diff_markdown` | Export a readable Markdown calendar changelog report. | 输出可读的 Markdown 日历变更日志报告。 |

## CLI Usage / 命令行用法

```text
python src/calendar_ics_diff.py --list-tools
python src/calendar_ics_diff.py --tool parse_ics_events --args '{"ics_text":"BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\nUID:e1\r\nSUMMARY:Sync\r\nDTSTART:20261228T090000Z\r\nDTEND:20261228T100000Z\r\nEND:VEVENT\r\nEND:VCALENDAR"}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

sample = "BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\nUID:e1\r\nSUMMARY:Sync\r\nDTSTART:20261228T090000Z\r\nDTEND:20261228T100000Z\r\nEND:VEVENT\r\nEND:VCALENDAR"
res = handle_tool("parse_ics_events", {"ics_text": sample})
print(res["ok"], res["result"]["event_count"])
```

## License / 开源协议

MIT License - Copyright (c) 2026 SuperAI Open-Source Community.
