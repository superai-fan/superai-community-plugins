# Stateful Multi-Agent Graph Compiler / 有状态多智能体图编排编译器

`superai-agent-graph-router` is a pure-stdlib MCP plugin for validating, simulating, analyzing, and rendering stateful multi-agent routing graphs.

本插件为纯 Python 3.12 标准库实现的 MCP 工具，用于有状态多智能体工作流图的结构校验、确定性断点仿真、可达性度量及 Mermaid 流程图渲染。

## Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `validate_graph` | Checks missing refs, duplicates, orphans, dead ends, bounded/unbounded cycles (Tarjan SCC), conditional fallback branches, and hop limits. | 校验节点引用、重复定义、孤立节点、死端、Tarjan SCC 环路（区分有界/无界环）、条件边默认分支与最大跳数。 |
| `simulate_graph` | Runs deterministic simulation with safe declarative conditions, state updates, `max_hops`/`max_visits` guards, and checkpoint resume. | 使用安全声明式条件进行确定性仿真，支持状态更新、跳数/访问次数上限保护以及断点续跑。 |
| `render_mermaid` | Renders the workflow graph (and optional simulation trace overlay) as a Mermaid flowchart with role-based shapes and subgraphs. | 输出带角色形状、子图分组与仿真轨迹高亮的 Mermaid 流程图。 |
| `compute_graph_metrics` | Computes BFS shortest paths, sink SCC traps, fan-in/fan-out hotspots, simple dominators, and structural risk score. | 计算 BFS 最短路径、无法到达终点的陷阱强连通分量、扇入/扇出热点、支配节点与结构风险分。 |

## CLI Usage / 命令行用法

```bash
python -m src.agent_graph_router --list-tools
python -m src.agent_graph_router --tool validate_graph --args '{"graph":{"entry":"start","nodes":[{"id":"start","type":"agent"},{"id":"end","type":"terminal"}],"edges":[{"source":"start","target":"end"}]}}'
python -m src.agent_graph_router --tool render_mermaid --args '{"graph":{"entry":"start","nodes":[{"id":"start","type":"agent"},{"id":"end","type":"terminal"}],"edges":[{"source":"start","target":"end"}]},"direction":"LR"}'
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
