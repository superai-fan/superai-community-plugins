# SVG Pyramid & Mirror Bar / SVG 金字塔与镜像对比图

Pure-Python population/cohort/tier pyramid and diverging mirror-bar SVG generator with zero network calls and zero third-party dependencies.
纯 Python 人群/群组/层级金字塔与双向镜像柱状图 SVG 生成插件，零网络请求、零第三方依赖。

## Features / 功能特性

- **Pyramid Stats / 均衡统计**: Computes left/right totals, shares, per-band balance deltas, ratios, and overall symmetry index.
- **Skew Detection / 偏态检测**: Flags imbalanced bands above a configurable threshold and identifies the most skewed tier.
- **Count or Percent Mode / 计数与百分比双模式**: Plots raw counts, total-share percentages, or within-side percentages.
- **Accessible SVG / 无障碍 SVG**: Centered axis labels, mirrored bars, balance delta markers, legend, and `<title>` tooltips in `light`/`dark` themes.
- **Table Export / 表格导出**: Generates structured rows and a Markdown comparison table.

## Tools / 工具列表

| Tool | Description / 说明 |
| --- | --- |
| `compute_pyramid_stats` | Compute totals, shares, per-band balance deltas, and symmetry index. / 计算左右总数、占比、各层差值与对称指数。 |
| `detect_cohort_skew` | Flag bands exceeding skew threshold and report leaning side. / 标记超过偏态阈值的分层及偏向方。 |
| `normalize_pyramid_mode` | Normalize cohort bands in `count`, `total_pct`, or `side_pct` mode. / 按计数或百分比模式归一化数据。 |
| `render_pyramid_svg` | Render accessible dark/light diverging pyramid SVG. / 渲染明暗主题无障碍双向金字塔图 SVG。 |
| `export_pyramid_table` | Export comparison rows and Markdown summary table. / 导出对比明细行与 Markdown 表格。 |

## CLI Usage / 命令行用法

```bash
python -m src.svg_pyramid_chart --list-tools
python -m src.svg_pyramid_chart --tool compute_pyramid_stats --args '{"bands":[{"label":"18-24","left":120,"right":110},{"label":"25-34","left":210,"right":240}]}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

result = handle_tool(
    "render_pyramid_svg",
    {
        "bands": [
            {"label": "18-24", "left": 120, "right": 115},
            {"label": "25-34", "left": 210, "right": 240},
            {"label": "35-44", "left": 160, "right": 150},
        ],
        "left_label": "Web",
        "right_label": "Mobile",
        "title": "Active Users by Age",
        "theme": "light",
    },
)
assert result["ok"] is True
svg_markup = result["result"]["svg"]
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
