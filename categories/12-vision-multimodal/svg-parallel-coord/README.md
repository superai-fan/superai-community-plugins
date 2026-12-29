# SVG Parallel Coordinates / SVG 平行坐标图

Pure-Python accessible multi-dimensional parallel-coordinates SVG generator with zero network calls and zero third-party dependencies.
纯 Python 无障碍多维平行坐标图 SVG 生成插件，零网络请求、零第三方依赖。

## Features / 功能特性

- **Axis Normalization / 多维轴归一化**: Scales numeric dimensions to `[0, 1]` with optional inversion and custom min/max bounds.
- **Cohort Filtering / 群组筛选高亮**: Filters records by axis ranges or group labels and computes pass-rate statistics.
- **Correlation Analysis / 相关性与重排**: Computes Pearson correlation between adjacent axes and proposes a lower-crossing order.
- **Accessible SVG / 无障碍 SVG**: Renders vertical axes, tick marks, cohort-colored polylines, faded background context, legends, and `<title>` tooltips in `light` or `dark` themes.
- **Coordinate Export / 坐标导出**: Exports normalized values and screen-space polyline coordinates for downstream tooling.

## Tools / 工具列表

| Tool | Description / 说明 |
| --- | --- |
| `normalize_dimensions` | Normalize numeric dimensions to `[0, 1]` with optional inverted axes. / 将数值维度归一化至 `[0, 1]` 并支持轴反转。 |
| `filter_cohort` | Filter records by range predicates and group name. / 按轴区间条件与群组名称筛选记录。 |
| `compute_axis_correlations` | Compute adjacent-axis Pearson correlation and suggest axis order. / 计算相邻轴皮尔逊相关系数并给出重排建议。 |
| `render_parallel_svg` | Render dark/light accessible parallel-coordinates SVG. / 生成明暗主题无障碍平行坐标图 SVG。 |
| `export_polyline_coords` | Export screen-space SVG coordinates for every record polyline. / 导出每条记录折线的画布坐标。 |

## CLI Usage / 命令行用法

```bash
python -m src.svg_parallel_coord --list-tools
python -m src.svg_parallel_coord --tool render_parallel_svg --args '{"rows":[{"label":"Item 1","group":"alpha","latency":12,"cost":3.2,"score":91}],"dimensions":["latency","cost","score"],"theme":"dark"}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

result = handle_tool(
    "render_parallel_svg",
    {
        "rows": [
            {"label": "Model Alpha", "group": "fast", "latency": 12, "cost": 2.4, "score": 88},
            {"label": "Model Beta", "group": "pro", "latency": 35, "cost": 8.1, "score": 96},
        ],
        "dimensions": ["latency", "cost", "score"],
        "highlight_group": "pro",
        "title": "Model Trade-offs",
        "theme": "light",
    },
)
assert result["ok"] is True
svg_markup = result["result"]["svg"]
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
