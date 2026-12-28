# JSON Schema Strict Tightener / JSON Schema 严格化转换器

Pure-Python 3.12 stdlib normalizer, strict-mode converter, complexity auditor, and sample instance generator for LLM structured-output JSON Schemas.
纯 Python 3.12 标准库 JSON Schema 严格化转换、复杂度审计与合法样例生成工具，面向大模型结构化输出约束场景。

- Homepage: <https://superai.fan/plugins/json-schema-tight>
- License: MIT

## Features / 核心功能

- **Strict-Mode Conversion**: Recursively adds `additionalProperties: false` to object nodes, promotes all declared keys into `required`, and wraps formerly optional properties in nullable unions (`["<type>", "null"]`).
  **严格模式转换**：递归设置 `additionalProperties: false`、补全 `required` 并将可选字段转为可空联合类型。
- **Complexity & Compatibility Audit**: Measures nesting depth, property count, union branch count, enum size, and flags keywords commonly rejected by constrained decoding backends (`patternProperties`, `oneOf`, `not`, `if`/`then`/`else`, `$ref` cycles).
  **复杂度与兼容性审计**：统计嵌套深度、属性总数、联合分支与枚举规模，标记受限解码不支持的关键字。
- **Deterministic Sample Generation**: Produces valid sample JSON instances honoring `type`, `enum`, `const`, `default`, `minimum`, `minLength`, and nested objects/arrays.
  **合法样例生成**：依据 Schema 约束确定性生成最小合法 JSON 实例。
- **Schema Normalization & Diff**: Strips noisy metadata (`$id`, `$schema`, `examples`) and compares loose vs strict schema changes.
  **规范化与变更日志**：清理冗余元字段并记录每一处严格化修改。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `tighten_schema` | Convert a loose JSON Schema into LLM structured-output strict mode with change log. |
| `audit_complexity` | Measure nesting depth, property/enum counts, and flag unsupported strict keywords. |
| `normalize_schema` | Normalize types, sort keys, and strip non-structural metadata keywords. |
| `generate_sample` | Generate a deterministic valid sample instance matching a JSON Schema. |
| `check_strict_ready` | Quickly test whether a schema satisfies strict-mode constraints with actionable issues. |

## CLI Usage / 命令行用法

```bash
python -m src.json_schema_tight --list-tools
python -m src.json_schema_tight --tool tighten_schema --args '{"schema": {"type": "object", "properties": {"id": {"type": "string"}, "note": {"type": "string"}}, "required": ["id"]}}'
```

## Python API Example / Python 调用示例

```python
from src.json_schema_tight import handle_tool

out = handle_tool(
    "tighten_schema",
    {"schema": {"type": "object", "properties": {"name": {"type": "string"}, "bio": {"type": "string"}}, "required": ["name"]}},
)
print(out["ok"], out["result"]["strict_schema"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
