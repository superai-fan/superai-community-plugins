# OpenAPI Enum Coverage & Drift Auditor (`api-enum-doc-qa`)

**OpenAPI 枚举值文档覆盖与一致性审计器** — Pure Python 3.12 stdlib auditor scanning OpenAPI `components.schemas` and inline operation schemas to extract enums, verify description coverage (`x-enum-descriptions` / description prose), flag duplicates or case-style drift, and render clean Markdown enum reference tables.

## MCP Tools

- `extract_enums`: recursively discovers all `enum` definitions inside an OpenAPI spec or JSON Schema object.
- `audit_enum_quality`: flags duplicate entries, case-insensitive collisions, mixed casing styles, missing documentation, and single-value enums.
- `diff_enum_versions`: compares enum sets between v1 and v2 specs flagging removed values (breaking) and added values.
- `render_enum_docs_markdown`: emits a structured Markdown reference section documenting every enum and its values.

## CLI Usage

```bash
python -m src.api_enum_doc_qa --list-tools
python -m src.api_enum_doc_qa --tool audit_enum_quality --args '{"spec": {"components": {"schemas": {"Status": {"type": "string", "enum": ["open", "closed"]}}}}}'
```

## 中文说明

纯 Python 标准库 OpenAPI 枚举审计器，递归提取全部枚举定义，检查缺失说明、重复项、大小写冲突与版本破坏性移除，并生成枚举文档表。
