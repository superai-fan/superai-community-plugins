# DAG Cost-Latency Frontier (`superai-dag-cost-frontier`)

Pure-stdlib workflow DAG Pareto-frontier optimizer balancing worker parallelism, makespan latency, and compute cost.

纯标准库工作流 DAG 成本与延迟帕累托前沿优化器，用于权衡并发工人数量、总耗时与计算成本。

## Features / 功能特性

- **DAG Makespan Simulation / DAG 耗时仿真**: List-schedules task graphs across candidate worker counts and computes makespan, idle ratio, and total billed cost.
- **Pareto Frontier Extraction / 帕累托前沿提取**: Filters dominated configurations so only optimal cost-vs-latency trade-offs remain.
- **Knee-Point Detection / 拐点检测**: Identifies the best diminishing-returns sweet spot using normalized perpendicular distance from the utopia chord.
- **Budget & SLA Selection / 预算与 SLA 选型**: Picks the cheapest feasible configuration within a deadline or the fastest within a cost cap.
- **Sweep Config Comparison / 配置对比**: Benchmarks custom worker tiers or instance unit prices side by side.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `simulate_dag_config` | Schedule a DAG for one worker/pricing config | 对单组并发与单价配置进行 DAG 调度仿真 |
| `compute_pareto_frontier` | Extract non-dominated cost/makespan frontier | 提取成本与耗时非支配帕累托前沿 |
| `find_knee_point` | Locate the best trade-off knee on the frontier | 在前沿上定位最佳性价比拐点 |
| `select_within_constraints` | Pick best config under max_cost or max_makespan | 在成本或时限约束下选择最优配置 |
| `compare_tier_profiles` | Compare named worker-tier profiles on a DAG | 对比命名规格档位在 DAG 上的表现 |

## CLI Usage / 命令行用法

```text
python -m src.dag_cost_frontier --list-tools
python -m src.dag_cost_frontier --tool compute_pareto_frontier --args '{"tasks":[{"id":"a","duration_sec":10},{"id":"b","duration_sec":10}],"worker_counts":[1,2,4]}'
```

## Python API Example / Python 调用示例

```python
from dag_cost_frontier import handle_tool

tasks = [
    {"id": "extract", "duration_sec": 30},
    {"id": "shard_a", "duration_sec": 60, "deps": ["extract"]},
    {"id": "shard_b", "duration_sec": 60, "deps": ["extract"]},
    {"id": "merge", "duration_sec": 20, "deps": ["shard_a", "shard_b"]},
]
res = handle_tool("find_knee_point", {"tasks": tasks, "worker_counts": [1, 2, 3, 4]})
print(res["result"]["knee"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
