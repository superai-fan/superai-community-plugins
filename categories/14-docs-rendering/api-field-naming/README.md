# REST JSON Field Naming & Case Linter (`api-field-naming`)

**REST 接口字段命名风格一致性审计器** — Pure Python 3.12 stdlib schema linter inspecting OpenAPI `components.schemas` or standalone JSON Schemas to enforce consistent field casing (`snake_case`, `camelCase`, `kebab-case`), boolean prefix conventions (`is_`/`has_`/`can_`), and pluralized array field names.

## MCP Tools

- `audit_schema_naming`: walks nested schema properties checking case style, boolean prefixes, array pluralization, and ambiguous abbreviations.
- `detect_dominant_case`: computes case distribution across all fields to identify the dominant convention and drift outliers.
- `convert_field_names`: suggests normalized renamed keys for a target casing style (`snake_case`, `camelCase`, `kebab-case`).
- `render_naming_report_markdown`: emits a concise Markdown review report with score and rename suggestions.

## CLI Usage

```bash
python -m src.api_field_naming --list-tools
python -m src.api_field_naming --tool audit_schema_naming --args '{"schema": {"type": "object", "properties": {"userId": {"type": "string"}, "created_at": {"type": "string"}}}, "style": "snake_case"}'
```

## 中文说明

纯 Python 标准库 REST 字段命名审计器，递归校验 OpenAPI 或 JSON Schema 字段命名风格、布尔字段前缀和数组复数命名，并给出自动重命名建议。
