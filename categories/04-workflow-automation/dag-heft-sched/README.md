# HEFT Heterogeneous DAG Scheduler (`superai-dag-heft-sched`)

Pure-stdlib implementation of Heterogeneous Earliest Finish Time (HEFT) scheduling across heterogeneous compute workers (CPU, GPU, IO).

纯标准库 HEFT（异构最早完成时间）DAG 调度器，支持在 CPU/GPU/IO 等异构工作节点上基于向上秩与通信开销优化总耗时。

## Features / 功能特性

- **Upward Rank Computation / 向上秩计算**: Computes average compute + average edge communication cost upward rank for every DAG node.
- **HEFT EFT Placement / 最早完成时间分配**: Assigns each task in descending rank order to the worker minimizing finish time (zero transfer cost when colocated on the same worker).
- **Speedup & Efficiency Metrics / 加速比与效率**: Computes parallel speedup vs best single worker and cluster utilization efficiency.
- **Round-Robin Baseline Comparison / 基线对比**: Quantifies makespan reduction from HEFT compared to naive round-robin worker assignment.
- **Worker Affinity Audit / 亲和性审计**: Reports load skew and cross-worker communication transfer totals.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `compute_upward_ranks` | Calculate HEFT upward-rank priorities for a DAG | 计算 DAG 各任务的 HEFT 向上秩优先级 |
| `schedule_heft` | Schedule tasks across heterogeneous workers via EFT | 使用 EFT 策略在异构工人上调度任务 |
| `compare_heft_vs_rr` | Compare HEFT makespan vs round-robin baseline | 对比 HEFT 与轮询基线的总耗时 |
| `analyze_worker_load` | Compute worker busy time, idle ratio, transfers | 分析各工人负载、空闲率与数据迁移量 |
| `audit_heft_plan` | Check cycles, cost completeness, and skew | 审计环路、代价矩阵完整性与负载倾斜 |

## CLI Usage / 命令行用法

```text
python -m src.dag_heft_sched --list-tools
python -m src.dag_heft_sched --tool schedule_heft --args '{"workers":["cpu","gpu"],"tasks":[{"id":"t1","costs":{"cpu":10,"gpu":2}}]}'
```

## Python API Example / Python 调用示例

```python
from dag_heft_sched import handle_tool

tasks = [
    {"id": "prep", "costs": {"cpu": 4, "gpu": 6}},
    {"id": "train", "costs": {"cpu": 20, "gpu": 5}, "deps": [{"id": "prep", "comm": 2}]},
]
print(handle_tool("schedule_heft", {"workers": ["cpu", "gpu"], "tasks": tasks})["result"]["makespan"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
