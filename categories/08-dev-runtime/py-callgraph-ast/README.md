# Python AST Call-Graph Builder (`py-callgraph-ast`)

Pure-Python AST intra-module call-graph builder, zero network calls, zero third-party dependencies.

纯 Python AST 模块内调用图构建器，零网络调用，零第三方依赖。

## Features / 功能特性

- **Intra-Module Call Extraction**: Tracks direct calls and `self.method()` calls across functions and class methods.
- **Direct & Mutual Recursion Detection**: Identifies self-recursive functions and multi-function call cycles via DFS.
- **Fan-In / Fan-Out Metrics**: Computes caller/callee counts and ranks hotspot orchestration functions.
- **Uncalled Helper Discovery**: Lists private/helper functions with zero incoming call edges (excluding specified entrypoints).
- **Mermaid Flowchart Export**: Generates a clean `flowchart LR` highlighting normal and recursive call edges.

## Tools / 工具列表

| Tool | Description / 说明 |
|------|--------------------|
| `build_call_graph` | Extract function nodes, caller-callee edges, and fan-in/fan-out statistics. |
| `detect_recursion` | Report direct self-recursion and indirect mutual-recursion cycles. |
| `find_uncalled_functions` | List functions with zero callers excluding explicit entrypoints and `test_*`. |
| `trace_call_chain` | Find all reachable downstream callees starting from a given function name. |
| `render_call_mermaid` | Export a Mermaid `flowchart LR` marking recursive cycle edges. |

## CLI Usage / 命令行用法

```bash
python -m src.py_callgraph_ast --list-tools
python -m src.py_callgraph_ast --tool detect_recursion --args '{"source": "def step_one(num):\n    return step_two(num)\ndef step_two(num):\n    return step_one(num - 1) if num > 0 else 0\n"}'
```

## Python API Example / Python API 示例

```python
from src import PLUGIN_ID, handle_tool

code = """
def main_flow(data):
    return helper(data)

def helper(data):
    return data
"""

res = handle_tool("build_call_graph", {"source": code})
assert res["ok"] is True
print(PLUGIN_ID, res["result"]["edge_count"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
