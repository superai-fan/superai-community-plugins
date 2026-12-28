# Calendar Activity Heatmap SVG / 活动日历热力图 SVG 生成器

Pure-Python 3.12 stdlib contribution-grid activity calendar heatmap SVG generator and streak analyzer with zero external dependencies and zero network calls.
纯 Python 3.12 标准库活动日历热力图 SVG 生成与活跃度分析插件，零外部依赖、零网络调用。

- Homepage: <https://superai.fan/plugins/svg-calendar-heat>
- License: MIT

## Features / 核心功能

- **Streak & Weekday Analytics**: Computes total events, active days, longest/current streaks, busiest date, and weekday averages.
  **连续活跃与周统计**：统计总次数、活跃天数、最长/当前连续天数及星期均值。
- **Contribution Grid SVG**: Renders accessible dark/light SVG grids with month/weekday labels, discrete intensity ramps (`green`/`blue`/`amber`/`purple`), legends, and `<title>` tooltips.
  **贡献网格 SVG**：渲染带月份/星期标签与图例的明暗主题热力图。
- **Period Comparison & Peak Weeks**: Compares two date maps and ranks highest-activity ISO weeks.
  **周期对比与高峰周**：支持两期数据对比与活跃高峰周排序。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `compute_activity_stats` | Compute totals, active days, streaks, busiest day, and weekday averages. |
| `bucket_activity_levels` | Bin daily counts into discrete levels 0–4 (`quantile` or `linear`). |
| `render_calendar_svg` | Render an accessible dark/light contribution-grid calendar heatmap SVG. |
| `compare_periods` | Compare total activity, active days, and streaks across two date maps. |
| `find_peak_weeks` | Rank top-K highest-activity ISO weeks. |

## CLI Usage / 命令行用法

```bash
python -m src.svg_calendar_heat --list-tools
python -m src.svg_calendar_heat --tool compute_activity_stats --args '{"data":{"2026-01-01":3,"2026-01-02":5}}'
```

## Python API Example / Python 调用示例

```python
from src.svg_calendar_heat import handle_tool

out = handle_tool("render_calendar_svg", {
    "data": {"2026-01-01": 2, "2026-01-02": 5, "2026-01-05": 8},
    "palette": "green",
    "title": "Commits",
})
print(out["ok"], out["result"]["active_days"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
