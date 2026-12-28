# HTML Table Normalizer & Accessibility Fixer (`html-clean-table`)

HTML 表格结构清洗与无障碍自动修复器。

Pure Python 3.12 stdlib `html.parser` tool that audits legacy HTML tables for deprecated presentational attributes (`border`, `cellpadding`, `cellspacing`, `bgcolor`, `align`, `valign`, `width`, `height`, inline `style`), missing `<caption>`, missing `<thead>`/`<tbody>` grouping, and missing `scope="col"` / `scope="row"` attributes — and emits clean, WCAG 1.3.1 compliant, responsive zero-CDN HTML5 tables.

纯 Python 3.12 标准库 `html.parser` 表格清洗修复器，自动剔除过时排版属性、补全 `<caption>`/`<thead>`/`<tbody>`/`scope` 语义结构并包裹响应式横向滚动容器。

## MCP Tools / 工具列表

1. **`audit_table_markup`**: Audits raw HTML `<table>` markup for deprecated attributes, missing `<caption>`, missing `<thead>`/`<tbody>`, missing `<th>` scope attributes, and empty header cells.
   审计原始 HTML 表格中的过时属性、缺失标题、缺失分组与缺失 `scope` 问题。
2. **`clean_and_fix_table`**: Strips deprecated attributes, promotes the first row to `<thead>` with `<th scope="col">`, adds optional `<caption>` and `<th scope="row">` for first column, and wraps in a keyboard-scrollable responsive region.
   自动修复并输出规范、无障碍、响应式的零 CDN HTML5 表格。
3. **`strip_table_legacy_attrs`**: Reports and removes legacy presentational attributes (`bgcolor`, `cellpadding`, `border`, etc.) while keeping structural spans (`colspan`/`rowspan`) intact.
   清理过时外观属性并保留合法的 `colspan`/`rowspan` 合并信息。
4. **`render_table_report`**: Runs audit before and after automatic repair showing exact compliance score improvement.
   对比自动修复前后的无障碍评分与已修复项统计。

## CLI Usage / 命令行用法

```bash
python -m src.html_clean_table --list-tools
python -m src.html_clean_table --tool audit_table_markup --args '{"html":"<table border=\"1\" cellpadding=\"4\"><tr><td>Name</td><td>Age</td></tr><tr><td>Ada</td><td>36</td></tr></table>"}'
python -m src.html_clean_table --tool clean_and_fix_table --args '{"html":"<table bgcolor=\"#fff\"><tr><td>Item</td><td>Qty</td></tr><tr><td>Pen</td><td>5</td></tr></table>","caption":"Inventory","row_headers":true}'
python -m src.html_clean_table --tool render_table_report --args '{"html":"<table border=\"1\"><tr><td>A</td><td>B</td></tr><tr><td>1</td><td>2</td></tr></table>","caption":"Demo"}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community
