# Accessible HTML Data Table & Scope Compiler (`superai-table-csv-a11y`)

## English

Pure Python 3.12 standard-library MCP plugin for compiling CSV and JSON datasets into WCAG-compliant zero-CDN HTML5 `<table>` markup with `<caption>`, `scope="col"` / `scope="row"`, `aria-sort`, numeric tabular alignment, and static table accessibility auditing.

### Tools

- `compile_csv_table_html`: Parse CSV text into an accessible HTML5 `<table>` wrapped in a keyboard-scrollable `role="region"` container.
- `compile_json_table_html`: Compile a list of JSON row objects into an accessible HTML5 `<table>` with optional column ordering and summary footer totals.
- `audit_table_accessibility`: Inspect HTML table markup via `html.parser` for missing `<caption>`, `<thead>`, `<th scope>`, and empty headers.
- `inspect_table_dataset`: Infer column types, empty counts, and numeric min/max/sum aggregates from CSV or JSON rows.

### CLI Usage

```bash
python -m src.table_csv_a11y --list-tools
python -m src.table_csv_a11y --tool compile_csv_table_html --args '{"csv_text":"Region,Revenue,Growth\nNorth,1200,12.5\nSouth,950,8.2","caption":"Quarterly Sales","row_headers":true}'
python -m src.table_csv_a11y --tool compile_json_table_html --args '{"rows":[{"name":"Ada","score":98},{"name":"Grace","score":95}],"caption":"Scores","include_totals":true}'
python -m src.table_csv_a11y --tool audit_table_accessibility --args '{"html":"<table><tr><td>A</td><td>B</td></tr></table>"}'
python -m src.table_csv_a11y --tool inspect_table_dataset --args '{"csv_text":"item,qty\npen,10\nbook,4"}'
```

---

## 中文说明

纯 Python 3.12 标准库实现的无障碍 HTML 数据表与作用域编译器，零外部依赖、零 CDN 资源。

### 工具列表

- `compile_csv_table_html`：将 CSV 文本编译为带 `<caption>`、行列 `scope`、`aria-sort` 及可聚焦滚动区的无障碍 HTML5 表格。
- `compile_json_table_html`：将 JSON 行数组编译为无障碍表格并可选生成 `<tfoot>` 数值合计行。
- `audit_table_accessibility`：静态审计 HTML 表格的标题、表头语义及作用域标注完整性。
- `inspect_table_dataset`：推断列类型、空值数及数值列的最小/最大/汇总统计。

### 命令行用法

```bash
python -m src.table_csv_a11y --list-tools
python -m src.table_csv_a11y --tool compile_csv_table_html --args '{"csv_text":"城市,销量\n北京,120\n上海,150","caption":"销量报表"}'
```

### License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
