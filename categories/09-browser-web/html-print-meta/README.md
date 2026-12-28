# Schema-to-HTML Doc Table Generator (`superai-html-print-meta`)

Offline JSON-Schema / OpenAPI to static HTML documentation table snippet generator with strict escaping, accessible `<caption>`/`scope` headers, anchor IDs, and zero JS or external assets.
离线将 JSON-Schema 与 OpenAPI 规范生成安全转义、无脚本、无外链的静态 HTML 文档表格。

## Features / 核心功能

- Render JSON-Schema object properties into accessible `<table class="schema-table">` HTML with `<caption>`, `<th scope="col">`, required badges, type/enum/constraint notes, and stable anchor IDs.
- Render nested objects and array item schemas cleanly with indented dotted property paths.
- Render OpenAPI path/method summary tables (`Method`, `Path`, `Summary`, `Auth`, `Responses`).
- Wrap generated tables in standalone print-friendly HTML documents using only minimal inline CSS (zero JS, zero external URLs).
- Escape every dynamic string via `html.escape(..., quote=True)` to prevent injection.

## Tools / 工具列表

| Tool | Description |
| --- | --- |
| `render_schema_table` | Convert a JSON-Schema object into a safe, accessible static HTML documentation table. |
| `render_openapi_endpoints` | Render OpenAPI `paths` endpoints into a clean static HTML API reference table. |
| `render_enum_glossary` | Generate a compact HTML definition list (`<dl>`) documenting schema enums or status codes. |
| `wrap_static_page` | Wrap one or more HTML snippets in a self-contained print-ready HTML5 document (zero JS/external assets). |
| `schema_doc_summary` | Produce rendered HTML table, field counts, anchor list, and constraint stats for a JSON-Schema. |

## CLI Usage / 命令行用法

```bash
python -m src.html_print_meta --list-tools
python -m src.html_print_meta --tool render_schema_table --args '{"schema": {"title": "User", "type": "object", "required": ["id"], "properties": {"id": {"type": "string", "description": "User identifier"}}}}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

schema = {
    "title": "Widget",
    "type": "object",
    "required": ["name"],
    "properties": {
        "name": {"type": "string", "minLength": 2, "description": "Display name"},
        "tier": {"type": "string", "enum": ["free", "pro"]},
    },
}
res = handle_tool("render_schema_table", {"schema": schema})
assert res["ok"] is True
print(res["result"]["html"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
