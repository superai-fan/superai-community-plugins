# SVG Path Simplifier / SVG 路径简化优化器

Pure-Python SVG `<path>` polyline/polygon parser, Ramer-Douglas-Peucker simplifier, and byte-savings diff visualizer with zero network calls.
纯 Python SVG `<path>` 折线/多边形解析、道格拉斯-普克简化与体积对比可视化插件，零网络请求、零第三方依赖。

## Features / 功能特性

- **Path Parsing / 指令解析**: Parses absolute and relative `M`/`m`, `L`/`l`, `H`/`h`, `V`/`v`, and `Z`/`z` commands into subpaths of `(x, y)` coordinates.
- **Geometry Metrics / 几何测量**: Computes bounding box, perimeter/path length, signed closed polygon area, vertex count, and raw byte length.
- **RDP Simplification / 道格拉斯-普克简化**: Reduces redundant vertices within tolerance `epsilon`, tracks max deviation, compression ratio, and byte savings.
- **Compact Quantization / 紧凑量化压缩**: Rounds coordinates, drops redundant trailing zeros, and emits compact `H`/`V` or relative `l`/`h`/`v` syntax.
- **Diff SVG / 前后对比 SVG**: Renders accessible dark/light overlay SVG comparing original vs. simplified paths with `<title>` tooltips.

## Tools / 工具列表

| Tool | Description / 说明 |
| --- | --- |
| `parse_svg_path` | Parse `M`/`L`/`H`/`V`/`Z` path syntax into subpaths. / 将 `M`/`L`/`H`/`V`/`Z` 路径指令解析为子路径。 |
| `measure_path_geometry` | Compute bbox, length, closed area, and byte count. / 计算包围盒、总长度、闭合面积与字节数。 |
| `simplify_path_rdp` | Run Ramer-Douglas-Peucker simplification and report savings. / 执行道格拉斯-普克简化并输出压缩率。 |
| `quantize_path_precision` | Round coordinates and compact syntax with `H`/`V`/relative commands. / 坐标量化并转换为紧凑 `H`/`V`/相对指令。 |
| `render_diff_svg` | Render accessible dark/light original-vs-simplified SVG overlay. / 渲染明暗主题无障碍前后对比 SVG。 |

## CLI Usage / 命令行用法

```bash
python -m src.svg_path_simplify --list-tools
python -m src.svg_path_simplify --tool simplify_path_rdp --args '{"d":"M0 0 L10 0.2 L20 0 L30 0.1 L40 0","epsilon":0.5}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

result = handle_tool(
    "simplify_path_rdp",
    {"d": "M 0 0 L 10 0.1 L 20 0.05 L 30 0 L 30 20 L 0 20 Z", "epsilon": 0.4, "precision": 1},
)
assert result["ok"] is True
print(result["result"]["simplified_d"], result["result"]["byte_savings"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
