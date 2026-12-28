---
name: grpc-api-skill
description: Bilingual gRPC and Protobuf API design-review skill for auditing field numbers, reserved tags, streaming errors, deadlines, pagination, and wire backward compatibility.
---

# gRPC & Protobuf API Review Skill / gRPC 与 Protobuf 接口评审技能包

## When to Use / 适用场景
- Reviewing new `.proto` service definitions or schema evolution PRs before merging.
- Auditing gRPC microservices for missing deadlines, unsafe tag reuse, pagination inconsistencies, or streaming failure handling.
- 在 Protobuf 协议评审、版本兼容性检查或 gRPC 服务可靠性审计时使用。

## Workflow / 标准评审流程
1. **Lint Proto Messages / 检查 Proto 消息**: Call `lint_proto_messages` to verify `proto3` field numbers, duplicate tags, missing `*_UNSPECIFIED = 0` enum entries, and reserved-tag hygiene.
2. **Diff Wire Compatibility / 对比线协议兼容性**: Call `diff_proto_compat` between baseline and proposed schemas to catch deleted fields missing `reserved`, reused field numbers, and incompatible type changes.
3. **Audit gRPC Services / 审计 gRPC 服务**: Call `audit_grpc_services` to check explicit deadlines, bounded streaming errors, retryable status codes, and AIP-style pagination (`page_size`, `page_token`, `next_page_token`).
4. **Generate Review Checklist / 生成定制清单**: Call `generate_proto_checklist` tailored to unary vs streaming services.
5. **Render Sign-Off Report / 输出评审报告**: Call `render_grpc_review` to emit a Markdown API review report with `READY`, `CONDITIONAL`, or `BLOCKED` status.

## Review Rubric / 评审检查表
- [ ] **No tag reuse**: Removed field numbers and names are added to `reserved`.
- [ ] **Enum zero values**: Every enum starts with `<ENUM_NAME>_UNSPECIFIED = 0`.
- [ ] **Wire-compatible types**: No changing scalar wire families (e.g., `int32` <-> `string` or `bytes` <-> `message`).
- [ ] **Deadlines & cancellation**: Every RPC enforces a positive default deadline and propagates cancellation.
- [ ] **Standard pagination**: List RPCs expose `page_size` + `page_token` inputs and `next_page_token` outputs.

## Example / 调用示例
```json
{
  "tool": "diff_proto_compat",
  "args": {
    "message_name": "Order",
    "old_fields": [{"number": 1, "name": "id", "type": "string"}, {"number": 2, "name": "legacy_code", "type": "string"}],
    "new_fields": [{"number": 1, "name": "id", "type": "string"}, {"number": 3, "name": "status", "type": "string"}],
    "reserved_numbers": [2],
    "reserved_names": ["legacy_code"]
  }
}
```
