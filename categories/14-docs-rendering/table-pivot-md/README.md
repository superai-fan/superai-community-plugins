# Multi-Dimension Pivot & Rollup MD Compiler (`table-pivot-md`)

**多维数据透视与汇总 Markdown 编译器** — Pure Python 3.12 stdlib pivot engine computing row×col aggregations (`sum`, `avg`, `count`, `min`, `max`), subtotals, share-of-total percentages, and CJK-display-width-aligned Markdown or zero-CDN HTML tables.

## MCP Tools

- `compute_pivot_matrix`: returns structured row/column keys, aggregated cell matrix, row totals, column totals, and grand total.
- `render_pivot_markdown`: compiles the pivot matrix into a CJK-aligned Markdown table with optional % of total.
- `render_pivot_html`: outputs a self-contained escaped HTML table with inline styles and zero external assets.
- `compute_group_rollup`: computes single- or multi-key rollup summaries sorted by metric value.

## CLI Usage

```bash
python -m src.table_pivot_md --list-tools
python -m src.table_pivot_md --tool compute_pivot_matrix --args '{"rows": [{"r": "East", "q": "Q1", "v": 10}], "row_field": "r", "col_field": "q", "value_field": "v", "agg": "sum"}'
```

## 中文说明

纯 Python 标准库多维数据透视编译器，支持求和、均值、计数、最小值、最大值、行列汇总与占比显示，输出支持 CJK 双宽字符对齐的 Markdown 及零外部依赖 HTML 表格。
