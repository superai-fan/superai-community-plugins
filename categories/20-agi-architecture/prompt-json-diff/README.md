# Structured Output Schema Evolution QA (`superai-prompt-json-diff`)

**English** | Pure Python 3.12 stdlib MCP plugin that diffs two structured-output JSON Schemas to classify breaking vs additive changes, measure prompt-token complexity impact, recommend SemVer bumps, and generate consumer migration guides.

**中文** | 纯 Python 3.12 标准库 MCP 插件，对比两版结构化输出 JSON Schema 的演进差异，判定破坏性/兼容变更、量化提示词 Token 复杂度增量、推荐 SemVer 版本号并生成迁移步骤。

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `diff_output_schemas` | Classify added, removed, retyped, enum, and required diffs / 分类新增、删除、改类型、枚举与必填变更 |
| `measure_prompt_complexity` | Estimate schema token cost, field count, and nesting depth / 估算 Schema Token 开销、字段数与嵌套深度 |
| `check_parser_compatibility` | Check if legacy parsers safely consume v2 outputs / 校验旧解析器是否安全兼容新版本输出 |
| `generate_migration_notes` | Generate Markdown migration checklist & SemVer recommendation / 生成 Markdown 迁移清单与 SemVer 建议 |

## CLI Usage / 命令行用法

```bash
python -m src.prompt_json_diff --list-tools
python -m src.prompt_json_diff --tool diff_output_schemas --args '{"schema_v1":{"type":"object","properties":{"a":{"type":"string"}}},"schema_v2":{"type":"object","properties":{"a":{"type":"integer"}}}}'
```
