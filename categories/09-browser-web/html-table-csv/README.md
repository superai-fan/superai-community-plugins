# HTML Table Grid Extractor (`superai-html-table-csv`)

Offline pure-stdlib HTML `<table>` extractor with full `rowspan`/`colspan` grid expansion and export to CSV, TSV, JSON, and Markdown.
离线解析 HTML `<table>` 并展开 `rowspan`/`colspan` 合并单元格，导出为 CSV、TSV、JSON 记录或 Markdown 表格。

## Features / 核心功能

- Parse multiple `<table>` elements (with optional `<caption>`, `<thead>`, `<tbody>`, `<tfoot>`) using `html.parser`.
- Expand `rowspan` and `colspan` accurately into a rectangular 2D cell matrix (with optional repeat-fill or blank-fill).
- Export tables to RFC 4180 CSV, TSV, keyed JSON records, or pipe-delimited Markdown tables.
- Inspect structural metadata: row/column counts, caption, span usage, and ragged-row warnings.

## Tools / 工具列表

| Tool | Description |
| --- | --- |
| `extract_html_tables` | Parse all HTML `<table>` blocks into rectangular expanded 2D grids with metadata. |
| `table_to_csv` | Export a selected HTML `<table>` to CSV (or TSV via custom delimiter). |
| `table_to_json` | Export a selected HTML `<table>` to JSON records using the first row as column headers. |
| `table_to_markdown` | Convert a selected HTML `<table>` to a GitHub-Flavored Markdown table. |
| `table_extract_summary` | Return counts, headers, span statistics, and sample Markdown preview for all tables. |

## CLI Usage / 命令行用法

```bash
python -m src.html_table_csv --list-tools
python -m src.html_table_csv --tool table_to_csv --args '{"html": "<table><tr><th>A</th><th>B</th></tr><tr><td>1</td><td>2</td></tr></table>"}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

html = "<table><tr><th>Item</th><th>Q1</th></tr><tr><td rowspan='2'>Core</td><td>10</td></tr><tr><td>15</td></tr></table>"
res = handle_tool("table_to_json", {"html": html})
assert res["ok"] is True
print(res["result"]["records"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
