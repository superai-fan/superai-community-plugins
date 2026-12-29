# SVG Violin Distribution Plot / SVG 小提琴分布图

Pure-Python multi-group violin + median/IQR distribution SVG generator with zero network calls and zero third-party dependencies.
纯 Python 多分组小提琴与中位数/四分位距分布图 SVG 生成插件，零网络请求、零第三方依赖。

## Features / 功能特性

- **Group Summary Stats / 分组统计**: Computes count, min, max, mean, median, Q1, Q3, IQR, stdev, and Silverman bandwidth per group.
- **Mirrored KDE Curves / 对称核密度估计**: Evaluates normalized Gaussian KDE profiles across a shared grid for smooth violin silhouettes.
- **Distribution Comparison / 组间分布对比**: Computes median shifts and IQR overlap ratios across group pairs.
- **Accessible SVG / 无障碍 SVG**: Renders smooth mirrored violin polygons, thick IQR bars, median dots, optional mean diamonds, and `<title>` tooltips in `light`/`dark` themes.
- **Markdown Export / Markdown 导出**: Outputs a crisp statistical summary table.

## Tools / 工具列表

| Tool | Description / 说明 |
| --- | --- |
| `compute_group_stats` | Compute quantiles, IQR, mean, stdev, and bandwidth per group. / 计算各组均值、中位数、四分位距与带宽。 |
| `estimate_violin_kde` | Evaluate Gaussian KDE density curves for each group. / 估计各组高斯核密度分布曲线。 |
| `compare_group_distributions` | Compare groups by median shift and IQR overlap ratio. / 比较组间中位数偏移与 IQR 重叠率。 |
| `render_violin_svg` | Render accessible dark/light mirrored violin plot SVG. / 渲染明暗主题无障碍对称小提琴图 SVG。 |
| `export_violin_markdown` | Export summary statistics as a Markdown table. / 导出分组统计 Markdown 汇总表。 |

## CLI Usage / 命令行用法

```bash
python -m src.svg_violin_plot --list-tools
python -m src.svg_violin_plot --tool compute_group_stats --args '{"groups":{"Fast":[10,12,14,15,18],"Slow":[22,25,28,31,40]}}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

result = handle_tool(
    "render_violin_svg",
    {
        "groups": {"Alpha": [10, 12, 13, 15, 18, 22], "Beta": [16, 18, 20, 21, 24, 30]},
        "title": "Latency Distribution (ms)",
        "theme": "dark",
    },
)
assert result["ok"] is True
svg_markup = result["result"]["svg"]
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
