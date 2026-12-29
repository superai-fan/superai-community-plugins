# SVG Ternary Simplex Plot / SVG 三元相图

Pure-Python ternary (simplex 3-component mixture) triangle scatter and grid SVG generator with zero network calls and zero third-party dependencies.
纯 Python 三元单纯形混合三角散点与网格 SVG 生成插件，零网络请求、零第三方依赖。

## Features / 功能特性

- **Barycentric Projection / 重心坐标投影**: Normalizes arbitrary 3-component `(first, second, third)` mixtures to sum to `1.0` and projects onto an equilateral triangle.
- **Centroid Analysis / 质心分析**: Computes overall and per-group barycentric centroids and dispersion metrics.
- **Region Classification / 区域分类**: Labels each mixture as corner-dominant (`>50%`), binary-edge, or balanced-center.
- **Accessible SVG / 无障碍 SVG**: Renders equilateral gridlines, corner axis labels, tick marks, category-colored points, optional centroid diamonds, legend, and `<title>` tooltips in `light`/`dark` themes.
- **Markdown Export / Markdown 导出**: Outputs normalized composition ratios and dominant components.

## Tools / 工具列表

| Tool | Description / 说明 |
| --- | --- |
| `normalize_barycentric` | Normalize 3-component mixtures and compute equilateral `(x, y)` coordinates. / 归一化三组分比例并计算等边三角坐标。 |
| `compute_mixture_centroid` | Compute overall and per-group barycentric centroids. / 计算全局与分组重心质心。 |
| `classify_mixture_regions` | Classify mixtures into corner-dominant, edge, or balanced zones. / 将样本划分为角点主导、边际或均衡区。 |
| `render_ternary_svg` | Render accessible dark/light ternary simplex SVG. / 渲染明暗主题无障碍三元相图 SVG。 |
| `export_ternary_markdown` | Export normalized compositions as Markdown. / 导出归一化组分 Markdown 表格。 |

## CLI Usage / 命令行用法

```bash
python -m src.svg_ternary_plot --list-tools
python -m src.svg_ternary_plot --tool compute_mixture_centroid --args '{"points":[{"label":"Mix1","first":60,"second":25,"third":15}]}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

result = handle_tool(
    "render_ternary_svg",
    {
        "axes": ["Speed", "Quality", "Cost"],
        "points": [
            {"label": "FastModel", "group": "lite", "first": 70, "second": 20, "third": 10},
            {"label": "Flagship", "group": "pro", "first": 20, "second": 65, "third": 15},
            {"label": "Balanced", "group": "std", "first": 34, "second": 33, "third": 33},
        ],
        "title": "Model Trade-off Simplex",
        "theme": "dark",
    },
)
assert result["ok"] is True
svg_markup = result["result"]["svg"]
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
