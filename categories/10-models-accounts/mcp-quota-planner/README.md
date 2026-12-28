# MCP Quota & Capacity Planner / MCP 多租户配额容量规划器

Offline multi-tenant MCP server capacity and quota planner built with pure Python 3.12 stdlib and zero network calls.

基于纯 Python 3.12 标准库的离线多租户 MCP 服务端配额与容量规划插件，零网络依赖。

## Features / 核心功能

- Simulate weighted token-bucket refill, burst consumption, throttling, and queue pressure across discrete ticks.
- Plan per-tenant concurrency caps, RPS limits, and monthly cost allocations under shared server capacity.
- Detect noisy-neighbor tenants monopolizing shared pools and recommend isolation bulkheads.
- Check SLA latency and utilization headroom via Little's Law concurrency sizing and safety-margin gates.

- 仿真离散时间片下的加权令牌桶补充、突发消耗、限流拒绝与积压曲线。
- 在共享服务端容量下规划各租户并发上限、速率限制与月度成本分配。
- 识别占用共享资源过高的噪邻租户并输出隔离舱壁建议。
- 结合利特尔法则估算所需并发槽位，检查 SLA 延迟与利用率安全余量。

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `simulate_token_bucket` | Replay weighted tool-call arrivals through a token bucket and report drops. | 在令牌桶上回放带权重工具调用到达序列并统计限流情况。 |
| `plan_tenant_quotas` | Allocate concurrency, RPS, and cost budgets across tenants by tier weight. | 按租户权重分配共享 MCP 服务的并发、速率与成本配额。 |
| `detect_noisy_neighbors` | Flag tenants exceeding fair-share capacity, burst, or error-budget thresholds. | 识别超出公平份额、突发或错误预算阈值的噪邻租户。 |
| `check_sla_headroom` | Compute Little's Law concurrency needs, utilization, and SLA headroom status. | 计算并发槽位需求、资源利用率与 SLA 余量健康状态。 |

## CLI Usage / 命令行用法

```bash
python -m src.mcp_quota_planner --list-tools
python -m src.mcp_quota_planner --tool check_sla_headroom --args '{"arrival_rps": 20, "avg_latency_ms": 250, "max_concurrency": 10}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

res = handle_tool(
    "plan_tenant_quotas",
    {
        "total_rps": 100,
        "total_concurrency": 20,
        "tenants": [{"id": "team-alpha", "weight": 3}, {"id": "team-beta", "weight": 1}],
    },
)
assert res["ok"] is True
print(res["result"]["allocations"])
```

## License / 许可证

MIT License. Copyright (c) 2026 SuperAI Open-Source Community.
