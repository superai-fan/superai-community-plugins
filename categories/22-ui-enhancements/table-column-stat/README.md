# Tabular Column Summary & Mini-Bar HTML (`table-column-stat`)

数据表列分布摘要与内联条形图生成器。

Pure Python 3.12 stdlib profiler & HTML table renderer that summarizes tabular records (`min`, `median`, `max`, `mean`, `null_pct`, unique count) and outputs accessible, zero-CDN HTML5 tables decorated with inline proportional SVG data bars inside numeric cells and distribution summary rows.

纯 Python 3.12 标准库表格画像与渲染工具，自动计算各列最小值、中位数、最大值、均值、空值率与唯一值数，并输出零外部 CDN 的无障碍 HTML5 数据表及内联等比例 SVG 数据条。

## MCP Tools / 工具列表

1. **`profile_table_columns`**: Profiles numeric and categorical columns across a list of row dicts, reporting `min`, `median`, `max`, `mean`, `null_pct`, `distinct_count`, and inferred column type.
   计算每列的数据类型、空值占比、唯一值数以及数值列极值/中位数/均值。
2. **`render_databar_svg`**: Renders a compact inline proportional SVG bar representing a single numeric value relative to a column range with accessible `aria-label`.
   为单个数值生成相对于列极值范围的内联等比例 SVG 数据条。
3. **`render_profiled_table_html`**: Compiles rows into a semantic, zero-CDN HTML5 `<table>` featuring inline SVG data bars for numeric columns and a summary `<tfoot>` strip (min / median / max / null %).
   将表格数据渲染为带内联 SVG 数据条和汇总页脚（最小/中位/最大/空值率）的零外部 CDN HTML5 表格。
4. **`render_column_summary_html`**: Renders a dedicated column-health summary card table highlighting high null rates and skewed ranges.
   生成独立的列健康度摘要表，突出高空值率与分布极差。

## CLI Usage / 命令行用法

```bash
python -m src.table_column_stat --list-tools
python -m src.table_column_stat --tool profile_table_columns --args '{"rows":[{"team":"A","latency":120},{"team":"B","latency":80},{"team":"C","latency":null}]}'
python -m src.table_column_stat --tool render_databar_svg --args '{"value":75,"min_val":0,"max_val":100}'
python -m src.table_column_stat --tool render_profiled_table_html --args '{"title":"Bench","rows":[{"name":"svc1","ms":40},{"name":"svc2","ms":95}]}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community
