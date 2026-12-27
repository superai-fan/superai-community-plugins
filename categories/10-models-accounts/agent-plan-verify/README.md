# Agent Plan DAG Verifier / 智能体计划 DAG 校验器

Offline pre-execution agent task-plan verifier built with pure Python 3.12 stdlib and zero network calls.

基于纯 Python 3.12 标准库的离线执行前智能体任务计划 DAG 校验插件，零网络依赖。

## Features / 核心功能

- Validate task-plan DAGs for missing dependencies, duplicate IDs, circular links, and unreachable goals.
- Simulate precondition-to-effect state progression from initial facts to confirm every step and goal is satisfied.
- Audit rollback/compensation coverage on every step marked with side effects (`side_effect: true`).
- Check total cost, token, and critical-path duration budgets before allowing autonomous execution.

- 校验任务计划 DAG 的依赖完整性、重复 ID、环路与目标可达性。
- 从初始状态出发仿真前置条件与效果状态链，验证所有步骤及最终目标均可满足。
- 审计标记有副作用（`side_effect: true`）的步骤是否具备回滚或补偿动作。
- 在自动执行前校验总成本、Token 及关键路径耗时预算。

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `verify_plan_dag` | Check dependencies, cycles, topological order, and goal reachability. | 校验依赖、环路、拓扑顺序与目标覆盖率。 |
| `simulate_plan_state` | Replay preconditions and effects to verify symbolic state validity. | 回放前置条件与效果状态转移，定位不满足条件。 |
| `audit_rollback_coverage` | Flag side-effecting steps lacking rollback or compensation handlers. | 审计有副作用步骤的回滚/补偿覆盖率。 |
| `check_plan_budget` | Compare sequential cost, tokens, and critical-path duration against caps. | 校验总成本、Token 与关键路径耗时是否超限。 |

## CLI Usage / 命令行用法

```bash
python -m src.agent_plan_verify --list-tools
python -m src.agent_plan_verify --tool verify_plan_dag --args '{"tasks": [{"id": "t1", "effects": ["ready"]}], "goals": ["ready"]}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

res = handle_tool(
    "simulate_plan_state",
    {
        "initial_facts": ["auth_ok"],
        "goals": ["deployed"],
        "tasks": [
            {"id": "build", "preconditions": ["auth_ok"], "effects": ["artifact_built"]},
            {"id": "deploy", "depends_on": ["build"], "preconditions": ["artifact_built"], "effects": ["deployed"]},
        ],
    },
)
assert res["ok"] is True
print(res["result"]["goals_satisfied"])
```

## License / 许可证

MIT License. Copyright (c) 2026 SuperAI Open-Source Community.
