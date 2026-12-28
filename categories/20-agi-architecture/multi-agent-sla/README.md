# Swarm Concurrency, Fan-Out & Turn Budgeter / 蜂群并发扇出与轮次预算模拟器

`superai-multi-agent-sla` is a pure-stdlib MCP plugin for simulating coordinator + N-worker swarm execution waves, rework loops, optimal worker counts, and SLA compliance.

本插件为纯 Python 3.12 标准库实现的蜂群并发与轮次预算模拟器，支持波次调度仿真、校验返工成本核算、最优并发规模推荐与 SLA 合规评估。

## Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `simulate_swarm` | Simulates coordinator + N-worker execution of task durations with rework probability, QA gate overhead, and SLA checks. | 模拟协调者与多工作节点执行任务波次，包含返工概率、校验开销与 SLA 检查。 |
| `recommend_worker_count` | Sweeps worker pool sizes (1..max_workers) to find the smallest fleet meeting the wall-clock SLA under budget. | 扫描工作节点数，寻找在预算内满足时延 SLA 的最小规模蜂群。 |
| `estimate_rework_impact` | Computes expected total turns, tokens, and latency amplification across rework probabilities (0..0.5). | 测算不同返工率下对总轮次、Token 消耗与墙钟耗时的放大倍数。 |
| `build_turn_budget` | Allocates a total turn/token ceiling across coordinator, builder workers, and verifier roles. | 在协调者、执行者与校验者角色间合理切分总轮次与 Token 预算。 |

## CLI Usage / 命令行用法

```bash
python -m src.multi_agent_sla --list-tools
python -m src.multi_agent_sla --tool simulate_swarm --args '{"tasks":[10,12,8,15],"workers":2,"sla_seconds":40}'
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
