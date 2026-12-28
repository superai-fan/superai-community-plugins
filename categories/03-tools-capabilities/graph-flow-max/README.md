# Graph Flow Max / 网络最大流与最小割求解器

Pure-Python network-flow optimization toolkit implementing Edmonds-Karp max-flow with augmenting-path traces, Dinic level-graph max-flow, minimum s-t cut extraction, multi-source/sink reductions, and successive-shortest-path min-cost max-flow.

纯 Python 网络流优化工具箱，实现 Edmonds-Karp 最大流（附增广路径追踪）、Dinic 分层图最大流、最小割瓶颈边提取、多源多汇网络求解以及最小费用最大流算法。

## Features / 核心功能

- **Max Flow (`max_flow`)**: Compute exact max flow via `edmonds_karp` (with augmenting path log) or `dinic`, returning per-edge utilization and flow conservation check.
- **Min Cut (`min_cut`)**: Extract reachable S-side and T-side node partitions plus exact bottleneck cut edges summing to max flow.
- **Min-Cost Max-Flow (`min_cost_flow`)**: Successive shortest augmenting paths (Bellman-Ford) minimizing total flow cost with optional target flow cap.
- **Multi-Source/Sink (`multi_source_flow`)**: Automatically wraps multiple sources and sinks with virtual super-nodes and returns aggregate throughput.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `max_flow` | Edmonds-Karp or Dinic max-flow with edge flows | Edmonds-Karp/Dinic 最大流与边流量 |
| `min_cut` | Extract minimum s-t cut partitions and bottleneck edges | 提取最小割节点划分与瓶颈割边 |
| `min_cost_flow` | Min-cost max-flow (or target-flow) optimization | 最小费用最大流/定额流求解 |
| `multi_source_flow` | Multi-source, multi-sink maximum throughput | 多源多汇网络最大吞吐求解 |

## CLI Usage / 命令行用法

```bash
python -m src.graph_flow_max --list-tools
python -m src.graph_flow_max --tool max_flow --args '{"source":"S","sink":"T","edges":[{"from":"S","to":"A","capacity":10},{"from":"A","to":"T","capacity":7}]}'
```

## Python API Example / Python 调用示例

```python
from src.graph_flow_max import handle_tool

res = handle_tool(
    "min_cut",
    {"source": "S", "sink": "T", "edges": [{"from": "S", "to": "A", "capacity": 5}, {"from": "A", "to": "T", "capacity": 3}]},
)
print(res["result"]["cut_value"])  # 3.0
```

## License / 许可证

MIT License. Copyright (c) 2026 SuperAI Open-Source Community.
