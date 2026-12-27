# ICS Calendar Kit / iCalendar 日程工具包

`superai-ics-calendar-kit` is a pure-Python 3.12 standard-library toolkit for generating and parsing RFC 5545 iCalendar (`.ics`) feeds, expanding common `RRULE` recurrences, detecting overlapping event conflicts, and exporting timezone-aware agendas.

本插件基于纯 Python 3.12 标准库实现 RFC 5545 `.ics` 日程生成与解析、常用 `RRULE` 规则展开、时间重叠冲突检测及带时区的议程导出。

## Features / 核心特性

- **Generate ICS (`generate_ics`)**: Emits RFC 5545 formatted `.ics` text with line folding (75 octets), text escaping, and optional `RRULE`.
- **Parse ICS (`parse_ics`)**: Unfolds lines, unescapes values, and parses `VEVENT` entries into structured JSON objects.
- **Expand Agenda (`expand_agenda`)**: Expands `DAILY`, `WEEKLY` (with `BYDAY`), and `MONTHLY` recurrence rules inside a time window, detects overlapping conflicts, and exports a timezone-shifted agenda.

## CLI Usage / 命令行用法

```text
python -m src.ics_calendar_kit --list-tools
python -m src.ics_calendar_kit --tool generate_ics --args '{"events":[{"summary":"Standup","start":"2026-12-28T09:00:00Z","end":"2026-12-28T09:30:00Z"}]}'
```

## Links / 相关链接

- Homepage: <https://superai.fan>
- Repository: <https://github.com/superai-fan>
- License: MIT
