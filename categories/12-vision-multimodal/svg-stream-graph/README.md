# SVG Streamgraph / SVG 主题河流图

Pure-Python centered-silhouette stacked-area and streamgraph SVG generator with zero network calls and zero third-party dependencies.
纯 Python 中心对称主题河流图与堆叠面积图 SVG 生成插件，零网络请求、零第三方依赖。

## Features / 功能特性

- **Baseline Modes / 四种基线模式**: Supports `silhouette` (centered), `wiggle` (minimum slope), `zero` (standard stacked), and `expand` (100% normalized).
- **Series Share Analytics / 序列占比统计**: Computes totals, mean share %, peak period/value, and growth ratios.
- **Leader Transitions / 主导切换检测**: Tracks which series leads at each period and counts leadership handoffs.
- **Accessible SVG / 无障碍 SVG**: Renders smooth multi-series cubic Bezier ribbons, period ticks, legends, and `<title>` tooltips in `light`/`dark` themes.
- **Markdown Export / Markdown 导出**: Outputs a summary table across all streams.

## Tools / 工具列表

| Tool | Description / 说明 |
| --- | --- |
| `compute_stream_baselines` | Compute stacked `(y0, y1)` bands for `silhouette`/`wiggle`/`zero`/`expand`. / 计算多种基线模式的堆叠上下边界。 |
| `summarize_series_shares` | Compute totals, shares, peak periods, and growth ratios. / 统计各序列总量、占比、峰值周期与增幅。 |
| `find_period_leaders` | Find dominant series per period and leadership transitions. / 识别各周期主导序列与切换次数。 |
| `render_stream_svg` | Render accessible dark/light Bezier streamgraph SVG. / 渲染明暗主题无障碍平滑主题河流图 SVG。 |
| `export_stream_markdown` | Export series share summary as Markdown. / 导出各序列占比汇总 Markdown 表。 |

## CLI Usage / 命令行用法

```bash
python -m src.svg_stream_graph --list-tools
python -m src.svg_stream_graph --tool find_period_leaders --args '{"periods":["T1","T2","T3"],"series":{"Search":[10,20,15],"Chat":[12,18,30]}}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

result = handle_tool(
    "render_stream_svg",
    {
        "periods": ["Q1", "Q2", "Q3", "Q4"],
        "series": {"Search": [30, 35, 32, 28], "Chat": [18, 28, 42, 55], "Docs": [20, 22, 25, 24]},
        "offset": "silhouette",
        "title": "Usage Mix Over Time",
        "theme": "dark",
    },
)
assert result["ok"] is True
svg_markup = result["result"]["svg"]
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
