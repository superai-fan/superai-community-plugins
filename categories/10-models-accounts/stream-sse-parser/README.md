# SSE Stream Delta Parser / SSE 流式分片解析器

Pure-Python 3.12 stdlib Server-Sent Events (SSE) reassembler and LLM delta normalizer for fragmented streaming payloads.
纯 Python 3.12 标准库 SSE 分片流解析与大模型增量归一化器，支持任意边界分片重组、工具调用拼接与流健康度审计。

- Homepage: <https://superai.fan/plugins/stream-sse-parser>
- License: MIT

## Features / 核心功能

- **Fragmented Chunk Parsing**: Handles arbitrary splits across `data:`, `event:`, `id:`, `retry:`, CRLF/LF boundaries, comment keepalives, and multi-line data fields.
  **任意分片解析**：支持跨行/跨字节边界拆分、CRLF/LF 混用、注释心跳与多行 `data:` 合并。
- **Multi-Provider Delta Reassembly**: Normalizes OpenAI chat-chunk, Anthropic content-block delta, and Gemini candidate payloads into unified text and tool-call buffers.
  **多服务商增量重组**：统一重组 OpenAI、Anthropic 与 Gemini 风格文本及工具调用增量。
- **Integrity & Health Diagnostics**: Detects malformed JSON chunks, unexpected EOF without done marker, sequence gaps in numeric IDs, and stream error frames.
  **流健康度诊断**：检测畸形 JSON 帧、缺失结束标记、数字 ID 跳号及错误事件。
- **SSE Encoding**: Formats structured events back into valid wire-ready SSE text blocks.
  **SSE 编码输出**：将事件列表序列化为标准 SSE 帧文本。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `parse_sse_chunks` | Parse raw SSE text or arbitrary fragmented chunk list into structured events. |
| `reassemble_llm_stream` | Parse SSE stream and reassemble OpenAI/Anthropic/Gemini text and tool-call deltas. |
| `audit_stream_health` | Check for malformed JSON frames, missing termination marker, ID gaps, and errors. |
| `encode_sse_events` | Serialize event dicts into canonical SSE wire format. |

## CLI Usage / 命令行用法

```bash
python -m src.stream_sse_parser --list-tools
python -m src.stream_sse_parser --tool reassemble_llm_stream --args '{"chunks": ["data: {\"choices\":[{\"delta\":{\"content\":\"Hi \"}}]}\n\n", "data: {\"choices\":[{\"delta\":{\"content\":\"there\"},\"finish_reason\":\"stop\"}]}\n\n", "data: [DONE]\n\n"]}'
```

## Python API Example / Python 调用示例

```python
from src.stream_sse_parser import handle_tool

out = handle_tool(
    "parse_sse_chunks",
    {"chunks": ["event: msg\nda", "ta: hello\n\n"]},
)
print(out["ok"], out["result"]["events"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
