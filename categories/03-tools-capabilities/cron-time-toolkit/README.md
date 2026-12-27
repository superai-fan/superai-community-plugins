# Cron Time Toolkit · Cron 与时区时间工具箱

Pure-Python 3.12 stdlib 5-field cron parser, bilingual explanation generator, next-N schedule calculator, and ISO-8601 timezone converter.

纯 Python 3.12 标准库实现的五段式 Cron 解析器、中英文解释器、未来 N 次执行时间计算器及 ISO-8601 时区转换工具。

Homepage: [SuperAI Plugins](https://superai.fan) · Source: [SuperAI Open-Source Community](https://github.com/superai-fan)

## Features / 功能特性

- Parses standard 5-field cron expressions (`minute hour day_of_month month day_of_week`) including wildcards, lists, ranges, steps, and month/weekday names.
- Generates clear English and Chinese human-readable explanations.
- Calculates the next N matching run times from any ISO-8601 anchor timestamp in UTC, fixed offsets, or IANA timezones.
- Converts ISO-8601 timestamps across timezones with Unix epoch output.

- 解析标准五段式 Cron 表达式（支持 `*`、列表、区间、步长以及月份/星期英文缩写）。
- 自动生成中英文可读调度说明。
- 基于任意 ISO-8601 起始时间与时区（UTC、固定偏移或常用 IANA 时区）计算未来 N 次执行时间。
- 提供 ISO-8601 时区互转及 Unix 时间戳输出。

## MCP / DSH / SuperAI Tools

- `parse_cron`: Parse a 5-field cron expression and return expanded values plus bilingual explanations.
- `next_runs`: Compute the next N trigger timestamps for a cron expression.
- `convert_timezone`: Convert an ISO-8601 timestamp between timezones.

## CLI Usage / 命令行用法

```bash
python -m src.cron_time_toolkit --list-tools
python -m src.cron_time_toolkit --tool parse_cron --args '{"expression":"*/15 9-17 * * MON-FRI"}'
```

## Python API Example / Python API 示例

```python
from src import handle_tool

res = handle_tool(
    "next_runs",
    {"expression": "0 9 * * 1-5", "count": 3, "start_time": "2026-05-01T00:00:00Z", "tz": "UTC"},
)
print(res["result"]["runs"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
