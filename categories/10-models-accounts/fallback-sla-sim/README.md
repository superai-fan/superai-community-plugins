# LLM Failover SLA Simulator / 多模型容灾 SLA 计算器

Pure-Python 3.12 stdlib analytical calculator for multi-provider LLM availability, failover latency bounds, spillover ratios, cost-under-failover, and optimal traffic splits.
纯 Python 3.12 标准库解析式多模型容灾 SLA 计算器，面向大模型网关规划可用性、尾延迟、限流溢出与分流成本。

- Homepage: <https://superai.fan/plugins/fallback-sla-sim>
- License: MIT

## Features / 核心功能

- **Series & Parallel Availability**: Computes exact composite availability, downtime minutes per month/year, and SLA "nines" (`-log10(1 - A)`).
  **串并联可用性计算**：精确计算组合可用性、月/年允许停机分钟数及 SLA “几个九”。
- **Failover Cost & Tail Latency**: Analytically derives expected latency, worst-case failover latency bounds, and blended unit request cost across an ordered failover chain.
  **容灾延迟与成本分析**：解析计算主备链路的期望延迟、最坏尾延迟上界与综合单请求成本。
- **Rate-Limit Spillover Modeling**: Models demand spillover across RPM capacities and computes unserved drop ratios.
  **限流溢出建模**：计算流量超过主备 RPM 容量时的溢出与丢弃比例。
- **Optimal Traffic Split**: Searches discrete primary/secondary splits satisfying an availability target while minimizing blended cost or latency.
  **最优分流寻优**：在满足可用性约束下搜索最低成本或最低延迟的主备流量配比。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `calc_availability` | Compute series or parallel availability, nines, and monthly/annual downtime budgets. |
| `analyze_failover_chain` | Compute composite availability, expected/worst latency, and blended cost for an ordered chain. |
| `calc_rate_spillover` | Compute traffic distribution, spillover ratios, and drop rate under RPM capacity limits. |
| `optimize_traffic_split` | Find optimal primary/secondary traffic split meeting a target SLA availability. |

## CLI Usage / 命令行用法

```bash
python -m src.fallback_sla_sim --list-tools
python -m src.fallback_sla_sim --tool calc_availability --args '{"availabilities": [0.995, 0.995], "topology": "parallel"}'
```

## Python API Example / Python 调用示例

```python
from src.fallback_sla_sim import handle_tool

out = handle_tool(
    "analyze_failover_chain",
    {
        "providers": [
            {"id": "p1", "availability": 0.99, "latency_ms": 500, "cost_per_1k": 0.002},
            {"id": "p2", "availability": 0.995, "latency_ms": 800, "cost_per_1k": 0.004},
        ]
    },
)
print(out["ok"], out["result"]["composite_nines"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
