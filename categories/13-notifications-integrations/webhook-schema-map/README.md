# Cross-Platform Event Payload Mapper (`superai-webhook-schema-map`)

Pure Python 3.12 standard-library declarative event-mapping engine. Transforms source webhook JSON payloads into target notification/integration schemas with dot-path extraction, built-in safe transforms, required-field linting, and candidate mapping inference (RFC 2606 links only).

基于 Python 3.12 纯标准库的跨平台事件载荷字段映射编译器，支持声明式点路径提取、安全字段变换、必填缺失校验与草稿规则推断。

## MCP Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `lint_mapping_spec` | Validate mapping rules for duplicate targets, unknown transforms, and malformed paths | 校验映射规则中的重复目标、未知变换函数及非法路径 |
| `apply_payload_mapping` | Transform one source webhook JSON payload using declarative dot-path rules | 按声明式映射规则转换单条源 Webhook JSON 载荷 |
| `infer_mapping_draft` | Compare sample source and target JSON objects to draft candidate field mappings | 对比源与目标样例 JSON，自动推断候选字段映射草稿 |
| `batch_transform_events` | Transform a batch of webhook events and summarize missing-field/transform errors | 批量转换事件载荷并汇总必填缺失与变换异常报告 |

## CLI Usage / 命令行用法

```bash
python -m src.webhook_schema_map --list-tools

python -m src.webhook_schema_map --tool apply_payload_mapping --args '{"payload":{"event":{"id":"evt-1","type":"build_ok"}},"rules":[{"source":"event.id","target":"meta.id","required":true},{"source":"event.type","target":"kind","transforms":["upper"]}]}'
```

## License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
