# Model Routing Policy Engine / 模型路由策略引擎

Pure-Python 3.12 stdlib policy engine for multi-model capability, cost, latency, and privacy-tier routing with fallback chain generation and workload simulation.
纯 Python 3.12 标准库多模型路由策略引擎，支持按能力、成本、延迟与隐私等级进行硬约束筛选、软权重评分、回退链生成及批量负载成本节省模拟。

- Homepage: <https://superai.fan/plugins/model-route-policy>
- License: MIT

## Features / 核心功能

- **Constraint Filtering & Weighted Scoring**: Filters candidates by context window, vision, tool calling, JSON mode, cost ceiling, latency ceiling, region, and privacy tier, then ranks survivors with normalized weights (`quality`, `cost`, `speed`).
  **约束筛选与加权评分**：支持上下文窗口、视觉、工具调用、JSON 模式、成本/延迟上限、区域与隐私等级硬约束过滤，以及质量/成本/速度归一化软权重打分。
- **Diverse Fallback Chains**: Generates resilient failover chains with optional cross-provider diversity to reduce correlated outages.
  **跨提供商回退链**：自动生成具备容错能力的有序回退链，支持优先分散不同提供商。
- **Batch Workload Simulation**: Estimates total spend, p50/p95 latency, and savings compared against a baseline flagship model.
  **批量负载模拟**：模拟整批任务的路由分配、成本节省比例与延迟分位数。
- **Policy Validation**: Checks weights, privacy tiers, region rules, and constraint ranges before deployment.
  **策略合法性校验**：在上线前校验权重、隐私等级、区域列表及数值边界。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `score_models` | Filter and score candidate models under hard constraints and soft weights. |
| `build_fallback_chain` | Build an ordered failover chain with optional provider diversity. |
| `simulate_workload` | Simulate batch task routing and compute savings versus a baseline model. |
| `validate_policy` | Validate and normalize a routing policy configuration. |
| `list_catalog` | Inspect the built-in neutral catalog of synthetic model profiles. |

## CLI Usage / 命令行用法

```bash
python -m src.model_route_policy --list-tools
python -m src.model_route_policy --tool score_models --args '{"constraints": {"requires_tools": true}, "weights": {"quality": 0.4, "cost": 0.4, "speed": 0.2}}'
```

## Python API Example / Python 调用示例

```python
from src.model_route_policy import handle_tool

out = handle_tool(
    "build_fallback_chain",
    {"constraints": {"requires_json_mode": True}, "max_depth": 3, "prefer_diverse_providers": True},
)
print(out["ok"], [hop["model_id"] for hop in out["result"]["chain"]])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
