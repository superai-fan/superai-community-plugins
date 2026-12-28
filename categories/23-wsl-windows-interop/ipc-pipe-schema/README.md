# Cross-OS JSON-RPC & Stdio Framing Validator (`ipc-pipe-schema`)

跨系统 Stdio JSON-RPC 帧协议校验器 — pure Python 3.12 stdlib MCP plugin for validating MCP/LSP stdio transcripts across Windows and WSL.

## Overview / 简介

`ipc-pipe-schema` parses and validates newline-delimited (NDJSON) and `Content-Length` framed JSON-RPC 2.0 stdio transcripts offline. It detects UTF-8 byte-length mismatches caused by CRLF conversion or multibyte characters, missing header separators, malformed JSON, invalid `jsonrpc` version tags, duplicate request IDs, orphaned responses, and mutual `result`/`error` violations, and can re-frame messages cleanly.

本插件纯离线运行（零网络调用、零子进程），解析并校验跨 Windows 与 WSL 的换行分隔（NDJSON）和 `Content-Length` 帧格式的 JSON-RPC 2.0 Stdio 消息流，检测 CRLF 或多字节字符引发的长度漂移、重复请求 ID、孤立响应及非法字段，并支持重新封帧。

## MCP Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `validate_ndjson_stream` | Parse and validate newline-delimited JSON-RPC 2.0 stdio messages for CRLF, JSON errors, envelope rules, and ID pairing. | 校验换行分隔 JSON-RPC 2.0 Stdio 消息流中的 CRLF、JSON 错误、信封规范与 ID 配对。 |
| `validate_content_length_stream` | Parse `Content-Length` framed streams (LSP/MCP) and detect exact UTF-8 byte-length drift, bad headers, and truncated frames. | 校验 `Content-Length` 帧格式消息流，检测 UTF-8 字节长度漂移、非法头信息与截断帧。 |
| `check_id_pairing` | Match JSON-RPC request IDs against response IDs to report duplicates, unanswered requests, and orphan responses. | 匹配请求与响应 ID，报告重复 ID、未响应请求与孤立响应。 |
| `frame_jsonrpc_messages` | Encode a list of JSON-RPC 2.0 message objects into canonical `ndjson` (LF) or `content_length` (exact UTF-8 byte count) frames. | 将 JSON-RPC 2.0 消息对象列表编码为规范化的 `ndjson` 或 `content_length` 帧流。 |

## CLI Usage / 命令行用法

```bash
python -m src.ipc_pipe_schema --list-tools

python -m src.ipc_pipe_schema --tool validate_ndjson_stream --args '{"transcript": "{\"jsonrpc\":\"2.0\",\"id\":1,\"method\":\"ping\"}\n"}'

python -m src.ipc_pipe_schema --tool validate_content_length_stream --args '{"transcript": "Content-Length: 36\r\n\r\n{\"jsonrpc\":\"2.0\",\"id\":1,\"method\":\"a\"}"}'

python -m src.ipc_pipe_schema --tool check_id_pairing --args '{"messages": [{"jsonrpc": "2.0", "id": 1, "method": "ping"}, {"jsonrpc": "2.0", "id": 1, "result": {}}]}'

python -m src.ipc_pipe_schema --tool frame_jsonrpc_messages --args '{"messages": [{"jsonrpc": "2.0", "id": 1, "method": "ping"}], "framing": "content_length"}'
```
