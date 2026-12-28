# gRPC & Protobuf API Review Skill / gRPC 与 Protobuf 接口评审技能包

Offline gRPC and Protobuf API design-review skill built with pure Python 3.12 stdlib and zero network calls.

基于纯 Python 3.12 标准库的离线 gRPC 与 Protobuf 接口设计评审技能包，零网络调用，覆盖字段编号与 reserved 保留标签审计、枚举零值规范、流式错误处理、超时与分页检查及线协议向后兼容性对比。

## Features / 核心特性
- **Proto message linter**: Validate field numbering (`1..536870911`), internal reserved range (`19000..19999`), duplicates, naming casing, and enum `*_UNSPECIFIED = 0` values.
- **Wire-compat differ**: Detect reused tags, removed fields missing `reserved`, and breaking wire-type changes between schema versions.
- **Service design auditor**: Check default deadlines, streaming error boundaries, keepalive/max-message caps, and standard pagination fields.
- **Tailored checklist**: Emit a checklist scoped to unary and/or streaming gRPC services.
- **Markdown sign-off report**: Combine findings into an API governance gate report.

## Tools / 工具列表
| Tool | Description |
| --- | --- |
| `lint_proto_messages` | Lint Protobuf message and enum specs for tag hygiene and naming conventions. |
| `diff_proto_compat` | Check wire backward compatibility between baseline and proposed message fields. |
| `audit_grpc_services` | Audit gRPC RPCs for deadlines, streaming error handling, and pagination patterns. |
| `generate_proto_checklist` | Generate a tailored Protobuf/gRPC review checklist for the service profile. |
| `render_grpc_review` | Render a Markdown gRPC/Protobuf API design-review report. |

## CLI Usage / 命令行用法
```text
python -m src.grpc_api_skill --list-tools
python -m src.grpc_api_skill --tool diff_proto_compat --args '{"message_name":"Item","old_fields":[{"number":1,"name":"id","type":"string"}],"new_fields":[{"number":1,"name":"id","type":"string"}]}'
```

## Python API / Python 调用示例
```python
from src.grpc_api_skill import handle_tool

res = handle_tool(
    "audit_grpc_services",
    {"rpcs": [{"name": "ListOrders", "kind": "unary", "deadline_ms": 2000, "is_list": True, "has_page_size": True, "has_page_token": True, "has_next_page_token": True}]},
)
print(res["result"]["status"])
```

## License / 许可证
MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
