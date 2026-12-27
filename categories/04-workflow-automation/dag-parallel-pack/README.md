# Bounded DAG Parallel Scheduler / 限宽 DAG 并行波次调度器

Pure-Python 3.12 stdlib width-bounded DAG scheduler using critical-ratio list scheduling, bottleneck-width detection, worker efficiency sweeps, and ASCII Gantt output.
纯 Python 3.12 标准库限宽 DAG 调度器，支持关键比优先级分配、瓶颈宽度检测、并发效率扫描与 ASCII 甘特图渲染。

- Homepage: <https://superai.fan/plugins/dag-parallel-pack>
- License: MIT

## Features / 核心功能

- **Width-Bounded List Scheduling**: Assigns DAG tasks across `K` workers honoring dependencies using `critical_ratio`, `shortest_first`, or `fifo` rules.
  **限宽列表调度**：在依赖约束下按关键比、短作业或 FIFO 策略排布任务至 K 个工作节点。
- **Bottleneck-Width Detection**: Computes unconstrained topological level sets and flags peak concurrency bottlenecks.
  **瓶颈宽度识别**：计算无约束拓扑层级并标出并发尖峰波次。
- **Worker-Count Sweep**: Projects makespan, speedup, and efficiency across `1..max_workers` to pinpoint diminishing returns.
  **并发度扫描**：测算不同节点数下的完工时间、加速比与效率拐点。
- **ASCII Gantt Rendering**: Outputs readable per-worker Gantt execution timelines for quick review.
  **文本甘特图输出**：渲染各工作节点的时间轴甘特图。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `schedule_bounded_dag` | Schedule DAG tasks across `worker_count` workers with priority rule. |
| `detect_bottleneck_widths` | Compute topological level sets and peak concurrency widths. |
| `sweep_worker_counts` | Evaluate makespan, speedup, and efficiency across worker counts. |
| `compare_priorities` | Compare `critical_ratio`, `shortest_first`, and `fifo` schedules. |
| `render_gantt_text` | Render a compact ASCII Gantt chart of the scheduled waves. |

## CLI Usage / 命令行用法

```bash
python -m src.dag_parallel_pack --list-tools
python -m src.dag_parallel_pack --tool schedule_bounded_dag --args '{"tasks": [{"id": "a", "duration": 4}, {"id": "b", "duration": 3}, {"id": "c", "duration": 2, "depends_on": ["a"]}], "worker_count": 2}'
```

## Python API Example / Python 调用示例

```python
from src.dag_parallel_pack import handle_tool

tasks = [{"id": "a", "duration": 5}, {"id": "b", "duration": 4}, {"id": "c", "duration": 3, "depends_on": ["a"]}]
out = handle_tool("schedule_bounded_dag", {"tasks": tasks, "worker_count": 2, "priority": "critical_ratio"})
print(out["ok"], out["result"]["makespan"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
