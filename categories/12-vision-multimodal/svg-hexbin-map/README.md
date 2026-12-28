# SVG Hexbin Density Map / SVG 六边形热力分箱图

Pure-Python 2D scatter density flat-top hexagonal binning (hexbin) SVG generator with zero network calls and zero third-party dependencies.
纯 Python 二维散点平顶六边形密度分箱 SVG 生成插件，零网络请求、零第三方依赖。

## Features / 功能特性

- **Flat-Top Hex Binning / 平顶六边形聚合**: Aggregates 2D `(x, y, value)` points into axial `(q, r)` cells with count, sum, mean, and max stats.
- **Discrete Quantile Ramps / 离散分位数色带**: Maps cell metrics onto discrete quantile or equal-interval color ramps.
- **Hotspot Detection / 热点识别**: Ranks top-K densest hex cells with neighbor counts and share of total observations.
- **Accessible SVG / 无障碍 SVG**: Renders flat-top hex polygons, legends, bounds labels, optional point overlays, and `<title>` tooltips in `light`/`dark` themes.
- **GeoJSON Export / GeoJSON 导出**: Emits hex cell polygons as a lightweight FeatureCollection dictionary.

## Tools / 工具列表

| Tool | Description / 说明 |
| --- | --- |
| `aggregate_hexbins` | Aggregate 2D points into flat-top axial `(q, r)` hex cells. / 将二维点聚合至平顶六边形轴坐标单元。 |
| `compute_quantile_ramps` | Compute discrete quantile or equal-interval bin edges and palette. / 计算离散分位数或等距色阶边界与配色。 |
| `find_density_hotspots` | Identify top-K densest hex cells and neighbor counts. / 识别前 K 个最高密度热点单元及邻居数量。 |
| `render_hexbin_svg` | Render accessible dark/light flat-top hexbin SVG with legend. / 渲染带图例的无障碍明暗主题六边形分箱 SVG。 |
| `export_hex_geojson` | Export hex cells as a GeoJSON FeatureCollection dict. / 将六边形单元导出为 GeoJSON 要素集合。 |

## CLI Usage / 命令行用法

```bash
python -m src.svg_hexbin_map --list-tools
python -m src.svg_hexbin_map --tool aggregate_hexbins --args '{"points":[[0,0],[0.2,0.1],[5,5]],"radius":1.0}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

pts = [{"x": 1.0, "y": 1.2, "value": 4}, {"x": 1.1, "y": 1.0, "value": 6}, {"x": 5.0, "y": 4.5, "value": 2}]
result = handle_tool("render_hexbin_svg", {"points": pts, "radius": 1.0, "theme": "dark", "title": "Density"})
assert result["ok"] is True
svg_markup = result["result"]["svg"]
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
