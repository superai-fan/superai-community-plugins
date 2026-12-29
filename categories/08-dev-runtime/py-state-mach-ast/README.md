# Python Implicit State Machine AST (`py-state-mach-ast`)

Pure-Python AST implicit state-machine extractor and `Enum` refactoring advisor, zero network calls, zero third-party dependencies.

纯 Python AST 隐式状态机提取与 `Enum` 重构顾问，零网络调用，零第三方依赖。

## Features / 功能特性

- **Boolean Flag Cluster Detection**: Finds classes juggling 3+ `self.is_*` / `self.has_*` / `self.*_done` boolean fields (`2^N` state-space blowup).
- **Guard & Assignment Tracking**: Extracts methods that read or mutate those boolean flags to discover implicit state transitions.
- **Explicit `Enum` Stub Generator**: Emits a clean `class <Model>State(Enum):` suggestion collapsing mutually exclusive flags.
- **Impossible-State Risk Score**: Computes `2^flag_count` theoretical state space vs observed flag combinations.
- **Mermaid State Diagram Export**: Renders observed transitions as a Mermaid `stateDiagram-v2` diagram.

## Tools / 工具列表

| Tool | Description / 说明 |
|------|--------------------|
| `detect_implicit_states` | Analyze Python classes for tangled boolean flags and compute state-space blowup. |
| `extract_flag_transitions` | Extract per-method reads and boolean mutations across discovered state flags. |
| `suggest_enum_refactor` | Emit explicit `Enum` class stubs replacing tangled boolean flag groups. |
| `score_state_complexity` | Rank classes by theoretical state count (`2^N`) and mutation coupling. |
| `render_state_mermaid` | Generate a Mermaid `stateDiagram-v2` summarizing observed state transitions. |

## CLI Usage / 命令行用法

```bash
python -m src.py_state_mach_ast --list-tools
python -m src.py_state_mach_ast --tool detect_implicit_states --args '{"source": "class Order:\n    def __init__(self):\n        self.is_paid = False\n        self.is_shipped = False\n        self.is_cancelled = False\n"}'
```

## Python API Example / Python API 示例

```python
from src import PLUGIN_ID, handle_tool

code = """
class JobRunner:
    def __init__(self):
        self.is_queued = True
        self.is_running = False
        self.is_done = False

    def start(self):
        self.is_queued = False
        self.is_running = True
"""

res = handle_tool("suggest_enum_refactor", {"source": code})
assert res["ok"] is True
print(PLUGIN_ID, res["result"]["suggestions"][0]["enum_stub"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
