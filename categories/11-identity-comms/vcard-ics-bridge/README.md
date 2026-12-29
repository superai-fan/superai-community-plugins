# vCard & iCalendar Bridge / vCard 与 iCalendar 通信桥

Pure-Python 3.12 stdlib offline parser, validator, RRULE expander, conflict detector, and CSV/JSON exporter for vCard (`.vcf`) and iCalendar (`.ics`) payloads.
纯 Python 3.12 标准库离线 vCard 与 iCalendar 解析、校验、重复规则展开、冲突检测与 CSV/JSON 导出工具。

- Homepage: <https://superai.fan/plugins/vcard-ics-bridge>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **vCard 3.0 / 4.0 Parsing & Validation**: Handles RFC line unfolding, escaped values, structured `N`/`ADR` fields, email checks, and E.164-style phone normalization (e.g. `+1-555-0100`).
  **vCard 3.0 / 4.0 解析与校验**：支持折行展开、转义反转、结构化字段解析、邮箱格式校验及号码规范化。
- **iCalendar `VEVENT` Parsing & `RRULE` Expansion**: Parses UTC/date/datetime/duration events and expands `DAILY`, `WEEKLY`, and `MONTHLY` recurrence rules with `INTERVAL`, `COUNT`, `UNTIL`, and `BYDAY`.
  **iCalendar 解析与重复展开**：支持日期/时间/时长事件解析，以及常见 `DAILY`/`WEEKLY`/`MONTHLY` 重复规则展开。
- **Meeting Conflict Detection**: Detects overlapping meetings, exact duplicates, and optional travel/buffer-gap violations with overlap duration minutes.
  **会议冲突检测**：识别重叠会议、完全重复事件以及缓冲时间不足的日程冲突。
- **Clean CSV & JSON Export**: Exports normalized contacts and expanded calendar events as RFC-4180 CSV or structured JSON with zero network calls.
  **CSV 与 JSON 导出**：零联网导出规范化的联系人列表与日历事件。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `parse_vcard` | Parse and validate VCF 3.0/4.0 contacts with normalized phone placeholders. |
| `parse_ics` | Parse ICS `VEVENT` entries and optionally expand `RRULE` recurrences. |
| `detect_conflicts` | Detect overlapping events and buffer violations across a calendar. |
| `export_contacts_csv` | Export parsed vCard contacts to RFC-4180 CSV format. |
| `export_events_csv` | Export parsed/expanded ICS events to RFC-4180 CSV format. |

## CLI Usage / 命令行用法

```bash
python -m src.vcard_ics_bridge --list-tools
python -m src.vcard_ics_bridge --tool parse_vcard --args '{"content": "BEGIN:VCARD\r\nVERSION:4.0\r\nFN:Alice Demo\r\nTEL:+1-555-0101\r\nEND:VCARD"}'
```

## Python API Example / Python 调用示例

```python
from src.vcard_ics_bridge import handle_tool

out = handle_tool("parse_vcard", {"content": "BEGIN:VCARD\nVERSION:4.0\nFN:Alice Demo\nEMAIL:alice@example.com\nEND:VCARD"})
print(out["ok"], out["result"]["count"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
