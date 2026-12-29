# Provider Error Classifier / 模型错误映射与重试器

Pure-Python 3.12 stdlib classifier that normalizes HTTP and API error payloads from OpenAI, Anthropic, Gemini, and local inference servers into canonical codes, safe user-facing messages, and retry or fallback strategies.
纯 Python 3.12 标准库离线错误映射与重试策略引擎，将 OpenAI、Anthropic、Gemini 与本地推理服务的错误响应统一归类为标准错误码，解析 `Retry-After` 并输出安全提示与退避/回退建议。

- Homepage: <https://superai.fan/plugins/provider-error-map>
- License: MIT

## Features / 核心功能

- **Multi-Provider Normalization**: Classifies OpenAI, Anthropic, Gemini, and local-server payloads into canonical codes (`rate_limit`, `quota`, `context_overflow`, `auth`, `permission`, `model_not_found`, `timeout`, `safety`, `invalid_request`, `server_5xx`, `network_unreachable`, `unknown`).
  **多服务商归一化**：统一解析多种响应结构并映射到标准错误类别。
- **Retry-After Parsing**: Parses numeric second delays, HTTP-date timestamps (against an optional reference time), and provider-specific retry hints.
  **Retry-After 解析**：支持秒数、HTTP 日期以及响应体中的重试间隔字段解析。
- **Backoff & Fallback Planning**: Produces bounded exponential backoff schedules with deterministic jitter and recommends `retry`, `fallback`, `compact_context`, or `abort` actions.
  **退避与回退决策**：生成带确定性抖动的指数退避计划，并给出重试、切换模型、压缩上下文或终止建议。
- **Batch Incident Summary**: Aggregates error streams to spot dominant failure modes and compute safe error rates.
  **批量错误聚合**：统计错误码分布、可重试比例与主要故障类型。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `classify_error` | Normalize a single provider HTTP/API error payload into a canonical record. |
| `parse_retry_after` | Parse a `Retry-After` header (seconds or HTTP-date) into delay seconds. |
| `plan_retry_strategy` | Compute backoff schedule, jittered wait, and action for a classified error. |
| `batch_summarize_errors` | Classify a batch of error events and aggregate counts by code and provider. |
| `list_error_taxonomy` | Return the canonical error taxonomy with retryability and default actions. |

## CLI Usage / 命令行用法

```bash
python -m src.provider_error_map --list-tools
python -m src.provider_error_map --tool classify_error --args '{"provider": "openai", "status_code": 429, "headers": {"Retry-After": "12"}, "body": {"error": {"code": "rate_limit_exceeded", "message": "Rate limit reached"}}}'
```

## Python API Example / Python 调用示例

```python
from src.provider_error_map import handle_tool

out = handle_tool(
    "classify_error",
    {
        "provider": "anthropic",
        "status_code": 529,
        "body": {"error": {"type": "overloaded_error", "message": "Overloaded"}},
    },
)
print(out["ok"], out["result"]["canonical_code"], out["result"]["action"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
