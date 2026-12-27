# RCPSP Workflow Resource Planner (`superai-dag-resource-opt`)

Pure-stdlib Resource-Constrained Project Scheduling (RCPSP-lite) planner for workflow DAGs competing over GPU, DB-connection, and worker-slot pools.

纯标准库资源受限项目调度（RCPSP-lite）规划器，用于在 GPU、数据库连接与并发槽位等资源池约束下最小化 DAG 总耗时。

## Features / 功能特性

- **RCPSP Serial Schedule Generation / 资源受限调度**: Assigns earliest feasible start times honoring both precedence dependencies and multi-dimensional resource capacities.
- **Priority Rule Comparison / 启发式规则对比**: Compares `critical_path`, `shortest_first`, and `most_demanding` dispatch heuristics to minimize makespan.
- **Pool Bottleneck Analysis / 资源池瓶颈分析**: Reports per-pool peak utilization, saturation ticks, and the primary bottleneck resource.
- **What-If Capacity Upgrade / 扩容增益评估**: Evaluates makespan reduction from adding units to individual resource pools.
- **Feasibility Audit / 可行性审计**: Detects tasks demanding more units than total pool capacity and cyclic DAG dependencies.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `schedule_rcpsp` | Schedule a DAG under resource pool capacities | 在资源池容量约束下调度 DAG |
| `compare_priority_rules` | Compare critical_path/shortest/most_demanding | 对比三种优先级启发式调度规则 |
| `analyze_pool_utilization` | Compute per-pool peak usage and bottleneck | 计算各资源池峰值利用率与瓶颈 |
| `suggest_capacity_upgrade` | Evaluate +1 unit upgrade speedup per pool | 评估各资源池扩容 1 单位的加速比 |
| `audit_resource_plan` | Validate capacities, cycles, and overload risk | 校验资源容量、环路与过载风险 |

## CLI Usage / 命令行用法

```text
python -m src.dag_resource_opt --list-tools
python -m src.dag_resource_opt --tool schedule_rcpsp --args '{"tasks":[{"id":"a","duration":5,"requires":{"gpu":1}}],"capacities":{"gpu":1}}'
```

## Python API Example / Python 调用示例

```python
from dag_resource_opt import handle_tool

tasks = [
    {"id": "train_a", "duration": 10, "requires": {"gpu": 1}},
    {"id": "train_b", "duration": 8, "requires": {"gpu": 1}},
    {"id": "eval", "duration": 4, "deps": ["train_a", "train_b"], "requires": {"cpu": 1}},
]
print(handle_tool("schedule_rcpsp", {"tasks": tasks, "capacities": {"gpu": 1, "cpu": 2}})["result"]["makespan"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
