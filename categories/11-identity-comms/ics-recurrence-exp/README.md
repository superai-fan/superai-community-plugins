# RFC 5545 RRULE Expander / RFC 5545 重复规则展开器

Pure-Python 3.12 stdlib parser, validator, bilingual describer, and DST-aware expander for RFC 5545 `RRULE` recurrence specifications.
纯 Python 3.12 标准库 RFC 5545 `RRULE` 重复规则解析、合法性校验、双语描述与夏令时感知展开工具。

- Homepage: <https://superai.fan/plugins/ics-recurrence-exp>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Full Core Rule Parsing & Validation**: Validates `FREQ`, `INTERVAL`, `COUNT`/`UNTIL` mutual exclusion, `BYDAY` (including ordinals like `2TU`, `-1FR`), `BYMONTHDAY`, and `BYMONTH`; flags unbounded infinite rules.
  **规则解析与校验**：校验频率、间隔、`COUNT`/`UNTIL` 互斥、序数星期与日期范围，识别无界无限规则。
- **DST-Aware Expansion with `EXDATE`**: Preserves local wall-clock time across `zoneinfo` DST transitions while excluding `EXDATE` timestamps.
  **夏令时展开与例外排除**：在时区夏令时切换下保持本地挂钟时间并排除指定 `EXDATE`。
- **Bilingual Human Descriptions**: Converts cryptic `RRULE` strings into clear EN/ZH summaries.
  **双语可读描述**：将 `RRULE` 规则转换为清晰的中英文自然语言摘要。
- **Orphan `EXDATE` Detection**: Reports which exclusions suppressed an occurrence vs unmatched dates.
  **无效例外检测**：区分命中的排除日期与未匹配任何日程的孤立 `EXDATE`。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `parse_rrule` | Parse an RFC 5545 `RRULE` string into structured JSON fields. |
| `validate_rrule` | Validate RFC 5545 syntax, parameter bounds, and unboundedness warnings. |
| `expand_rrule` | Expand `DAILY`/`WEEKLY`/`MONTHLY`/`YEARLY` rules with `EXDATE` and `zoneinfo` DST. |
| `describe_rrule_human` | Generate bilingual EN/ZH human-readable recurrence description. |
| `check_exdate_coverage` | Audit which `EXDATE` entries matched occurrences vs orphan dates. |

## CLI Usage / 命令行用法

```bash
python -m src.ics_recurrence_exp --list-tools
python -m src.ics_recurrence_exp --tool describe_rrule_human --args '{"rrule_str": "FREQ=WEEKLY;INTERVAL=2;BYDAY=MO,WE;COUNT=6"}'
```

## Python API Example / Python 调用示例

```python
from src.ics_recurrence_exp import handle_tool

out = handle_tool("expand_rrule", {"dtstart": "2026-12-01T09:00:00", "rrule_str": "FREQ=MONTHLY;BYDAY=1TU;COUNT=3"})
print(out["ok"], out["result"]["count"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
