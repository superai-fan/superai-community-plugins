# GeoJSON Geometry & SVG Map Kit / GeoJSON 几何计算与 SVG 地图预览

Pure-Python 3.12 stdlib GeoJSON-lite geometry calculator and accessible equirectangular/Mercator SVG map previewer with zero external dependencies and zero network calls.
纯 Python 3.12 标准库 GeoJSON 几何计算与 SVG 地图预览插件，零外部依赖、零网络调用。

- Homepage: <https://superai.fan/plugins/geo-bounds-svg>
- License: MIT

## Features / 核心功能

- **Bounds & Centroids**: Computes bounding boxes, coordinate spans, and centroids across `Point`, `LineString`, `Polygon`, and `FeatureCollection`.
  **包围盒与质心**：支持点、线、面与要素集合的包围盒及质心计算。
- **Spherical Metrics**: Haversine distance (km/miles/meters), initial bearing, polyline length, and spherical-excess-approximated polygon area with winding-order checks.
  **球面度量**：计算 Haversine 距离、方位角、折线总长与多边形面积及绕序方向。
- **Douglas-Peucker Simplification**: Simplifies polylines within a tolerance while preserving endpoints and reporting reduction ratios.
  **折线抽稀**：使用 Douglas-Peucker 算法压缩轨迹点并保持起终点。
- **SVG Map Previews**: Emits accessible dark/light equirectangular or Web-Mercator SVG previews with graticules and `<title>` tooltips.
  **SVG 地图预览**：生成带经纬网与悬停提示的等距或墨卡托投影 SVG。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `compute_bounds_centroid` | Compute bbox, span, and centroid for GeoJSON-lite objects. |
| `haversine_distance` | Compute great-circle distance, bearing, or polyline length. |
| `polygon_area` | Compute polygon area (km²) and CCW/CW winding order. |
| `simplify_polyline` | Simplify a polyline using the Douglas-Peucker algorithm. |
| `render_geo_svg` | Render an accessible dark/light equirectangular or Mercator SVG map preview. |

## CLI Usage / 命令行用法

```bash
python -m src.geo_bounds_svg --list-tools
python -m src.geo_bounds_svg --tool haversine_distance --args '{"coords":[[116.4,39.9],[121.47,31.23]]}'
```

## Python API Example / Python 调用示例

```python
from src.geo_bounds_svg import handle_tool

out = handle_tool("polygon_area", {
    "ring": [[0, 0], [1, 0], [1, 1], [0, 1], [0, 0]]
})
print(out["ok"], out["result"]["area_km2"], out["result"]["winding"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
