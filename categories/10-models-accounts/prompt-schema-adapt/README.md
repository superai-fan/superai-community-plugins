# Prompt Schema Adapter / 多厂商提示词与工具调用协议适配器

**ID:** `superai-prompt-schema-adapt`  
**Category:** 模型与账号接入  
**Execution Mode:** `cloud_mcp`  
**Compat:** `superai`, `mcp`, `SuperAI`  
**License:** MIT

## Overview / 简介

Prompt Schema Adapter translates chat messages, system instructions, tool declarations, tool calls, tool results, and sampling parameters between OpenAI-style, Anthropic-style, Gemini-style, and normalized JSON schemas. Every translation clamps out-of-range parameters to target provider limits and performs safety validation.

多厂商提示词与工具调用协议适配器在 OpenAI、Anthropic、Gemini 与归一化 JSON Schema 之间双向转换对话消息、系统提示、工具定义、工具调用与工具返回值，并自动裁剪越界参数与执行安全校验。

## Features / 核心特性

- **Bidirectional translation / 双向转换**: Converts cleanly via a canonical intermediate representation (`openai` ↔ `anthropic` ↔ `gemini` ↔ `normalized`).
- **Tool-call preservation / 工具调用保真**: Maps tool definitions, tool call IDs/names/arguments, and tool results consistently.
- **Parameter clamping / 参数裁剪**: Clamps `temperature`, `top_p`, `max_tokens`, `top_k`, and `stop` counts to provider limits and records adjustments.
- **Safety validation / 安全校验**: Detects control characters, oversized message budgets, empty payloads, invalid roles, and excessive tool declarations.

## Tool Specs / 工具接口 (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `translate_payload` | Translate a request payload between `openai`, `anthropic`, `gemini`, and `normalized` schemas. |
| `validate_payload` | Validate a provider payload for schema correctness, parameter bounds, and safety constraints. |
| `list_provider_limits` | Inspect parameter clamping ranges and capabilities per provider schema. |

## CLI Usage / 命令行用法

```text
python src/prompt_schema_adapt.py --list-tools
python src/prompt_schema_adapt.py --tool translate_payload --args '{"source_format":"openai","target_format":"anthropic","payload":{"model":"demo","messages":[{"role":"system","content":"Be concise"},{"role":"user","content":"Hello"}],"temperature":1.8}}'
```

## Python API Example / Python 调用示例

```python
from src.prompt_schema_adapt import handle_tool

res = handle_tool(
    "translate_payload",
    {
        "source_format": "openai",
        "target_format": "gemini",
        "payload": {
            "messages": [{"role": "system", "content": "Help"}, {"role": "user", "content": "Hi"}],
            "temperature": 0.7,
        },
    },
)
assert res["ok"] is True
assert "contents" in res["result"]["payload"]
```

## Links & License / 链接与许可证

- Portal: <https://superai.fan>
- Source: <https://github.com/superai-fan>
- License: MIT (`Copyright (c) 2026 SuperAI Open-Source Community`)
