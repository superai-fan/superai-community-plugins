# SVG Step-Line SLA Chart / SVG 阶梯状态与 SLA 图

Pure-Python step-line / stairstep KPI and SLA state-transition SVG generator with zero network calls and zero third-party dependencies.
纯 Python 阶梯折线 KPI 与 SLA 状态切换 SVG 生成插件，零网络请求、零第三方依赖。

## Features / 功能特性

- **Three Step Modes / 三种阶梯模式**: Converts `(t, value)` points into `after`, `before`, or `mid` stairstep segments with exact time-weighted mean and variation.
- **SLA Breach Detection / 阈值违约检测**: Identifies contiguous outage/breach intervals below or above a target threshold and computes availability %.
- **State Duration Rollup / 状态时长统计**: Measures total duration and transitions per discrete state level.
- **Accessible SVG / 无障碍 SVG**: Draws stairstep path, shaded outage bands, dashed threshold line, markers, and `<title>` tooltips in `light`/`dark` themes.
- **Markdown Export / Markdown 导出**: Outputs a concise state duration and breach summary table.

## Tools / 工具列表

| Tool | Description / 说明 |
| --- | --- |
| `compute_step_segments` | Build `after`/`before`/`mid` stairstep segments and time-weighted mean. / 生成阶梯折线段并计算时间加权均值。 |
| `detect_threshold_breaches` | Find outage/breach intervals and availability %. / 检测违约停机区间并计算可用率。 |
| `summarize_state_durations` | Compute duration share and transition count per value state. / 统计各离散状态持续时长与切换次数。 |
| `render_step_svg` | Render accessible dark/light step-line SVG with outage shading. / 渲染带停机阴影的明暗主题无障碍阶梯图 SVG。 |
| `export_step_markdown` | Export state durations as Markdown table. / 导出状态时长 Markdown 表格。 |

## CLI Usage / 命令行用法

```bash
python -m src.svg_step_chart --list-tools
python -m src.svg_step_chart --tool detect_threshold_breaches --args '{"points":[[0,99.9],[2,97.0],[5,99.8],[10,99.9]],"threshold":99.0}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

pts = [[0, 99.9], [2, 99.5], [4, 96.0], [6, 99.8], [10, 99.9]]
result = handle_tool(
    "render_step_svg",
    {"points": pts, "mode": "after", "threshold": 99.0, "title": "API Availability", "theme": "dark"},
)
assert result["ok"] is True
svg_markup = result["result"]["svg"]
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
