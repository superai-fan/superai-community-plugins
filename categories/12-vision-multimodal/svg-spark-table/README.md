# SVG Dashboard Spark Table Forge / SVG 仪表盘指标表与迷你图生成器

Pure-Python 3.12 stdlib generator for accessible KPI metric tables with inline sparklines, bullet-target bars, delta badges, and trend arrows.
纯 Python 3.12 标准库仪表盘 KPI 指标表 SVG 生成插件，内置迷你趋势图、子弹目标条、环比徽章与明暗主题。

- Homepage: <https://superai.fan/plugins/svg-spark-table>
- License: MIT

## Features / 核心功能

- **KPI Summary & Sorting**: Computes delta %, target attainment %, trend direction, volatility, and sorts by multiple metrics.
  **指标汇总与排序**：自动计算环比变化、目标达成率、波动率与趋势方向。
- **Inline Sparkline Table SVG**: Renders aligned dark/light dashboard tables with sparklines, bullet bars, delta badges, ARIA labels, and `<title>` tooltips.
  **内联趋势表 SVG**：输出对齐指标表格与内联趋势线、子弹条及无障碍提示。
- **Bullet Cards & Markdown Export**: Generates standalone KPI bullet cards SVG and clean GFM Markdown tables.
  **子弹卡片与 Markdown 导出**：生成子弹目标卡片及兼容 GFM 的摘要表。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `compute_metric_summary` | Compute delta %, attainment %, volatility, and overall KPI health. |
| `render_spark_table_svg` | Render an accessible dark/light KPI table SVG with inline sparklines and bullet bars. |
| `render_bullet_cards_svg` | Render compact horizontal KPI bullet-bar cards SVG. |
| `sort_metrics` | Sort metric rows by `delta_pct`, `attainment`, `current`, `volatility`, or `name`. |
| `export_markdown_summary` | Export a GFM Markdown KPI summary table with trend arrows. |

## CLI Usage / 命令行用法

```bash
python -m src.svg_spark_table --list-tools
python -m src.svg_spark_table --tool compute_metric_summary --args '{"metrics":[{"name":"Uptime","current":99.9,"previous":99.7,"target":99.95}]}'
```

## Python API Example / Python 调用示例

```python
from src.svg_spark_table import handle_tool

out = handle_tool("render_spark_table_svg", {
    "metrics": [
        {"name": "Latency", "current": 42, "previous": 50, "target": 40, "unit": "ms", "higher_is_better": False, "history": [55, 52, 48, 45, 42]},
    ],
    "title": "Service KPIs",
})
print(out["ok"], out["result"]["row_count"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
