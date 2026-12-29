# SCIM Bulk Ops Validator / SCIM 2.0 批量操作校验器

Offline RFC 7644 SCIM 2.0 `/Bulk` request validator built with pure Python 3.12 stdlib (zero network calls).

纯 Python 3.12 标准库实现的离线 RFC 7644 SCIM 2.0 批量请求校验与回滚规划工具，零网络调用。

## Features / 核心特性

- **RFC 7644 schema & cap checks / 协议与上限校验**: Verifies `BulkRequest` schema URI, HTTP methods (`POST`/`PUT`/`PATCH`/`DELETE`), unique `bulkId` values, max operation counts, and byte-size ceilings.
- **Dependency resolution / 依赖拓扑排序**: Resolves `bulkId:<id>` references across payloads into a safe execution order.
- **Circular reference detection / 循环依赖检测**: Reports exact cycles and dangling `bulkId:` references before submission.
- **Partial-failure rollback planner / 部分失败回滚规划**: Emits compensating `DELETE` or restore actions in reverse execution order for succeeded ops.
- **Markdown report export / 报告导出**: Outputs clean bulk plan and validation summaries in Markdown.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `validate_bulk_request` | Validate SCIM Bulk schema, methods, unique bulkIds, and size/op caps. | 校验 SCIM 批量请求结构、方法、唯一 ID 与上限。 |
| `resolve_bulk_order` | Topologically order operations based on `bulkId:` references. | 基于 `bulkId:` 引用生成安全拓扑执行顺序。 |
| `detect_bulk_cycles` | Identify circular `bulkId:` references and unresolved pointers. | 检测循环 `bulkId:` 引用及悬空引用。 |
| `plan_partial_rollback` | Generate reverse-order compensating actions after a failed operation. | 为失败前的已执行操作生成逆序补偿回滚步骤。 |
| `render_bulk_report_markdown` | Render a concise Markdown summary of bulk validation and execution order. | 导出简洁的 Markdown 批量校验与顺序报告。 |

## CLI Usage / 命令行用法

```text
python src/scim_bulk_ops.py --list-tools
python src/scim_bulk_ops.py --tool validate_bulk_request --args '{"request":{"schemas":["urn:ietf:params:scim:api:messages:2.0:BulkRequest"],"Operations":[{"method":"POST","path":"/Users","bulkId":"u1","data":{"userName":"alice"}}]}}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

res = handle_tool(
    "validate_bulk_request",
    {
        "request": {
            "schemas": ["urn:ietf:params:scim:api:messages:2.0:BulkRequest"],
            "Operations": [{"method": "POST", "path": "/Users", "bulkId": "u1", "data": {"userName": "alice"}}],
        }
    },
)
print(res["ok"], res["result"]["valid"])
```

## License / 开源协议

MIT License - Copyright (c) 2026 SuperAI Open-Source Community.
