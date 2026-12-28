# HTML Form to JSON-Schema Extractor (`superai-html-form-schema`)

Offline HTML `<form>` extractor to JSON-Schema and OpenAPI 3.1 `requestBody` specifications.
离线将 HTML `<form>` 表单控件解析并转换为 JSON-Schema 与 OpenAPI 3.1 请求体规范。

## Features / 核心功能

- Parse `<form>` metadata (`id`, `name`, `action`, `method`, `enctype`) and all form controls (`input`, `textarea`, `select`, `option`).
- Map HTML5 input types (`email`, `url`, `number`, `range`, `checkbox`, `radio`, `date`, `time`, `datetime-local`, `file`) to JSON-Schema types and formats.
- Preserve validation constraints: `required`, `pattern`, `min`/`max`, `minlength`/`maxlength`, `step`, `multiple`, and `<select>`/`radio` `enum` values.
- Infer OpenAPI 3.1 `requestBody` encoding (`application/x-www-form-urlencoded`, `multipart/form-data`, or `application/json`).
- Validate sample submission dicts against the generated form schema.

## Tools / 工具列表

| Tool | Description |
| --- | --- |
| `extract_html_forms` | Extract raw `<form>` metadata and control definitions from HTML. |
| `form_to_json_schema` | Convert an HTML `<form>` into a JSON-Schema Draft 2020-12 object schema. |
| `form_to_openapi_body` | Convert an HTML `<form>` into an OpenAPI 3.1 `requestBody` specification. |
| `validate_form_payload` | Validate a sample key/value dict against constraints extracted from an HTML form. |
| `form_schema_summary` | Produce extracted forms, JSON-Schema, OpenAPI body, and constraint coverage notes. |

## CLI Usage / 命令行用法

```bash
python -m src.html_form_schema --list-tools
python -m src.html_form_schema --tool form_to_json_schema --args '{"html": "<form><input name=\"email\" type=\"email\" required></form>"}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

html = '<form method="post" action="/signup"><input name="email" type="email" required><input name="age" type="number" min="18" max="120"></form>'
res = handle_tool("form_to_json_schema", {"html": html})
assert res["ok"] is True
print(res["result"]["schema"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
