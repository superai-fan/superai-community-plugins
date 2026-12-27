# Finite-State-Machine Agent Workflow Guard (`superai-agent-state-guard`)

**English** | Pure Python 3.12 stdlib MCP plugin that validates agent finite-state-machine (FSM) definitions for unreachable states, non-terminal dead-ends, missing terminal paths, and ambiguous transitions, and simulates guarded event traces deterministically.

**中文** | 纯 Python 3.12 标准库 MCP 插件，用于校验智能体有限状态机（FSM）的不可达状态、非终态死胡同、终态可达性与歧义转移，并支持带守卫条件的事件流转模拟与 Mermaid 状态图渲染。

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `validate_fsm_spec` | Check reachability, dead-ends, terminal paths, and conflicts / 校验可达性、死胡同、终态路径与转移冲突 |
| `simulate_fsm_trace` | Replay event sequence checking allowed transitions & guards / 按守卫条件回放事件序列并校验合法性 |
| `compute_allowed_events` | List valid next events and target states from current state / 查询当前状态允许触发的事件与目标状态 |
| `render_fsm_mermaid` | Export FSM definition as a Mermaid `stateDiagram-v2` graph / 导出 Mermaid `stateDiagram-v2` 状态图 |

## CLI Usage / 命令行用法

```bash
python -m src.agent_state_guard --list-tools
python -m src.agent_state_guard --tool validate_fsm_spec --args '{"fsm":{"initial":"idle","terminals":["done"],"states":["idle","run","done"],"transitions":[{"from":"idle","event":"start","to":"run"},{"from":"run","event":"finish","to":"done"}]}}'
```
