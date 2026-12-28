# Partial JSON Stream Parser / 流式残缺 JSON 预览解析器

Pure-Python 3.12 stdlib incremental parser for truncated or streamed LLM JSON token fragments, producing safe live-preview snapshots, completion progress, and stall diagnostics.
纯 Python 3.12 标准库流式残缺 JSON 解析器，支持逐片段安全闭合未完结字符串/数组/对象、计算补全进度并识别停滞异常。

- Homepage: <https://superai.fan/plugins/json-patch-stream>
- License: MIT

## Features / 核心功能

- **Safe Auto-Closing Preview**: Handles incomplete strings, dangling escapes, partial literals (`tru`, `fal`, `nul`), trailing commas, pending object keys without values, and nested unclosed braces/brackets.
  **安全自动闭合预览**：兼容未闭合字符串、悬空转义符、半截字面量、尾随逗号、无值键名与多层未闭合括号。
- **Progressive Replay Telemetry**: Replays a sequence of token chunks and emits per-chunk parsed snapshots, completion flags, and structural diffs (newly added keys/items).
  **渐进式回放统计**：回放分片序列并输出每步预览快照、完成度与新增字段差异。
- **Stall & Repetition Detection**: Flags repeated non-advancing chunks or stalled open-depth plateaus that indicate generation loops.
  **停滞与重复检测**：识别无进展重复分片与深度停滞异常。
- **Schema Completion Ratio**: Measures how many expected top-level/required keys have already materialized during streaming.
  **Schema 完成率**：根据目标 Schema 统计已出现的字段占比。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `parse_partial` | Auto-close and parse a truncated JSON prefix for safe live preview. |
| `replay_chunks` | Incrementally replay a list of JSON token chunks and emit snapshots plus deltas. |
| `measure_completion` | Compute field completion ratio of a partial JSON payload against target schema keys. |
| `detect_stream_stall` | Detect repeated or non-advancing chunks in a partial JSON stream. |

## CLI Usage / 命令行用法

```bash
python -m src.json_patch_stream --list-tools
python -m src.json_patch_stream --tool parse_partial --args '{"partial": "{\"title\": \"Hel", "expected_keys": ["title", "summary"]}'
```

## Python API Example / Python 调用示例

```python
from src.json_patch_stream import handle_tool

out = handle_tool("parse_partial", {"partial": '{"items": [1, 2, {"name": "a'})
print(out["ok"], out["result"]["parsed"], out["result"]["is_complete"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
