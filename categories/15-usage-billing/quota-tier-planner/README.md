# API Quota & Capacity Tier Planner / API 配额与容量档位规划器

`superai-quota-tier-planner` is a pure Python stdlib MCP plugin for simulating API RPM/TPM/RPD queueing and rate-limit throttling, optimizing model capacity tier mixes, and estimating batch-API discount savings.

`superai-quota-tier-planner` 是一个纯 Python 标准库实现的 MCP 插件，用于仿真 API 的 RPM/TPM/RPD 排队与限流延时、优化容量档位配比，以及估算批处理 API 折扣收益。

## Tools / 工具列表

1. **`simulate_quota_queue`** — Simulate minute-by-minute request/token buckets against RPM, TPM, and RPD limits, reporting throttled requests, peak queue depth, wait time percentiles, and daily exhaustion time.
   - 按分钟仿真 RPM、TPM 与 RPD 配额池，输出限流请求数、峰值队列深度、等待延时分位和日配额耗尽时间。
2. **`optimize_tier_mix`** — Recommend the lowest-cost allocation across API capacity tiers subject to latency SLA, quality floor, and headroom constraints.
   - 在延时 SLA、质量下限与余量约束下，求解最低成本的容量档位组合。
3. **`estimate_batch_savings`** — Split real-time vs. deferrable traffic and calculate monthly cost reduction, effective blended unit price, and break-even turnaround trade-offs for batch APIs.
   - 区分实时与可延迟流量，计算批处理 API 带来的月度成本节省、混合单价与周转时延权衡。
4. **`build_capacity_plan`** — Combine quota simulation, tier selection, and batch-API savings into a unified monthly capacity blueprint.
   - 联合限流仿真、档位选型与批处理折扣估算，生成统一月度容量规划蓝图。

## CLI Usage / 命令行用法

```bash
python -m src.quota_tier_planner --list-tools

python -m src.quota_tier_planner --tool estimate_batch_savings --args '{"monthly_requests":120000,"avg_input_tokens":800,"avg_output_tokens":300,"deferrable_ratio":0.45,"input_cost_per_1m":3.0,"output_cost_per_1m":15.0}'
```

## Testing / 测试

```bash
python -m pytest -q
```

## Security & Privacy / 安全与隐私

- 100% Python 3.12 stdlib, zero external dependencies, zero network access.
- Operates strictly on caller-supplied traffic profiles and tier catalogs.
