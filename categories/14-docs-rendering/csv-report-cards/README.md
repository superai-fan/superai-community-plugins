# Row-Per-Card Printable HTML Report Forge (`csv-report-cards`)

**表格数据转卡片式打印报表引擎** — Pure Python 3.12 stdlib generator converting CSV text or JSON record lists into responsive, zero-CDN, print-ready HTML card reports with KPI badges, status pills, optional grouping, and Markdown summaries.

## MCP Tools

- `parse_tabular_records`: parses CSV strings or JSON record arrays and infers column names and numeric fields.
- `render_report_cards_html`: compiles records into a standalone zero-CDN HTML document with grid cards, `@media print` page breaks, status badges, and light/dark themes.
- `render_report_cards_markdown`: emits a compact grouped Markdown card-summary view.
- `summarize_card_kpis`: computes record counts, group breakdowns, and numeric totals/averages/min/max per field.

## CLI Usage

```bash
python -m src.csv_report_cards --list-tools
python -m src.csv_report_cards --tool render_report_cards_html --args '{"csv_text": "name,status,score\nAlpha,ok,95", "title_field": "name", "status_field": "status", "kpi_fields": ["score"]}'
```

## 中文说明

基于纯 Python 标准库将 CSV 或 JSON 列表转换为零外部依赖的响应式卡片式打印 HTML 报表，内置分页控制 CSS、状态徽章与 KPI 聚合摘要。
