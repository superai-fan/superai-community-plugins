# Multi-Calendar Busy-Slot & Meeting Finder (`superai-ical-conflict-find`)

Pure Python 3.12 standard-library scheduling assistant for distributed teams. Parses multi-member schedules across timezone offsets, detects overlapping and back-to-back fatigue blocks, ranks ideal shared meeting slots, and renders clean RFC 5545 `.ics` VEVENT blocks.

基于 Python 3.12 纯标准库的跨时区多人日历冲突检测与会议选时器，支持重叠冲突分析、连轴会议疲劳预警、最佳共同空闲时段排序以及标准 RFC 5545 ICS 导出。

## MCP Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `detect_calendar_conflicts` | Detect overlapping meetings and back-to-back fatigue streaks per member | 检测每位成员的时间重叠冲突与连轴开会疲劳区间 |
| `find_meeting_slots` | Find and rank shared free slots respecting working hours and buffers | 结合工作时间窗口与缓冲间隙，筛选并排序共同会议时段 |
| `parse_ics_events` | Parse RFC 5545 ICS VEVENT blocks into normalized UTC event dicts | 将 RFC 5545 ICS 文本解析为标准化 UTC 日程对象 |
| `export_ics_invite` | Render a clean RFC 5545 VCALENDAR/VEVENT invite using RFC 2606 emails | 生成使用 RFC 2606 示例邮箱的标准 ICS 会议邀请文本 |

## CLI Usage / 命令行用法

```bash
python -m src.ical_conflict_find --list-tools

python -m src.ical_conflict_find --tool find_meeting_slots --args '{"day_start":"2026-06-25T08:00:00Z","day_end":"2026-06-25T18:00:00Z","duration_minutes":45,"calendars":{"alice":[{"start":"2026-06-25T09:00:00Z","end":"2026-06-25T10:00:00Z"}],"bob":[{"start":"2026-06-25T11:00:00Z","end":"2026-06-25T12:00:00Z"}]}}'
```

## License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
