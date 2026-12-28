# HTTP Byte-Range Parser & Planner / HTTP 字节范围解析与规划器

Pure-Python 3.12 stdlib RFC 9110 HTTP `Range`, `Content-Range`, `Accept-Ranges`, and `If-Range` parser and response planner.
纯 Python 3.12 标准库 RFC 9110 HTTP 字节范围解析、可满足性判定与分片响应规划插件。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **RFC 9110 Header Parsing**: Parses `Range` (`bytes=0-99, 200-, -50`) and `Content-Range` (`bytes 0-99/1000` or `bytes */1000`) with strict validation.
  **标准响应头解析**：精准解析 `Range`（含开放与后缀范围）及 `Content-Range`。
- **206 vs 416 Satisfiability**: Resolves concrete inclusive `[start, end]` byte spans, coalesces overlapping/adjacent intervals, and detects unsatisfiable `416` responses.
  **206/416 判定与合并**：求解具体字节区间，自动合并重叠或相邻分片并识别 `416` 越界请求。
- **`If-Range` Validation**: Evaluates strong `ETag` or `Last-Modified` matching to decide between `206 Partial Content` and full `200 OK` fallback.
  **`If-Range` 校验**：校验强 `ETag` 或 `Last-Modified` 决定返回 `206` 还是回退全量 `200`。
- **Chunked Download Planning**: Slices large resource sizes into balanced `Range` header schedules for resumable parallel downloads.
  **断点续传分片规划**：将大文件拆解为均衡的 `Range` 请求计划。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `parse_range_header` | Parse an HTTP `Range` request header into raw byte range specs. |
| `parse_content_range` | Parse and validate an HTTP `Content-Range` response header. |
| `evaluate_range_request` | Resolve satisfiability (`200`, `206`, or `416`), coalesce overlaps, and build headers. |
| `check_if_range` | Evaluate `If-Range` strong ETag or HTTP-date match against current validators. |
| `plan_chunk_ranges` | Partition a resource byte length into resumable chunk `Range` headers. |

## CLI Usage / 命令行用法

```bash
python -m src.http_range_parser --list-tools
python -m src.http_range_parser --tool evaluate_range_request --args '{"range_header": "bytes=0-99, -50", "total_length": 500}'
```

## Python API Example / Python 调用示例

```python
from src.http_range_parser import handle_tool

out = handle_tool("evaluate_range_request", {"range_header": "bytes=0-99", "total_length": 1000})
print(out["ok"], out["result"]["status"], out["result"]["content_range"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
