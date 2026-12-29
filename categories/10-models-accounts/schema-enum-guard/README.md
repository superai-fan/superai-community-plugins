# Schema Enum Value Guard / 枚举与受限值规范化器

Pure-Python 3.12 stdlib constrained-value and enum canonicalizer for LLM extractions: validates allowed enums, aliases, and regex patterns with fuzzy drift mapping and out-of-domain hallucination flags.
纯 Python 3.12 标准库枚举与受限值规范化器，支持精确/大小写/别名/模糊拼写归并、正则校验及域外幻觉值拦截。

- Homepage: <https://superai.fan/plugins/schema-enum-guard>
- License: MIT

## Features / 核心功能

- **Tiered Value Canonicalization**: Resolves extracted strings in order: exact match -> trimmed/case-insensitive match -> separator normalization (`_`/`-`/space) -> alias lookup -> bounded Levenshtein fuzzy match with confidence score.
  **分级值规范化**：依次执行精确匹配、忽略大小写、分隔符归一、别名映射与有界编辑距离模糊匹配。
- **Out-of-Domain Hallucination Flags**: Rejects values falling below `min_confidence` or failing optional regex constraints, emitting structured remediation hints.
  **域外幻觉拦截**：拒绝低置信度或正则不匹配的异常值并给出候选建议。
- **Record-Level Guarding**: Validates an entire extracted JSON object against field-level rules (enum, aliases, regex, nullable, default fallback).
  **对象级批量校验**：按字段规则一次性校验并规范化整条抽取记录。
- **Enum Ambiguity Audit**: Checks an allowed enum set for near-duplicate labels or colliding aliases before deployment.
  **枚举集合歧义审计**：预先检查枚举项间是否过于相似或存在别名冲突。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `canonicalize_value` | Map a single extracted value onto an allowed enum/alias/regex specification. |
| `guard_record` | Validate and canonicalize all constrained fields in an extracted JSON record. |
| `batch_guard` | Run `guard_record` across a list of records and report hallucination/drift metrics. |
| `audit_enum_set` | Detect near-duplicate enum labels and alias collisions inside a rule definition. |

## CLI Usage / 命令行用法

```bash
python -m src.schema_enum_guard --list-tools
python -m src.schema_enum_guard --tool canonicalize_value --args '{"value": "high_prority", "allowed": ["low_priority", "medium_priority", "high_priority"]}'
```

## Python API Example / Python 调用示例

```python
from src.schema_enum_guard import handle_tool

out = handle_tool("canonicalize_value", {"value": "High Priority", "allowed": ["low_priority", "high_priority"]})
print(out["ok"], out["result"]["canonical"], out["result"]["method"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
