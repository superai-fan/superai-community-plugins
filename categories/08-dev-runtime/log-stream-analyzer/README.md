# Log Stream Analyzer / 日志流分析与异常聚合器

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](https://github.com/superai-fan)

- **Plugin ID**: `superai-log-stream-analyzer`
- **Category**: `开发与运行时`
- **Execution Mode**: `local_bridge`
- **Compatibility**: `superai`, `mcp`, `dsh`
- **Homepage**: [https://superai.fan/plugins/log-stream-analyzer](https://superai.fan/plugins/log-stream-analyzer)

## Overview / 概述

**Log Stream Analyzer** is a pure Python 3.12 stdlib parser and analyzer for structured JSONL, syslog, and plain timestamped log streams. It computes level/error frequencies, groups multiline stack traces, detects error-rate anomaly spikes, and renders highlighted Markdown summaries.

**日志流分析与异常聚合器**是一款纯 Python 3.12 标准库日志诊断工具，支持 JSONL、Syslog 与纯文本时间戳日志，提供级别与错误签名统计、多行堆栈聚合、错误峰值突变检测与高亮 Markdown 摘要渲染。

## Features / 核心功能

- Mixed-format parsing: JSON lines, syslog (`RFC 3164` style), plain timestamped logs, and bracketed severity lines.
- Normalized error signature aggregation (masks UUIDs, hex values, and numeric IDs).
- Multiline stack-trace attachment and grouping by exception type and top frame.
- Time-bucketed z-score anomaly spike detection.
- Highlighted Markdown report renderer with severity badges.

## MCP / DSH / SuperAI Tools

| Tool Name | Purpose |
|---|---|
| `analyze_log_stream` | Parse logs and return level counts, top errors, stack groups, and spikes. |
| `group_stack_traces` | Extract and cluster multiline stack traces by exception type and frame. |
| `render_log_summary` | Output a highlighted Markdown diagnostic report. |

## CLI Usage / 命令行用法

```bash
python src/log_stream_analyzer.py --list-tools
python src/log_stream_analyzer.py --tool analyze_log_stream --args '{"log_text":"2026-03-01T12:00:00Z ERROR api: timeout 123"}'
```

## Python API Example / Python 调用示例

```python
from src.log_stream_analyzer import handle_tool

logs = "2026-03-01T10:00:00Z INFO app: started\n2026-03-01T10:00:05Z ERROR app: failed id=42"
res = handle_tool("render_log_summary", {"log_text": logs})
print(res["result"]["markdown"])
```

## License / 许可证

Released under the MIT License. Maintained by the [SuperAI Open-Source Community](https://github.com/superai-fan) ([https://superai.fan](https://superai.fan)).
