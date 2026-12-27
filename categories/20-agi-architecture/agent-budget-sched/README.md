# Multi-Agent Token & Time Budget Scheduler / 多智能体预算与时延调度器

`superai-agent-budget-sched` is a pure-stdlib MCP plugin for DAG critical-path analysis, multi-agent token/latency budgeting, priority preemption simulation, and early-stop checkpoint planning.

本插件为纯 Python 3.12 标准库实现的多智能体调度引擎，提供 DAG 关键路径计算、Token/时延预算分配、并发优先级抢占模拟及早停检查点规划。

## Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `analyze_critical_path` | Computes topological order, earliest/latest start & finish times, task slack, and the DAG critical path for latency optimization. | 计算任务 DAG 的拓扑顺序、最早/最晚起止时间、松弛度与关键路径。 |
| `allocate_budgets` | Allocates a global token and latency budget across agent tasks honoring minimums, priorities, reserves, and critical-path weights. | 按最低需求、优先级、预留缓冲与关键路径权重分配全局 Token 与时延预算。 |
| `simulate_preemption` | Simulates discrete-event execution with bounded concurrency and priority preemption, reporting start/stop timelines and SLA misses. | 在并发上限下执行离散事件优先级抢占调度模拟，输出时间线与 SLA 违约分析。 |
| `plan_early_stop` | Generates cumulative budget checkpoints with fallback/degrade actions to protect latency and cost ceilings. | 生成累计预算早停检查点及降级策略，守住时延与成本上限。 |

## CLI Usage / 命令行用法

```bash
python -m src.agent_budget_sched --list-tools
python -m src.agent_budget_sched --tool analyze_critical_path --args '{"tasks":[{"id":"a","duration_ms":200},{"id":"b","duration_ms":500,"deps":["a"]}]}'
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
