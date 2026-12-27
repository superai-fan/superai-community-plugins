# RFC 5545 ICS Compliance Linter / RFC 5545 ICS 日历合规校验器

Pure-Python 3.12 stdlib RFC 5545 `.ics` compliance auditor checking required properties, duplicate UIDs, `VTIMEZONE` references, 75-octet line folding, and attendee/RSVP hygiene.
纯 Python 3.12 标准库 RFC 5545 `.ics` 合规校验工具，覆盖必填属性、重复 UID、时区定义引用、75 字节行折叠及参会人 RSVP 审查。

- Homepage: <https://superai.fan/plugins/calendar-ics-lint>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **RFC 5545 Core Structure Audit**: Validates `VCALENDAR`, `VERSION:2.0`, `PRODID`, balanced blocks, required `VEVENT` props (`UID`, `DTSTAMP`, `DTSTART`, `SUMMARY`), and duplicate UID detection.
  **核心结构审计**：检查日历头、闭合块、必填属性与重复 UID（兼容 `RECURRENCE-ID` 覆盖）。
- **`VTIMEZONE` Reference Checks**: Finds undefined `TZID=` references and unused `VTIMEZONE` blocks.
  **时区引用校验**：识别缺失定义的 `TZID` 引用与闲置时区块。
- **75-Octet Line Folding & Formatter**: Flags physical lines exceeding RFC 5545's 75-octet cap and produces safely folded CRLF output.
  **75 字节行折叠校验与格式化**：检测超长行并按 UTF-8 字节安全折叠。
- **Attendee & RSVP Hygiene**: Validates `mailto:` syntax, `PARTSTAT` values, duplicate attendees, and missing organizer/RSVP hints.
  **参会人与 RSVP 规范检查**：检查邮箱格式、参与状态枚举与重复参会人。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `lint_ics_calendar` | Run full RFC 5545 compliance lint across an `.ics` payload. |
| `check_vtimezone_refs` | Cross-check `TZID=` parameter references against declared `VTIMEZONE` blocks. |
| `check_line_folding` | Report physical lines exceeding RFC 5545 75-octet limit. |
| `audit_attendee_hygiene` | Validate `ORGANIZER`/`ATTENDEE` `mailto:`, `PARTSTAT`, and duplicates. |
| `fold_ics_content` | Fold lines longer than 75 UTF-8 octets using CRLF + space. |

## CLI Usage / 命令行用法

```bash
python -m src.calendar_ics_lint --list-tools
python -m src.calendar_ics_lint --tool check_line_folding --args '{"content": "BEGIN:VCALENDAR\r\nVERSION:2.0\r\nEND:VCALENDAR\r\n"}'
```

## Python API Example / Python 调用示例

```python
from src.calendar_ics_lint import handle_tool

ics = "BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:-//Example//App//EN\r\nEND:VCALENDAR\r\n"
out = handle_tool("lint_ics_calendar", {"content": ics})
print(out["ok"], out["result"]["verdict"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
