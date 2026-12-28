# LLM Router Replay Simulator / 模型路由回放模拟器

Pure-Python 3.12 stdlib deterministic replay engine for multi-model routing policies: measures fallback rates, SLA pass %, blended cost per 1M tokens, and quality floor compliance.
纯 Python 3.12 标准库多模型路由策略回放模拟器，确定性模拟请求故障与回退，输出回退率、SLA 达标率、百万 Token 综合成本与质量下限合规度。

- Homepage: <https://superai.fan/plugins/llm-router-sim>
- License: MIT

## Features / 核心功能

- **Deterministic Fault & Fallback Replay**: Replays request traces through ordered route rules with seeded simulated outages/rate-limits to measure exact fallback rates and drop counts.
  **确定性故障与回退回放**：基于固定随机种子回放请求流与模型故障/限流事件，统计回退与丢弃率。
- **SLA & Quality-Floor Auditing**: Tracks latency SLA pass %, quality-floor compliance %, and per-model traffic share across the entire replay.
  **SLA 与质量下限审计**：度量延迟达标率、质量门槛满足率及各模型流量分布。
- **Blended Cost Telemetry**: Computes total spend, blended cost per 1M tokens, and savings vs a single-model baseline.
  **综合成本统计**：输出总支出、每百万 Token 综合单价与相对基线节省比例。
- **Policy A/B Comparison**: Compares multiple candidate routing policies on the identical workload trace.
  **策略横向对比**：在同一请求回放集上比较多种路由策略优劣。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `replay_policy` | Replay a workload trace through a routing policy with deterministic fault simulation. |
| `compare_policies` | Replay multiple routing policies on the same trace and rank by SLA, quality, and cost. |
| `audit_route_coverage` | Check whether every request class matches at least one rule and fallback target. |
| `summarize_outage_impact` | Measure SLA and fallback impact when one specified model goes fully offline. |

## CLI Usage / 命令行用法

```bash
python -m src.llm_router_sim --list-tools
python -m src.llm_router_sim --tool replay_policy --args '{"models": [{"id": "m1", "input_cost_per_1m": 0.5, "output_cost_per_1m": 1.5, "latency_ms": 400, "quality": 82, "availability": 0.99}], "requests": [{"id": "r1", "input_tokens": 1000, "output_tokens": 300, "max_latency_ms": 1000, "min_quality": 75}], "routes": [{"match": "default", "chain": ["m1"]}]}'
```

## Python API Example / Python 调用示例

```python
from src.llm_router_sim import handle_tool

out = handle_tool(
    "replay_policy",
    {
        "models": [{"id": "fast", "input_cost_per_1m": 0.3, "output_cost_per_1m": 1.0, "latency_ms": 300, "quality": 80, "availability": 1.0}],
        "requests": [{"id": "1", "input_tokens": 500, "output_tokens": 200}],
        "routes": [{"match": "default", "chain": ["fast"]}],
    },
)
print(out["ok"], out["result"]["sla_pass_pct"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
