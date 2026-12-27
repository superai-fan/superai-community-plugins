# Bulkhead Isolation Simulator (`superai-circuit-bulkhead`)

Pure-stdlib simulator comparing shared worker pools against partitioned bulkhead isolation under noisy-neighbor and slow-dependency failures.

纯标准库共享池与分区舱壁隔离仿真器，用于评估慢依赖或噪邻故障下的级联扩散、队列争用与池容量切分。

## Features / 功能特性

- **Shared Pool Simulation / 共享池仿真**: Models how a single degraded tenant or dependency saturates shared concurrency slots and spills latency/rejections onto healthy services.
- **Partitioned Bulkhead Simulation / 分区舱壁仿真**: Isolates each service/tenant into dedicated capacity slots with optional bounded wait queues and spare-pool borrowing.
- **Side-by-Side Comparison / 对比评估**: Quantifies blast-radius reduction, healthy-service success rate, utilization efficiency, and rejection rates.
- **Optimal Split Planner / 最优切分规划**: Allocates a fixed total slot budget across services using demand weighting, criticality tiers, and minimum-floor guarantees.
- **Policy Audit / 策略审计**: Flags oversized single-tenant caps, zero headroom, unisolated critical services, and missing queue bounds.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `simulate_shared_pool` | Simulate concurrent workloads sharing one pool | 仿真共享单一线程池的并发负载 |
| `simulate_bulkhead_pool` | Simulate isolated per-service bulkhead pools | 仿真按服务隔离的分区舱壁池 |
| `compare_isolation_modes` | Compare shared vs bulkhead blast radius and utilization | 对比共享池与舱壁模式的爆炸半径与利用率 |
| `optimize_pool_splits` | Allocate total capacity slots across services optimally | 在总槽位预算下优化各服务池切分 |
| `audit_bulkhead_policy` | Audit bulkhead configuration for isolation hazards | 审计舱壁隔离配置风险 |

## CLI Usage / 命令行用法

```text
python -m src.circuit_bulkhead --list-tools
python -m src.circuit_bulkhead --tool compare_isolation_modes --args '{"total_slots":20,"ticks":[{"demands":{"core":8,"slow":12},"service_latency_ms":{"core":20,"slow":200}}]}'
```

## Python API Example / Python 调用示例

```python
from circuit_bulkhead import handle_tool

res = handle_tool(
    "optimize_pool_splits",
    {
        "total_slots": 40,
        "services": [
            {"name": "checkout", "peak_demand": 14, "criticality": 2.0, "min_slots": 8},
            {"name": "search", "peak_demand": 18, "criticality": 1.0, "min_slots": 6},
            {"name": "reports", "peak_demand": 10, "criticality": 0.5, "min_slots": 2},
        ],
    },
)
print(res["result"]["allocations"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
