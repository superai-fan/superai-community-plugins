# Tool-Call Latency, Retry & Error Tree (`superai-agent-tool-trace`)

**English** | Pure Python 3.12 stdlib MCP plugin that parses nested agent tool-call span trees, computes per-tool p50/p95 latencies, error rates, and retry amplification factors, and traces critical-path failure/latency hotspots.

**中文** | 纯 Python 3.12 标准库 MCP 插件，解析嵌套智能体工具调用 Span 树，计算各工具 p50/p95 延迟、错误率与重试放大系数，并定位关键路径与失败根因链路。

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `profile_tool_spans` | Compute per-tool call count, error rate, and p50/p95 latency / 统计单工具调用量、错误率与 p50/p95 延迟 |
| `build_call_tree` | Reconstruct parent-child span tree with self vs total time / 重建父子调用树并区分自身耗时与总耗时 |
| `analyze_retry_amplification` | Measure retry overhead and error-recovery waste ratio / 计算重试放大倍数与失败恢复耗时占比 |
| `find_hotspot_chains` | Extract root-to-leaf critical latency and failing chains / 提取从根到叶的关键耗时链与失败根因链 |

## CLI Usage / 命令行用法

```bash
python -m src.agent_tool_trace --list-tools
python -m src.agent_tool_trace --tool profile_tool_spans --args '{"spans":[{"id":"s1","tool":"search","latency_ms":120,"status":"ok"}]}'
```
