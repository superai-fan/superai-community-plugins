# Web Table Extract / 网页表格智能提取

Robust pure-Python 3.12 stdlib HTML `<table>` extractor that expands `colspan` and `rowspan`, normalizes headers, infers column data types, and formats tables as CSV, JSON, or Markdown.

纯 Python 3.12 标准库实现的 HTML `<table>` 提取工具，支持 `colspan`/`rowspan` 合并单元格展开、表头规范化、列类型推断及 CSV/JSON/Markdown 输出。

## Features / 核心特性

- **Span-Aware Grid Expansion**: Accurately expands `colspan` and `rowspan` (clamped safely to prevent oversized allocations) and supports nested tables.
- **Header Normalization**: Automatically detects `<thead>`/`<th>` headers, trims whitespace, deduplicates repeated column names, and optionally converts to `snake_case`.
- **Type Inference**: Infers column types across `integer`, `float`, `boolean`, `date`, `url`, `null`, and `string` (handling commas, percentages, and currency symbols).
- **Safe Multi-Format Export**: Renders RFC-4180 CSV (with optional formula-injection neutralization), structured JSON records, or GFM Markdown tables.

## Tool Specs (MCP / SuperAI)

| Tool Name | Description |
| --- | --- |
| `extract_tables` | Parse all HTML `<table>` elements with span expansion, headers, inferred types, and rows. |
| `table_to_format` | Extract a specific table index and render it as `csv`, `json`, or `markdown`. |
| `infer_column_types` | Infer data types for each column given a header list and row matrix. |

## CLI Usage / 命令行用法

```bash
python -m src.web_table_extract --list-tools
python -m src.web_table_extract --tool table_to_format --args '{"html":"<table><tr><th>Item</th><th>Qty</th></tr><tr><td>Pen</td><td>12</td></tr></table>","format":"markdown"}'
```

## Python API Example

```python
from src import handle_tool

res = handle_tool(
    "extract_tables",
    {"html": "<table><thead><tr><th>Name</th><th>Score</th></tr></thead><tbody><tr><td>Ada</td><td>98.5</td></tr></tbody></table>"},
)
assert res["ok"] is True
assert res["result"]["tables"][0]["column_types"]["Score"] == "float"
```

## Links & License

- Homepage: https://superai.fan/plugins/web-table-extract
- Community: https://github.com/superai-fan
- License: MIT
