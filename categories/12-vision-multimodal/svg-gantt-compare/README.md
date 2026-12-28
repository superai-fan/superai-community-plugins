# SVG Gantt Baseline Compare / SVG 甘特图基线对比

Pure-Python baseline-vs-actual comparative schedule Gantt SVG generator with zero network calls and zero third-party dependencies.
纯 Python 计划基线与实际进度对比甘特图 SVG 生成插件，零网络请求、零第三方依赖。

## Features / 功能特性

- **Schedule Variance / 进度偏差计算**: Accepts numeric days or ISO `YYYY-MM-DD` dates, computing start slip, finish slip, duration delta, and status (`ahead`/`on_time`/`slipped`/`milestone`).
- **Critical-Path Analysis / 关键路径分析**: Traces `depends_on` DAG links to flag critical tasks and cumulative slip exposure.
- **Health Summary / 进度健康度**: Reports schedule performance ratio, slipped/ahead counts, max slip, and milestone adherence %.
- **Accessible SVG / 无障碍 SVG**: Draws muted planned baseline bars, color-coded actual bars, critical-path outlines, milestone diamonds, slip labels, and `<title>` tooltips in `light`/`dark` themes.
- **Markdown Export / Markdown 导出**: Produces a concise variance table for status reviews.

## Tools / 工具列表

| Tool | Description / 说明 |
| --- | --- |
| `compute_schedule_variance` | Compare baseline vs. actual start/end dates and slip deltas. / 对比计划基线与实际起止日期及偏差。 |
| `detect_critical_slip` | Identify critical-path tasks and slip propagation risk. / 识别关键路径任务及延期传导风险。 |
| `summarize_schedule_health` | Compute adherence %, max slip, and status counts. / 统计按期率、最大延期与状态分布。 |
| `render_gantt_compare_svg` | Render accessible dark/light baseline-vs-actual Gantt SVG. / 渲染明暗主题无障碍基线对比甘特图 SVG。 |
| `export_variance_markdown` | Export variance breakdown as a Markdown table. / 导出进度偏差 Markdown 汇总表。 |

## CLI Usage / 命令行用法

```bash
python -m src.svg_gantt_compare --list-tools
python -m src.svg_gantt_compare --tool summarize_schedule_health --args '{"tasks":[{"id":"T1","name":"Spec","plan_start":0,"plan_end":4,"actual_start":0,"actual_end":5}]}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

tasks = [
    {"id": "T1", "name": "Design", "plan_start": 0, "plan_end": 5, "actual_start": 0, "actual_end": 6},
    {"id": "T2", "name": "Build", "plan_start": 5, "plan_end": 12, "actual_start": 6, "actual_end": 14, "depends_on": ["T1"]},
    {"id": "M1", "name": "Launch", "plan_start": 12, "plan_end": 12, "actual_start": 14, "actual_end": 14, "milestone": True, "depends_on": ["T2"]},
]
result = handle_tool("render_gantt_compare_svg", {"tasks": tasks, "title": "Release Plan", "theme": "dark"})
assert result["ok"] is True
svg_markup = result["result"]["svg"]
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
