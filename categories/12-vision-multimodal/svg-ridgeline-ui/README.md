# SVG Ridgeline Joyplot / SVG 山脊分布重叠图

Pure-Python multi-series ridgeline/joyplot overlapping distribution SVG generator with zero network calls and zero third-party dependencies.
纯 Python 多序列山脊分布重叠图 SVG 生成插件，零网络请求、零第三方依赖。

## Features / 功能特性

- **KDE or Binned Curves / 核密度与分箱双模式**: Evaluates Gaussian KDE (Silverman bandwidth) or binned histogram densities across a shared horizontal grid.
- **Distribution Metrics / 分布指标**: Computes count, mean, median, IQR, stdev, and peak mode location per ridge.
- **Smart Ordering / 智能排序**: Orders rows by `input`, `median`, `mean`, or `peak` so waves cascade smoothly.
- **Accessible SVG / 无障碍 SVG**: Renders overlapping filled ridges with configurable overlap ratio, color ramps, median markers, and `<title>` tooltips in `light`/`dark` themes.
- **Markdown Export / Markdown 导出**: Produces a tidy multi-series distribution summary table.

## Tools / 工具列表

| Tool | Description / 说明 |
| --- | --- |
| `compute_ridge_curves` | Compute shared-grid normalized `kde` or `hist` ridge profiles. / 计算共享横轴的归一化 `kde` 或 `hist` 山脊曲线。 |
| `compute_ridge_metrics` | Compute mean, median, IQR, stdev, and mode per series. / 计算各序列均值、中位数、四分位距与众数峰。 |
| `rank_ridge_order` | Order series by `median`, `mean`, `peak`, or `input`. / 按中位数、均值或峰值排列山脊顺序。 |
| `render_ridgeline_svg` | Render accessible dark/light overlapping ridgeline SVG. / 渲染明暗主题无障碍山脊重叠分布图 SVG。 |
| `export_ridge_markdown` | Export summary metrics as a Markdown table. / 导出分布统计 Markdown 表格。 |

## CLI Usage / 命令行用法

```bash
python -m src.svg_ridgeline_ui --list-tools
python -m src.svg_ridgeline_ui --tool compute_ridge_metrics --args '{"series":{"Jan":[1,2,3,4,5],"Feb":[3,4,5,6,7]}}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

result = handle_tool(
    "render_ridgeline_svg",
    {
        "series": {
            "Jan": [2, 3, 4, 4, 5, 6, 7],
            "Apr": [6, 8, 9, 10, 10, 11, 13],
            "Jul": [12, 14, 15, 16, 16, 18, 19],
        },
        "overlap": 0.45,
        "title": "Seasonal Temps",
        "theme": "dark",
    },
)
assert result["ok"] is True
svg_markup = result["result"]["svg"]
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
