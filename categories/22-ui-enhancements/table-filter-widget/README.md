# Interactive Table & Sparkline Widget / 交互式表格筛选与迷你图组件

Part of the [SuperAI](https://superai.fan) open-source plugin ecosystem ([GitHub](https://github.com/superai-fan)).

## English

Pure-Python 3.12 stdlib MCP plugin for turning structured row datasets into clean, self-contained HTML and Markdown tables with zero external dependencies:

- **`build_table_spec`**: Infers column types (`number`, `boolean`, `string`, `null`), computes filter metadata (min/max/avg or distinct values), generates inline SVG bar sparklines for numeric columns, and computes pagination metadata.
- **`render_html_table`**: Applies filters, sorting, and pagination, then outputs a strictly escaped, self-contained HTML table with inline CSS (dark/light themes) and inline SVG sparklines.
- **`render_markdown_table`**: Applies filters, sorting, and pagination, then outputs an aligned GFM Markdown table with optional unicode bar glyphs and a summary footer.

### CLI Usage

```bash
python -m src.table_filter_widget --list-tools
python -m src.table_filter_widget --tool build_table_spec --args '{"rows":[{"name":"A","score":90},{"name":"B","score":45}]}'
```

## 中文

纯 Python 3.12 标准库实现的结构化表格组件 MCP 插件，零外部依赖：

- **`build_table_spec`**：自动推断列类型（数值/布尔/字符串/空值），生成筛选元数据（极值、均值或去重枚举）、数值列内联 SVG 条形迷你图及分页方案。
- **`render_html_table`**：执行筛选、排序与分页，输出严格转义、完全自包含的 HTML 表格（内联 CSS，深浅色主题与 SVG 迷你图）。
- **`render_markdown_table`**：输出对齐的 GFM Markdown 表格，可选字符进度条与汇总页脚。

## License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
