# Calendar & Solar Math / 历法儒略日与天文周期工具

Pure-Python calendrical and astronomical approximation toolkit featuring Julian Day Number conversions, ISO week/leap metadata, approximate solar noon/sunrise/sunset/daylight length, lunar phase estimation, business-day diffs, and lightweight recurrence rule expansion.

纯 Python 历法与天文近似计算工具箱，提供儒略日互转、ISO 周/闰年元数据、日出日落/正午/昼长近似、月相估算、工作日差值统计以及轻量级重复日程展开。

## Features / 核心功能

- **Julian Day & ISO Info (`date_to_jdn`)**: Convert ISO dates to/from Julian Day Number (JDN) and Modified Julian Date (MJD), plus ISO year/week/weekday, leap year, and day-of-year.
- **Solar Times (`solar_times`)**: NOAA-style approximation of sunrise, sunset, solar noon (UTC), equation of time, solar declination, daylight hours, and polar day/night detection.
- **Lunar Phase (`lunar_phase`)**: Synodic lunar age, illumination percentage, bilingual phase label, and days to next new/full moon.
- **Date & Business-Day Diff (`date_diff_business`)**: Total calendar days, weeks, weekend days, and Mon–Fri business days excluding optional holiday dates.
- **Recurrence Expansion (`expand_recurrence`)**: Expand `DAILY`/`WEEKLY`/`MONTHLY`/`YEARLY` rules with `interval`, `count`, `until`, and `byweekday`.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `date_to_jdn` | Convert Gregorian date <-> JDN/MJD and ISO week info | 公历与儒略日/MJD 互转及 ISO 周信息 |
| `solar_times` | Approx sunrise, sunset, solar noon, daylight hours | 近似计算日出、日落、太阳正午与昼长 |
| `lunar_phase` | Approx lunar age, illumination, and phase name | 估算月龄、照明比例与月相名称 |
| `date_diff_business` | Calendar and Mon-Fri business-day difference | 计算日历天数与排除节假日的工作日差 |
| `expand_recurrence` | Expand simple RRULE schedule into ISO dates | 展开轻量 RRULE 重复日程日期列表 |

## CLI Usage / 命令行用法

```bash
python -m src.calendar_rrule_math --list-tools
python -m src.calendar_rrule_math --tool date_to_jdn --args '{"date": "2026-06-21"}'
```

## Python API Example / Python 调用示例

```python
from src.calendar_rrule_math import handle_tool

res = handle_tool("solar_times", {"date": "2026-06-21", "lat": 39.9, "lon": 116.4})
print(res["result"]["daylight_hours"])
```

## License / 许可证

MIT License. Copyright (c) 2026 SuperAI Open-Source Community.
