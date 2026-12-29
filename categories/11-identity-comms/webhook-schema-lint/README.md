# Webhook Event Schema Linter / Webhook 事件契约校验器

Pure-Python 3.12 stdlib linter for webhook event envelopes, naming conventions, payload schemas, version compatibility diffs, and deterministic sample envelope generation.
纯 Python 3.12 标准库 Webhook 事件信封校验、命名规范检查、载荷结构验证、破坏性变更识别与示例信封生成工具。

- Homepage: <https://superai.fan/plugins/webhook-schema-lint>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Envelope Invariant Checks**: Enforces `event_id`, dot-notation `type`, ISO-8601/Unix `timestamp`, `version`, `idempotency_key`, and object `data` fields.
  **事件信封约束校验**：校验事件 ID、命名规范、时间戳格式、版本号、幂等键与载荷结构。
- **Event Catalog Hygiene**: Flags duplicate IDs, inconsistent version styles, missing idempotency keys, and risky sensitive field names inside payloads.
  **事件目录审计**：识别重复 ID、版本风格混用、缺失幂等键及敏感字段名风险。
- **Payload Schema Validation**: Built-in JSON-Schema-lite validator supporting `type`, `required`, `properties`, `items`, `enum`, bounds, and `additionalProperties`.
  **载荷结构校验**：零依赖校验字段类型、必填项、枚举值与边界约束。
- **Breaking Change Diff & Sample Builder**: Detects breaking schema changes between versions (suggesting `major`/`minor`/`patch`) and emits valid test envelopes.
  **破坏性变更对比与样本生成**：自动给出语义化版本升级建议并生成标准联调测试信封。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `validate_envelope` | Validate webhook event envelope fields, naming, and timestamp format. |
| `lint_event_catalog` | Audit a batch of webhook envelopes for consistency, duplicates, and hygiene. |
| `validate_payload_schema` | Validate a webhook `data` payload against a JSON-Schema-lite specification. |
| `diff_schema_versions` | Compare two payload schemas and detect breaking changes / SemVer bump. |
| `generate_sample_envelope` | Generate a deterministic sample webhook envelope from event type and schema. |

## CLI Usage / 命令行用法

```bash
python -m src.webhook_schema_lint --list-tools
python -m src.webhook_schema_lint --tool generate_sample_envelope --args '{"event_type": "order.paid", "version": "1.0"}'
```

## Python API Example / Python 调用示例

```python
from src.webhook_schema_lint import handle_tool

out = handle_tool("generate_sample_envelope", {"event_type": "invoice.created", "version": "1.0"})
print(out["ok"], out["result"]["envelope"]["type"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
