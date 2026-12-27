# Hierarchical Agent Span Cost & Token Profiler / 多智能体调用树耗时与 Token 剖析器

`superai-agent-cost-trace` is a pure-stdlib MCP plugin for profiling nested multi-agent execution span trees, rolling up inclusive/exclusive latency, tokens, and USD cost, and identifying critical-path bottlenecks.

本插件为纯 Python 3.12 标准库实现的多智能体 Span 调用树剖析器，支持包含/独占耗时计算、Token 与成本逐层汇总、按智能体/模型分组归因及关键路径定位。

## Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `profile_spans` | Builds parent-child span trees and calculates inclusive/exclusive latency, token, and cost rollups per span. | 构建父子 Span 树，计算每个节点的含子节点与独占耗时、Token 及成本汇总。 |
| `find_critical_path` | Traces the highest-latency root-to-leaf path and identifies the top self-cost/self-latency hotspot spans. | 追踪耗时最高的根节点到叶节点关键路径，并定位独占耗时/成本热点。 |
| `breakdown_by_agent` | Aggregates exclusive tokens, USD cost, call counts, and latency by agent or model name. | 按智能体或模型维度聚合独占 Token、美元成本、调用次数与耗时占比。 |
| `render_flame_summary` | Renders a compact indented ASCII call-tree summary with latency/cost percentages for quick inspection. | 输出带耗时与成本百分比的紧凑 ASCII 缩进调用树摘要。 |

## CLI Usage / 命令行用法

```bash
python -m src.agent_cost_trace --list-tools
python -m src.agent_cost_trace --tool profile_spans --args '{"spans":[{"id":"root","parent":null,"agent":"coord","duration_ms":500,"tokens_in":100,"tokens_out":50,"cost_usd":0.01}]}'
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
