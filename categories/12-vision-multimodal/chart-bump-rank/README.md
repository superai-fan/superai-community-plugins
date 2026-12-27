# Bump Rank Chart SVG / 排名演变凹凸图 SVG

Pure-Python ordinal rank-evolution bump chart SVG generator with zero network calls and zero third-party dependencies.
纯 Python 序数排名演变凹凸图 SVG 生成插件，零网络请求、零第三方依赖。

## Features / 功能特性

- **Ordinal Ranking / 序数排名计算**: Converts raw per-period values into ordinal ranks (`min` or `dense` tie-breaking, ascending or descending).
- **Rank Swap Detection / 名次反超检测**: Surfaces consecutive-period overtakes, biggest climber, biggest dropper, and per-entity volatility.
- **Leader Streak Analytics / 榜首连冠统计**: Measures longest #1 streak, top-K appearances, and net rank delta from start to end.
- **Accessible SVG / 无障碍 SVG**: Smooth cubic Bezier trajectories, bold leader emphasis, swap callout badges, start/end labels, and `<title>` tooltips in `light`/`dark` themes.
- **Rank Table Export / 排名表导出**: Outputs a structured rank matrix and Markdown summary table.

## Tools / 工具列表

| Tool | Description / 说明 |
| --- | --- |
| `compute_ranks` | Convert per-period values into ordinal ranks. / 将各周期数值转换为序数名次。 |
| `detect_rank_swaps` | Identify rank overtakes, climbers, droppers, and volatility. / 检测名次反超、最大升幅/跌幅与波动度。 |
| `summarize_leader_streak` | Compute longest #1 streak and top-K residency stats. / 统计最长榜首连冠与前 K 在榜周期。 |
| `render_bump_svg` | Render accessible dark/light bump chart SVG. / 渲染明暗主题无障碍排名凹凸图 SVG。 |
| `export_rank_table` | Export rank evolution matrix and Markdown table. / 导出排名演变矩阵与 Markdown 表格。 |

## CLI Usage / 命令行用法

```bash
python -m src.chart_bump_rank --list-tools
python -m src.chart_bump_rank --tool detect_rank_swaps --args '{"periods":["Q1","Q2","Q3"],"series":{"Alpha":[10,20,30],"Beta":[15,18,25]}}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

result = handle_tool(
    "render_bump_svg",
    {
        "periods": ["Q1", "Q2", "Q3", "Q4"],
        "series": {"Alpha": [80, 85, 92, 95], "Beta": [90, 88, 86, 84], "Gamma": [70, 75, 89, 91]},
        "title": "Quarterly Ranking",
        "theme": "dark",
    },
)
assert result["ok"] is True
svg_markup = result["result"]["svg"]
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
