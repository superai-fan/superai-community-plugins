# Agent Handoff Spec Validator / 多智能体交接契约校验器

Offline multi-agent delegation contract validator built with pure Python 3.12 stdlib and zero network calls.

基于纯 Python 3.12 标准库的离线多智能体委派交接契约校验插件，零网络依赖。

## Features / 核心功能

- Validate allowed handoff graphs for unreachable agents, dead-end nodes, undeclared targets, and missing terminal paths.
- Enforce per-edge payload contracts (required fields, expected types, forbidden keys) and loop-depth caps on live handoffs.
- Simulate multi-hop delegation traces to catch disallowed transitions, cycles, and depth overflow before execution.
- Audit escalation coverage across every non-terminal agent role to ensure fallback human/supervisor routing exists.

- 校验多智能体交接拓扑，发现不可达节点、死胡同、未声明目标与缺少终止路径的问题。
- 在单次交接时强制校验载荷契约（必填字段、字段类型、禁用键）与最大循环深度。
- 仿真多跳委派轨迹，提前拦截非法跳转、死循环与深度越界。
- 审计各非终止角色的升级路径覆盖率，确保异常可升级至监督者或人工节点。

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `validate_handoff_graph` | Audit topology for reachability, dead ends, cycles, and terminal paths. | 审计交接拓扑的可达性、死胡同、环路与终止路径。 |
| `check_handoff_step` | Validate one runtime handoff edge against allowed edges, payload schema, and depth cap. | 校验单步交接是否符合白名单边、载荷结构与深度上限。 |
| `simulate_delegation_path` | Replay a sequence of handoffs and report policy violations and depth stats. | 回放委派序列并输出违规项与深度统计。 |
| `audit_escalation_coverage` | Check whether every non-terminal agent can reach an escalation or terminal sink. | 检查所有非终止智能体是否均具备升级或终止出口。 |

## CLI Usage / 命令行用法

```bash
python -m src.agent_handoff_spec --list-tools
python -m src.agent_handoff_spec --tool check_handoff_step --args '{"spec": {"edges": [{"from": "triage", "to": "solver"}]}, "from_agent": "triage", "to_agent": "solver", "payload": {"task": "fix"}, "depth": 1}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

spec = {
    "entry_agent": "router",
    "terminal_agents": ["responder"],
    "agents": [{"id": "router"}, {"id": "worker"}, {"id": "responder"}],
    "edges": [
        {"from": "router", "to": "worker"},
        {"from": "worker", "to": "responder"},
    ],
}
res = handle_tool("validate_handoff_graph", {"spec": spec})
assert res["ok"] is True
print(res["result"]["valid"], res["result"]["dead_ends"])
```

## License / 许可证

MIT License. Copyright (c) 2026 SuperAI Open-Source Community.
