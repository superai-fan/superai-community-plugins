# FSM & Petri-Net Workflow Verifier (`superai-saga-state-verify`)

Pure-stdlib formal-verification helper for workflow finite state machines (FSM) and bounded Petri-net-lite transition graphs.

纯标准库工作流有限状态机（FSM）与轻量 Petri 网形式化验证工具，检测死锁、活锁、不可达终态与有界性。

## Features / 功能特性

- **FSM Verification / 状态机验证**: Finds unreachable states, dead-end non-terminal deadlocks, unreachable terminals, and livelock SCC loops with no exit to completion.
- **Safety Invariant Trace Check / 安全不变式校验**: Replays event sequences and flags forbidden states, invalid transitions, or incomplete final states.
- **Petri-Net Reachability & Boundedness / Petri 网可达与有界性**: Explores marking graphs up to a step bound to detect dead markings and unbounded token accumulation.
- **Cycle & Trap Finder / 环与陷阱检测**: Uses strongly connected components (Tarjan-style) to highlight absorbing non-terminal traps.
- **Workflow Readiness Audit / 就绪度审计**: Grades FSM models against deadlock, livelock, and reachability criteria.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `verify_fsm` | Check reachability, deadlocks, livelocks, terminals | 校验状态可达性、死锁、活锁与终态 |
| `check_trace_invariant` | Replay event trace against forbidden states | 回放事件轨迹并校验禁用状态不变式 |
| `verify_petri_net` | Explore bounded Petri-net markings and deadlocks | 探索有界 Petri 网标识图与死锁 |
| `find_trap_sccs` | Detect absorbing non-terminal cycles in FSM | 检测状态机中的非终态吸收环 |
| `audit_fsm_readiness` | Score FSM workflow reliability and hygiene | 评估 FSM 工作流可靠性与规范度 |

## CLI Usage / 命令行用法

```text
python -m src.saga_state_verify --list-tools
python -m src.saga_state_verify --tool verify_fsm --args '{"initial":"init","terminals":["done"],"transitions":[{"from":"init","to":"done","event":"finish"}]}'
```

## Python API Example / Python 调用示例

```python
from saga_state_verify import handle_tool

fsm = {
    "initial": "created",
    "terminals": ["paid", "cancelled"],
    "transitions": [
        {"from": "created", "to": "paid", "event": "pay"},
        {"from": "created", "to": "cancelled", "event": "cancel"},
    ],
}
print(handle_tool("verify_fsm", fsm)["result"]["valid"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
