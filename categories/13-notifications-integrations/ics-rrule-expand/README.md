# RFC 5545 RRULE Recurrence Expander Lab / RFC 5545 重复日程规则展开与冲突引擎

`superai-ics-rrule-expand` is a pure Python 3.12 stdlib MCP plugin that parses and expands RFC 5545 `RRULE` recurrence expressions (`FREQ`, `INTERVAL`, `BYDAY`, `BYMONTHDAY`, `COUNT`, `UNTIL`, and `EXDATE`) and detects scheduling overlaps across recurring series.

`superai-ics-rrule-expand` 是一个纯 Python 3.12 标准库、零外部依赖的 MCP 插件，用于解析并展开 RFC 5545 `RRULE` 重复日程规则及检测多系列重叠冲突。

## MCP Tools / 工具列表

| Tool | Description |
| --- | --- |
| `parse_rrule` | Parses and validates an RFC 5545 `RRULE` string into structured rule attributes. |
| `expand_rrule` | Expands an `RRULE` starting at `dtstart` with optional `EXDATE` exclusions and window clamping. |
| `detect_series_conflicts` | Expands two or more recurring event series over a window and flags overlapping occurrences. |
| `describe_rrule_bilingual` | Generates concise English and Chinese human-readable summaries for an `RRULE`. |

## CLI Usage / 命令行用法

```bash
python -m src.ics_rrule_expand --list-tools
python -m src.ics_rrule_expand --tool expand_rrule --args '{"dtstart":"2026-10-05T09:00:00Z","rrule":"FREQ=WEEKLY;INTERVAL=1;BYDAY=MO,WE,FR;COUNT=5"}'
```

## Zero-Trust Guarantee / 零信任声明

- 100% Python 3.12 standard library (`calendar`, `datetime`, `json`, `argparse`, `sys`, `typing`).
- Zero network calls, zero file writes, zero external dependencies.
