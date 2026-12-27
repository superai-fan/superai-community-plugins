# OpenAPI Request/Response Example Validator (`api-examples-qa`)

**OpenAPI 请求响应示例与 Schema 一致性校验器** — Pure Python 3.12 stdlib validator checking inline `example` and `examples` payloads inside OpenAPI 3.x operations against resolved component schemas (`$ref`, types, required fields, enums, bounds, patterns, and `nullable`).

## MCP Tools

- `validate_openapi_examples`: scans all paths/methods/body/response JSON examples and validates each against its declared schema.
- `validate_payload_against_schema`: validates a single JSON payload against a standalone or component-backed schema object.
- `find_missing_examples`: reports operations and response schemas that lack inline documentation examples.
- `render_example_qa_report`: formats validation drift findings and coverage metrics as Markdown.

## CLI Usage

```bash
python -m src.api_examples_qa --list-tools
python -m src.api_examples_qa --tool validate_payload_against_schema --args '{"payload": {"id": 1}, "schema": {"type": "object", "required": ["id"], "properties": {"id": {"type": "integer"}}}}'
```

## 中文说明

纯 Python 标准库 OpenAPI 示例一致性校验器，自动解析 `$ref` 引用，逐项校验请求/响应示例的类型、必填项、枚举与数值边界，并报告缺失示例的端点。
