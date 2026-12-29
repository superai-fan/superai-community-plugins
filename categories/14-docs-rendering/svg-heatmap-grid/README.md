# GitHub-Style Contribution & Activity SVG (`svg-heatmap-grid`)

**贡献热力网格与日历活动纯 SVG 引擎** — Pure Python 3.12 stdlib SVG engine rendering calendar contribution heatmaps and arbitrary row×column activity matrices with quantile/linear color ramps, `<title>` tooltips, dark/light themes, and activity streak statistics.

## MCP Tools

- `compute_activity_stats`: computes total activity, active days, busiest day, current streak, and longest streak from date-count records.
- `render_calendar_heatmap_svg`: generates a zero-CDN week-column calendar contribution grid SVG with `<title>` tooltips and legend.
- `render_matrix_heatmap_svg`: renders a labeled row×column numeric intensity matrix as standalone pure SVG.
- `summarize_matrix_hotspots`: ranks the highest-intensity cells and computes row/column sums.

## CLI Usage

```bash
python -m src.svg_heatmap_grid --list-tools
python -m src.svg_heatmap_grid --tool compute_activity_stats --args '{"counts": {"2026-12-01": 3, "2026-12-02": 5}}'
```

## 中文说明

纯 Python 标准库热力网格 SVG 渲染器，支持日历贡献热力图与二维矩阵热力图，内建活跃连续天数统计、暗亮双主题与无障碍 `<title>` 悬浮提示。
