# Dialogue Branch QA / 对话流程分支图质检器

Pure-Python 3.12 stdlib chatbot and IVR dialog flow graph validator, loop detector, coverage analyzer, and path simulator.
纯 Python 3.12 标准库聊天机器人与 IVR 对话流程图质检、循环检测、路径深度分析与模拟插件。

- Homepage: <https://superai.fan/plugins/dialogue-branch-qa>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Structural Graph Validation**: Checks start node existence, broken edge targets, unreachable states, dead-end non-terminal nodes, and missing fallback edges on prompt/menu nodes.
  **结构完整性校验**：检测起始节点缺失、悬空跳转、不可达状态、非终态死胡同与缺失兜底分支。
- **Infinite Loop Detection**: Identifies directed cycles lacking any exit edge to a terminal state (traps) versus retry-bounded loops.
  **无限循环检测**：识别无法抵达终态的死循环陷阱与受控重试环。
- **Depth & Coverage Metrics**: Computes BFS shortest depths, max simple path depth, branching factor, and terminal reachability ratio.
  **路径深度与覆盖率**：统计最短/最长路径深度、分支因子与终态可达率。
- **Traversal Simulation & Report**: Simulates user input sequences step-by-step and renders Markdown or JSON QA reports.
  **路径模拟与报告导出**：按输入序列模拟流转轨迹并输出 Markdown 或 JSON 质检报告。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `audit_dialogue_graph` | Validate nodes/edges for unreachable states, dead ends, broken targets, loops, and missing fallbacks. |
| `detect_prompt_loops` | Detect cycles and classify trap loops vs loops with terminal escape paths. |
| `compute_path_metrics` | Compute shortest/longest depths, branching factor, and terminal reachability. |
| `simulate_dialogue_path` | Replay a sequence of user intents/inputs through the graph from the start node. |
| `render_flow_qa_report` | Render a graph audit result as Markdown or JSON. |

## CLI Usage / 命令行用法

```bash
python -m src.dialogue_branch_qa --list-tools
python -m src.dialogue_branch_qa --tool audit_dialogue_graph --args '{"start": "start", "nodes": [{"id": "start", "type": "prompt", "edges": [{"intent": "hi", "target": "end"}]}, {"id": "end", "type": "end"}]}'
```

## Python API Example / Python 调用示例

```python
from src.dialogue_branch_qa import handle_tool

out = handle_tool(
    "audit_dialogue_graph",
    {
        "start": "greet",
        "nodes": [
            {"id": "greet", "type": "prompt", "fallback": "fallback", "edges": [{"intent": "billing", "target": "done"}]},
            {"id": "fallback", "type": "handoff"},
            {"id": "done", "type": "end"},
        ],
    },
)
print(out["ok"], out["result"]["passed"], out["result"]["health_score"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
