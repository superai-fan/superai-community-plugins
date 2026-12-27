# Duration & Timezone Planner / 时长与多时区规划计算器

Pure-Python 3.12 stdlib calculator for ISO-8601 durations, human relative durations, business-day SLA offsets, and global timezone meeting overlaps using `zoneinfo`.
纯 Python 3.12 标准库 ISO-8601 时长、自然时长表达式、工作日 SLA 偏移与全球多时区会议重叠时段计算工具，零外部依赖、零联网调用。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **ISO-8601 & Human Durations**: Parses, normalizes, adds, subtracts, scales, and compares `P1DT2H30M`, `P2W`, and human forms like `2h 30m` or `3 days 4 hours`.
  **时长解析与运算**：支持 ISO-8601 与人类可读时长的解析、规范化、加减缩放与大小比较。
- **Business-Day SLA Offsets**: Adds/subtracts working days skipping weekends and custom holiday dates, or counts business days between two dates.
  **工作日与节假日计算**：按自定义节假日与周末规则计算 SLA 到期日或工作日间隔。
- **Multi-Timezone Conversion**: Converts timestamps across IANA `zoneinfo` zones and fixed UTC offsets (`+08:00`, `UTC`) with DST offset metadata.
  **多时区换算**：基于 `zoneinfo` 精确输出目标时区时间与夏令时偏移。
- **Meeting Overlap Finder**: Scans a target date to locate overlapping working-hour meeting slots across distributed global teams.
  **跨时区会议重叠查找**：自动匹配全球多地团队工作时间交集并给出候选时段。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `parse_iso_duration` | Parse an ISO-8601 or human duration string into components and normalized form. |
| `duration_math` | Add, subtract, compare, or scale durations. |
| `add_business_days` | Compute working-day offsets or count working days between two dates with holidays. |
| `convert_timezone` | Convert an ISO-8601 timestamp across multiple target timezones. |
| `find_meeting_overlap` | Find overlapping working-hour meeting slots across global timezones. |

## CLI Usage / 命令行用法

```bash
python -m src.duration_tz_calc --list-tools
python -m src.duration_tz_calc --tool parse_iso_duration --args '{"duration": "P2DT3H15M"}'
```

## Python API Example / Python 调用示例

```python
from src.duration_tz_calc import handle_tool

out = handle_tool(
    "find_meeting_overlap",
    {"date": "2026-06-15", "timezones": ["Asia/Shanghai", "Europe/London", "America/New_York"], "duration_minutes": 60},
)
print(out["ok"], len(out["result"]["slots"]))
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
