# HAR Performance Inspector / HAR 性能分析器

Pure-Python 3.12 stdlib offline HTTP Archive (HAR 1.2) performance analyzer.
纯 Python 3.12 标准库离线 HTTP Archive（HAR 1.2）性能分析插件。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Summary & Breakdown**: Parses HAR 1.2 entries, computes transfer and decoded payload sizes, MIME-type breakdowns, HTTP status classes, and aggregate timing phases.
  **摘要与资源构成**：解析 HAR 1.2 请求条目，统计传输与解压体积、MIME 类型占比、状态码分布及各阶段耗时。
- **Timing Waterfall**: Builds normalized waterfall timelines covering DNS, connect, TLS, wait (TTFB), and receive phases.
  **请求瀑布图**：生成归一化时间线，拆解 DNS、建连、TLS、TTFB 等待与接收耗时。
- **Performance Audit**: Detects slow TTFB, large payloads, duplicate requests, render-blocking assets, uncached static resources, missing compression, redirects, and errors.
  **性能审计**：识别慢 TTFB、大体积资源、重复请求、渲染阻塞资源、未缓存静态资产、缺失压缩、重定向与错误。
- **Regression Diff**: Compares two HAR captures to highlight latency, TTFB, payload, request count, and URL-level regressions.
  **回归对比**：对比基线与候选两次抓包，定位耗时、TTFB、体积、请求数及单 URL 回归项。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `parse_har_summary` | Parse HAR 1.2 data and return summary metrics, MIME breakdown, and timing totals. |
| `build_waterfall` | Compute normalized waterfall segments sorted by start time or duration. |
| `audit_har_performance` | Detect slow TTFB, large payloads, duplicates, caching, compression, and blocking issues. |
| `find_slowest_requests` | Rank the slowest or largest requests with timing and host details. |
| `diff_har_captures` | Diff baseline and candidate HAR captures for performance regressions. |

## CLI Usage / 命令行用法

```bash
python -m src.har_perf_inspector --list-tools
python -m src.har_perf_inspector --tool audit_har_performance --args '{"har": {"log": {"version": "1.2", "entries": []}}}'
```

## Python API Example / Python 调用示例

```python
from src.har_perf_inspector import handle_tool

out = handle_tool("parse_har_summary", {"har": {"log": {"version": "1.2", "entries": []}}})
print(out["ok"], out["result"]["entry_count"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
