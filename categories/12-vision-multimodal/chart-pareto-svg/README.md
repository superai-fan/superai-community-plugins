# Pareto 80/20 Chart SVG / 帕累托 80/20 图 SVG

Pure-Python accessible 80/20 Pareto bar and cumulative-percentage curve SVG generator with zero network calls and zero third-party dependencies.
纯 Python 无障碍 80/20 帕累托柱状与累计百分比曲线 SVG 生成插件，零网络请求、零第三方依赖。

## Features / 功能特性

- **Pareto Ranking / 帕累托排序**: Sorts items descending, computes individual shares, cumulative percentages, and vital-few flags.
- **Vital-Few Analysis / 关键少数分析**: Quantifies concentration ratio, minimal vital-few count, and 80/20 rule conformity.
- **Snapshot Comparison / 前后期对比**: Compares baseline vs. current counts per category with deltas and rank shifts.
- **Accessible Dual-Axis SVG / 无障碍双轴 SVG**: Renders vital-few highlighted bars, cumulative curve with markers, dashed threshold line, and `<title>` tooltips in `light`/`dark` themes.
- **Markdown Export / Markdown 导出**: Outputs a ready-to-paste Pareto summary table.

## Tools / 工具列表

| Tool | Description / 说明 |
| --- | --- |
| `compute_pareto_table` | Sort items descending with share %, cumulative %, and vital-few flags. / 按降序计算单项占比、累计占比与关键少数标记。 |
| `find_vital_few` | Identify minimal vital-few categories up to threshold %. / 识别达到阈值百分比的最小关键少数集合。 |
| `compare_pareto_snapshots` | Compare baseline vs. current Pareto distributions. / 对比基线与当前的帕累托分布变化。 |
| `render_pareto_svg` | Render accessible dark/light dual-axis Pareto SVG. / 渲染明暗主题无障碍双轴帕累托图 SVG。 |
| `export_pareto_markdown` | Export Pareto table as Markdown. / 将帕累托统计表导出为 Markdown。 |

## CLI Usage / 命令行用法

```bash
python -m src.chart_pareto_svg --list-tools
python -m src.chart_pareto_svg --tool find_vital_few --args '{"items":{"Timeout":45,"Auth":30,"Parse":12,"Disk":8,"Other":5}}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

result = handle_tool(
    "render_pareto_svg",
    {
        "items": {"Timeout": 48, "RateLimit": 27, "Auth": 12, "Parse": 8, "Other": 5},
        "threshold_pct": 80,
        "title": "Incident Root Causes",
        "theme": "dark",
    },
)
assert result["ok"] is True
svg_markup = result["result"]["svg"]
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
