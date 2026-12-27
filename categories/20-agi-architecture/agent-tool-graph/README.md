# Tool Input/Output Dataflow Type Matcher / 工具输入输出数据流类型衔接匹配器

`superai-agent-tool-graph` is a pure-stdlib MCP plugin for matching MCP tool output schemas to downstream input schemas, finding valid multi-tool pipelines via BFS, detecting adapter gaps, and rendering Mermaid dataflow diagrams.

本插件为纯 Python 3.12 标准库实现的工具数据流类型匹配器，支持上下游 Schema 兼容匹配、BFS 最短工具链搜索、缺失适配字段诊断及 Mermaid 流程图渲染。

## Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `match_compatible_edges` | Computes pairwise compatibility between tool `outputSchema` and downstream `inputSchema`, scoring exact/partial field matches. | 计算工具输出与下游输入 Schema 的两两兼容性，给出精确与部分匹配得分。 |
| `find_tool_chain` | Searches for the shortest compatible tool chain from a source tool to a target tool using BFS. | 使用 BFS 在工具数据流图中搜索从源工具到目标工具的最短兼容调用链。 |
| `find_adapter_gaps` | Lists missing required fields or type mismatches preventing two tools from chaining directly. | 诊断阻碍两个工具直接衔接的缺失必填字段与类型不匹配项。 |
| `render_dataflow_mermaid` | Renders compatible tool edges as a Mermaid flowchart annotated with matched field counts. | 将兼容数据流边渲染为标注匹配字段数的 Mermaid 流程图。 |

## CLI Usage / 命令行用法

```bash
python -m src.agent_tool_graph --list-tools
python -m src.agent_tool_graph --tool find_adapter_gaps --args '{"source_tool":{"name":"a","outputSchema":{"properties":{"x":{"type":"string"}}}},"target_tool":{"name":"b","inputSchema":{"required":["x","y"],"properties":{"x":{"type":"integer"},"y":{"type":"string"}}}}}'
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
