# Venn, Euler & Feature-Matrix SVG Lab (`svg-venn-matrix`)

**韦恩图与功能对比矩阵纯 SVG 工坊** — Pure Python 3.12 stdlib engine computing exact set-partition regions for 2-set and 3-set Venn diagrams, rendering crisp zero-CDN SVG visuals, and compiling accessible feature comparison matrices as HTML/Markdown.

## MCP Tools

- `compute_venn_regions`: computes disjoint region counts and shared items (exclusive, pairwise, and triple intersections) for 2 or 3 named sets.
- `render_venn_svg`: generates a zero-CDN light/dark pure-SVG 2-set or 3-set Venn diagram with region counts and legends.
- `render_feature_matrix_svg`: outputs a clean check/cross/partial product feature comparison grid in pure SVG.
- `render_feature_matrix_html`: emits an accessible zero-CDN HTML `<table>` with `scope`, `aria-label`, and inline styles.

## CLI Usage

```bash
python -m src.svg_venn_matrix --list-tools
python -m src.svg_venn_matrix --tool compute_venn_regions --args '{"sets": {"A": [1, 2, 3], "B": [2, 3, 4]}}'
```

## 中文说明

纯 Python 标准库韦恩图与功能对比矩阵工坊，支持 2/3 集合精准交并分区统计、零依赖暗亮双主题 SVG 渲染以及无障碍 HTML 对比表格输出。
