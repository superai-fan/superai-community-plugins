# SVG Dot Matrix & Waffle / SVG 点阵与华夫饼图

Pure-Python Wilkinson dot-plot, 10×10 waffle chart, and pictogram grid SVG generator with zero network calls and zero third-party dependencies.
纯 Python Wilkinson 点图、10×10 华夫饼图与象形点阵 SVG 生成插件，零网络请求、零第三方依赖。

## Features / 功能特性

- **Exact Waffle Allocation / 精确华夫分配**: Uses largest-remainder rounding so allocated tiles sum strictly to `rows × cols` (default 10×10).
- **Wilkinson Dot Plot / Wilkinson 点图**: Bins raw continuous values into neat stacked dot columns along a horizontal scale.
- **Composition Summary / 构成统计**: Reports shares, rounding error, and dominant category metrics.
- **Accessible SVG / 无障碍 SVG**: Renders `square` (waffle), `circle` (pictogram), or `dotplot` SVGs with legends and `<title>` tooltips in `light`/`dark` themes.
- **Markdown Export / Markdown 导出**: Outputs a crisp allocation table.

## Tools / 工具列表

| Tool | Description / 说明 |
| --- | --- |
| `compute_waffle_grid` | Allocate exact grid cells across categories via largest-remainder rounding. / 用最大余数法在分类间精确分配网格单元。 |
| `compute_wilkinson_dots` | Stack numeric observations into Wilkinson dot-plot columns. / 将数值观测堆叠为 Wilkinson 点图列。 |
| `summarize_composition` | Compute shares, rounding delta, and dominant category. / 计算占比、舍入误差与主导分类。 |
| `render_dot_matrix_svg` | Render accessible dark/light waffle, pictogram, or dot-plot SVG. / 渲染明暗主题无障碍华夫饼/点阵/点图 SVG。 |
| `export_dot_markdown` | Export composition allocation as a Markdown table. / 导出构成明细 Markdown 表格。 |

## CLI Usage / 命令行用法

```bash
python -m src.svg_dot_matrix --list-tools
python -m src.svg_dot_matrix --tool compute_waffle_grid --args '{"items":{"Pass":72,"Warn":19,"Fail":9}}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

result = handle_tool(
    "render_dot_matrix_svg",
    {
        "mode": "waffle",
        "shape": "circle",
        "items": {"Direct": 46, "Search": 34, "Referral": 20},
        "title": "Acquisition Mix",
        "theme": "dark",
    },
)
assert result["ok"] is True
svg_markup = result["result"]["svg"]
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
