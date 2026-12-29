# SVG Polar Area Rose Chart / SVG 南丁格尔玫瑰图

Pure-Python Nightingale rose / polar-area radial sector chart SVG generator with zero network calls and zero third-party dependencies.
纯 Python 南丁格尔玫瑰与极坐标面积图 SVG 生成插件，零网络请求、零第三方依赖。

## Features / 功能特性

- **Equal-Angle Radial Sectors / 等角径向扇区**: Supports both true area-proportional (`sqrt`) and `linear` radius scaling across arbitrary categories.
- **Concentration Balance / 均衡度分析**: Computes dominant sector, max/min spread ratio, and normalized concentration index.
- **Series Comparison / 双期对比**: Compares baseline vs. current sector distributions with deltas, percentage growth, and biggest shifts.
- **Accessible SVG / 无障碍 SVG**: Draws concentric grid rings, radial guides, wedge paths, optional inner donut cutout, outer labels, and `<title>` tooltips in `light`/`dark` themes.
- **Markdown Export / Markdown 导出**: Produces a tidy polar sector breakdown table.

## Tools / 工具列表

| Tool | Description / 说明 |
| --- | --- |
| `compute_polar_sectors` | Compute equal-angle sector geometry, scaled radii, and shares. / 计算等角扇区起止角度、缩放半径与占比。 |
| `summarize_polar_balance` | Summarize dominant sector, max/min ratio, and concentration. / 汇总主导扇区、极值比与集中度。 |
| `compare_polar_series` | Compare two equal-label polar series with deltas. / 对比两期同标签极坐标序列的变化量。 |
| `render_polar_svg` | Render accessible dark/light Nightingale rose SVG. / 渲染明暗主题无障碍南丁格尔玫瑰图 SVG。 |
| `export_polar_markdown` | Export sector metrics as a Markdown table. / 将扇区指标导出为 Markdown 表格。 |

## CLI Usage / 命令行用法

```bash
python -m src.svg_polar_area --list-tools
python -m src.svg_polar_area --tool summarize_polar_balance --args '{"items":{"Jan":40,"Feb":55,"Mar":30,"Apr":70}}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

result = handle_tool(
    "render_polar_svg",
    {
        "items": {"North": 48, "East": 65, "South": 32, "West": 54},
        "scale": "area",
        "title": "Regional Traffic",
        "theme": "dark",
    },
)
assert result["ok"] is True
svg_markup = result["result"]["svg"]
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
