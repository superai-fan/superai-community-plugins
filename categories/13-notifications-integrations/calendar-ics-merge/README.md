# Multi-Source ICS Feed Merger & Deduper (`superai-calendar-ics-merge`)

Pure Python 3.12 standard-library utility for combining multiple RFC 5545 `.ics` calendar feeds. Unfolds long lines, normalizes UTC and known TZID timestamps, deduplicates by `UID` keeping the newest `SEQUENCE`, expands simple `DAILY`/`WEEKLY` recurrences, and detects overlapping bookings.

基于 Python 3.12 纯标准库的多源 ICS 日历合并去重与冲突整理器，支持折行展开、UTC/TZID 时间归一化、按 UID 与修订序号去重、基础重复日程展开及重叠冲突检测。

## MCP Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `parse_ics_feed` | Parse an RFC 5545 ICS feed into normalized UTC event dictionaries | 将 RFC 5545 ICS 文本解析为标准化 UTC 事件对象 |
| `merge_ics_feeds` | Merge multiple ICS feeds, deduplicate by UID/SEQUENCE, and emit combined ICS | 合并多个 ICS 订阅源并按 UID/修订序号去重输出统一日历 |
| `detect_merged_overlaps` | Identify overlapping bookings across merged calendar events | 在合并后的日程列表中检测时间重叠与冲突分钟数 |
| `expand_simple_recurrences` | Expand simple `DAILY`/`WEEKLY` RRULE entries into bounded UTC instances | 将基础 `DAILY`/`WEEKLY` 重复规则展开为有界 UTC 日程实例 |

## CLI Usage / 命令行用法

```bash
python -m src.calendar_ics_merge --list-tools

python -m src.calendar_ics_merge --tool merge_ics_feeds --args '{"calendar_name":"Unified","feeds":[]}'
```

## License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
