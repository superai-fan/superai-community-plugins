# Agent Trace Auditor / 智能体执行轨迹审计器

Pure-Python 3.12 stdlib offline analyzer for agent execution traces (JSONL or span lists), surfacing latency/token/error breakdowns, retry loops, orphan spans, and context blowups.
纯 Python 3.12 标准库离线智能体执行轨迹分析器，支持 JSONL 与 Span 列表解析、延迟/Token/错误统计、重试循环与孤立节点检测及热点排序。

- Homepage: <https://superai.fan/plugins/agent-trace-audit>
- License: MIT

## Features / 核心功能

- **JSONL & Span Parsing**: Loads raw JSONL text or span arrays with line-level error recovery and normalized field extraction.
  **JSONL 与 Span 解析**：支持容错解析 JSONL 文本或 Span 对象数组。
- **Anomaly Detection**: Flags consecutive retry loops, redundant duplicate tool calls (same tool + args hash), orphan parent references, and sudden context token blowups.
  **异常模式检测**：识别连续重试循环、重复工具调用、孤立 Span 与上下文 Token 骤增。
- **Latency/Token Hotspots**: Ranks slowest and most token-heavy steps/tools with per-tool error rates and summary metrics.
  **延迟与 Token 热点**：按耗时、Token 消耗与错误率排序定位优化瓶颈。
- **Trace Comparison**: Compares two trace audits to surface latency, token, and error deltas.
  **轨迹对比**：对比优化前后两条轨迹的耗时、Token 与错误变化。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `audit_trace` | Parse and audit a JSONL trace or span list for metrics, anomalies, and hotspots. |
| `detect_anomalies` | Run focused loop, redundant-call, orphan-span, and context-blowup checks. |
| `summarize_tools` | Aggregate call counts, latencies, tokens, and error rates per tool name. |
| `compare_traces` | Compare two trace audit summaries and report efficiency deltas. |
| `parse_jsonl_trace` | Parse raw JSONL text into normalized span records with line-level errors. |

## CLI Usage / 命令行用法

```bash
python -m src.agent_trace_audit --list-tools
python -m src.agent_trace_audit --tool audit_trace --args '{"spans": [{"span_id": "s1", "name": "plan", "kind": "llm", "latency_ms": 420, "input_tokens": 500, "output_tokens": 120, "status": "ok"}]}'
```

## Python API Example / Python 调用示例

```python
from src.agent_trace_audit import handle_tool

out = handle_tool(
    "audit_trace",
    {"spans": [{"span_id": "1", "name": "search", "kind": "tool", "latency_ms": 180, "status": "ok"}]},
)
print(out["ok"], out["result"]["total_latency_ms"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
