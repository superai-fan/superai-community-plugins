# MCP Error Normalizer / MCP 错误码归一化器

Offline MCP JSON-RPC 2.0 error-code validator and retry classifier built with pure Python 3.12 stdlib and zero network calls.

基于纯 Python 3.12 标准库的离线 MCP JSON-RPC 2.0 错误码校验与重试分类插件，零网络依赖。

## Features / 核心功能

- Normalize JSON-RPC 2.0 standard errors (`-32700` to `-32603`), MCP server-defined codes (`-32000` to `-32099`), and custom application codes.
- Validate JSON-RPC 2.0 error response envelopes (`jsonrpc`, `id`, `error` vs `result`, types, and message hygiene).
- Infer retryability, exponential backoff schedules, severity, and actionable remediation hints from both error codes and message text.
- Classify batches of error payloads, summarize distributions, detect dominant failure classes, and recommend circuit-breaker actions.

- 支持归一化 JSON-RPC 2.0 标准错误码（`-32700` 至 `-32603`）、MCP 服务端错误码（`-32000` 至 `-32099`）及自定义错误码。
- 校验 JSON-RPC 2.0 错误响应信封结构（`jsonrpc`、`id`、`error` 与 `result` 互斥、字段类型与消息规范）。
- 结合错误码与错误文本推断是否可重试、指数退避参数、严重级别与修复建议。
- 批量分类错误样本，统计分布并给出主导故障类别与熔断策略建议。

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `normalize_error` | Normalize a single MCP JSON-RPC error object or envelope into canonical form with retryability and remediation hints. | 归一化单条 MCP JSON-RPC 错误对象或信封，输出重试标记、退避策略与修复提示。 |
| `validate_error_envelope` | Validate structural compliance of a JSON-RPC 2.0 error response envelope. | 校验 JSON-RPC 2.0 错误响应信封的结构合规性。 |
| `batch_classify_errors` | Aggregate and classify a batch of error payloads with retry storm risk and remediation priorities. | 批量分类错误负载，汇总分布、重试风暴风险与修复优先级。 |
| `list_error_codes` | List the built-in registry of standard JSON-RPC 2.0, MCP, and common server error codes. | 查询内置 JSON-RPC 2.0、MCP 与常见服务端错误码字典。 |

## CLI Usage / 命令行用法

```bash
python -m src.mcp_err_normalizer --list-tools
python -m src.mcp_err_normalizer --tool normalize_error --args '{"error": {"code": -32602, "message": "Missing required field: path"}}'
python -m src.mcp_err_normalizer --tool list_error_codes --args '{"retryable": true}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

resp = handle_tool(
    "normalize_error",
    {"error": {"code": -32603, "message": "Upstream timeout while calling tool"}},
)
assert resp["ok"] is True
print(resp["result"]["canonical_name"], resp["result"]["retryable"])
```

## License / 许可证

MIT License. Copyright (c) 2026 SuperAI Open-Source Community.
