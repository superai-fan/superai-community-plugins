# SVG Matrix & Diff Heatmap Forge / SVG 矩阵热力图与差异对比生成器

Pure-Python 3.12 stdlib 2D numeric heatmap and side-by-side matrix diff SVG generator with accessible colormaps, auto-contrast labels, and zero network calls.
纯 Python 3.12 标准库二维数值热力图与并排差异对比 SVG 生成插件，零外部依赖、零网络调用。

- Homepage: <https://superai.fan/plugins/svg-diff-heatmap>
- License: MIT

## Features / 核心功能

- **Sequential & Diverging Colormaps**: Built-in `viridis`, `plasma`, `blues`, `coolwarm`, and `rdbu` color ramps with luminance-aware cell text contrast.
  **多配色方案**：内置 `viridis`、`plasma`、`blues`、`coolwarm` 与 `rdbu` 色带及自适应反色文字。
- **Side-by-Side Diff View**: Renders `Matrix A`, `Matrix B`, and diverging `B - A` difference panels with threshold highlights.
  **并排差异视图**：生成 A / B / 差异三栏热力图并高亮超出阈值的单元格。
- **Stats, Normalization & Hotspots**: Computes min/max/mean/median/RMSE/MAE, `minmax`/`zscore`/`row_sum` normalization, and top-K hotspot rankings.
  **统计、归一化与热点**：计算矩阵统计与误差指标，支持多种归一化与 Top-K 热点排序。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `compute_matrix_stats` | Compute matrix summary stats and optional A-vs-B diff metrics (MAE/RMSE). |
| `render_heatmap_svg` | Render an accessible single-matrix heatmap SVG with colorbar and tooltips. |
| `render_diff_heatmap_svg` | Render side-by-side A, B, and diverging diff (`B - A`) SVG panels. |
| `normalize_matrix` | Normalize a 2D matrix with `minmax`, `zscore`, or `row_sum`. |
| `find_hotspots` | Rank top-K highest, lowest, or most-changed matrix cells. |

## CLI Usage / 命令行用法

```bash
python -m src.svg_diff_heatmap --list-tools
python -m src.svg_diff_heatmap --tool compute_matrix_stats --args '{"matrix":[[1,2],[3,4]]}'
```

## Python API Example / Python 调用示例

```python
from src.svg_diff_heatmap import handle_tool

out = handle_tool("render_heatmap_svg", {
    "matrix": [[0.1, 0.5, 0.9], [0.4, 0.8, 0.2]],
    "colormap": "viridis",
    "title": "Scores",
})
print(out["ok"], out["result"]["shape"], len(out["result"]["svg"]))
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
