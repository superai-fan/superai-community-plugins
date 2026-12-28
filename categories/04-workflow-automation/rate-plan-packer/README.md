# Multi-Tenant Rate Plan Packer / 多租户限流与配额容量规划器

Pure-Python 3.12 stdlib multi-tenant API rate-tier evaluator, max-min fair-share allocator, sliding credit pool simulator, and fleet capacity planner.
纯 Python 3.12 标准库多租户 API 速率套餐评估、最大最小公平调度分配、积分池模拟与集群容量规划插件。

- Homepage: <https://superai.fan/plugins/rate-plan-packer>
- License: MIT

## Features / 核心功能

- **Tenant Rate & Quota Audit**: Compares sustained QPS, burst peaks, and monthly calls against tier limits to flag throttling risk.
  **租户速率与配额评估**：对比持续 QPS、突发峰值与月调用量并识别限流风险。
- **Max-Min Fair-Share Allocator**: Allocates shared cluster QPS fairly with tenant weights and noisy-neighbor ceilings.
  **公平调度分配**：支持权重与单租户上限的最大最小公平注水分配。
- **Sliding Credit Pool Simulator**: Models weighted API endpoint calls against tenant credit balances and reports exhaustion points.
  **滑动积分池模拟**：按接口权重扣减积分余额并定位耗尽位置。
- **Fleet Headroom & Upgrade Advisor**: Calculates cluster oversubscription and recommends lowest-cost tier upgrades.
  **集群余量与升级推荐**：评估超售比例并推荐最低成本套餐升级方案。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `evaluate_tenant_usage` | Evaluate one tenant's QPS, burst, and monthly quota utilization. |
| `simulate_fair_share` | Allocate shared cluster QPS using max-min fair-share with caps. |
| `simulate_credit_pool` | Simulate weighted API credit consumption and overage counts. |
| `compute_fleet_headroom` | Compute cluster oversubscription ratio and headroom status. |
| `recommend_tier_upgrades` | Recommend tier upgrades for constrained tenants with price deltas. |

## CLI Usage / 命令行用法

```bash
python -m src.rate_plan_packer --list-tools
python -m src.rate_plan_packer --tool simulate_fair_share --args '{"cluster_qps": 100, "demands": {"a": 80, "b": 40, "c": 10}}'
```

## Python API Example / Python 调用示例

```python
from src.rate_plan_packer import handle_tool

out = handle_tool("simulate_fair_share", {"cluster_qps": 100, "demands": {"t1": 90, "t2": 30, "t3": 20}})
print(out["ok"], out["result"]["allocations"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
