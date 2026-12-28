# HTML Table Extractor to CSV/JSON/Markdown (`html-table-export`)

HTML 表格提取转 CSV/JSON/Markdown 转换器。

Pure Python 3.12 stdlib `html.parser` extractor that parses one or more HTML `<table>` elements (preserving `<caption>` titles, stripping inline tags, normalizing whitespace, and accurately expanding `colspan` and `rowspan` merged cells) into structured JSON objects, RFC 4180 CSV text, and GFM Markdown tables.

纯 Python 3.12 标准库 `html.parser` HTML 表格提取与转换器，支持多表提取、`<caption>` 识别、`colspan`/`rowspan` 合并单元格精确展开，并输出结构化 JSON、标准 CSV 与 Markdown 表格。

## MCP Tools / 工具列表

1. **`extract_html_tables`**: Extracts every `<table>` in an HTML snippet into rectangular row matrices with `colspan`/`rowspan` expanded, caption metadata, and inferred header flag.
   提取 HTML 中的全部表格并精确展开合并单元格为规整二维矩阵。
2. **`table_to_json`**: Converts a selected HTML table into a list of key-value JSON records using the header row (with duplicate header disambiguation).
   将指定 HTML 表格转换为以表头为键的 JSON 对象数组（自动去重同名列）。
3. **`table_to_csv`**: Exports a selected HTML table to RFC 4180 CSV using stdlib `csv.writer`.
   将指定 HTML 表格导出为标准 RFC 4180 CSV 文本。
4. **`table_to_markdown`**: Exports a selected HTML table into a clean GitHub-Flavored Markdown table escaping pipe characters cleanly.
   将指定 HTML 表格导出为 GFM Markdown 表格并安全转义竖线字符。

## CLI Usage / 命令行用法

```bash
python -m src.html_table_export --list-tools
python -m src.html_table_export --tool extract_html_tables --args '{"html":"<table><tr><th colspan=\"2\">Info</th></tr><tr><td>A</td><td>1</td></tr></table>"}'
python -m src.html_table_export --tool table_to_json --args '{"html":"<table><thead><tr><th>Name</th><th>Score</th></tr></thead><tbody><tr><td>Ada</td><td>99</td></tr></tbody></table>"}'
python -m src.html_table_export --tool table_to_csv --args '{"html":"<table><tr><th>A</th><th>B</th></tr><tr><td>1</td><td>2</td></tr></table>"}'
python -m src.html_table_export --tool table_to_markdown --args '{"html":"<table><tr><th>A</th><th>B</th></tr><tr><td>1</td><td>2</td></tr></table>"}'
```

## License

MIT License — Copyright (c) 2026 SuperAI Open-Source Community
