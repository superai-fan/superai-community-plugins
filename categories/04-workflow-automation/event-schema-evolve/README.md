# Event Schema Evolution Checker / 事件 Schema 演化兼容性检查器

Pure-Python 3.12 stdlib JSON-Schema compatibility checker supporting `backward`, `forward`, `full`, and transitive evolution across event schema versions.
纯 Python 3.12 标准库 JSON-Schema 演化兼容性检查器，支持向后、向前、双向及传递性兼容性检验与迁移建议生成。

- Homepage: <https://superai.fan/plugins/event-schema-evolve>
- License: MIT

## Features / 核心功能

- **Deep Schema Diff**: Compares nested object `properties`, `required`, `type`, `enum`, `default`, and `additionalProperties` mutations.
  **深度 Schema 差异**：对比嵌套属性、必填字段、类型、枚举值、默认值与额外属性限制变更。
- **Compatibility Modes**: Enforces `backward`, `forward`, `full`, and `*_transitive` rules across multi-version schema chains.
  **多模式兼容校验**：支持向后、向前、全兼容与传递性兼容规则。
- **Expand-and-Contract Migration Guide**: Generates actionable safe migration steps for every breaking change detected.
  **平滑迁移指南**：针对每项破坏性变更生成双写/默认值/扩缩容迁移步骤。
- **Sample Payload Validator**: Validates concrete event payloads against JSON-Schema subsets offline.
  **事件载荷校验**：离线验证事件样例是否符合目标 Schema 约束。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `diff_schemas` | Compute deep structural differences between two JSON schemas. |
| `check_compatibility` | Evaluate compatibility between old and new schemas under a mode. |
| `check_evolution_chain` | Validate an ordered chain of schema versions (`v1 -> v2 -> v3`). |
| `suggest_migration` | Generate expand-and-contract migration steps for breaking mutations. |
| `validate_event_payload` | Validate an event payload dict against a JSON Schema subset. |

## CLI Usage / 命令行用法

```bash
python -m src.event_schema_evolve --list-tools
python -m src.event_schema_evolve --tool check_compatibility --args '{"old_schema": {"type": "object", "properties": {"id": {"type": "string"}}, "required": ["id"]}, "new_schema": {"type": "object", "properties": {"id": {"type": "string"}, "note": {"type": "string"}}, "required": ["id"]}, "mode": "full"}'
```

## Python API Example / Python 调用示例

```python
from src.event_schema_evolve import handle_tool

s1 = {"type": "object", "properties": {"id": {"type": "integer"}}, "required": ["id"]}
s2 = {"type": "object", "properties": {"id": {"type": "number"}}, "required": ["id"]}
out = handle_tool("check_compatibility", {"old_schema": s1, "new_schema": s2, "mode": "backward"})
print(out["ok"], out["result"]["compatible"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
