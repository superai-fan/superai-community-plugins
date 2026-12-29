# Agent Tool Chain Budgeter / 智能体调用链预算预测器

Pure-Python 3.12 stdlib forecaster for multi-step agent tool-call chains: models compounding context-token growth, retry multipliers, loop caps, and cost/latency ceiling checks.
纯 Python 3.12 标准库多步智能体调用链预算预测器，模拟上下文 Token 复合膨胀、重试倍率、循环封顶及成本/延迟阈值校验。

- Homepage: <https://superai.fan/plugins/tool-chain-budget>
- License: MIT

## Features / 核心功能

- **Compounding Chain Forecast**: Models per-hop input growth (accumulated tool outputs + assistant reasoning), retry amplification, and optional prompt-caching prefix discount.
  **复合膨胀预测**：逐跳模拟累积工具返回与推理 Token、重试放大系数及前缀缓存折扣。
- **Ceiling & Loop-Cap Guardrails**: Checks projected cost, latency, and peak context size against hard ceilings and computes the safe maximum number of agent steps.
  **封顶与循环上限计算**：校验预算/延迟/上下文硬约束并反推安全最大步数。
- **Scenario Comparison**: Compares baseline, cached, and truncated-output agent configurations side-by-side.
  **多方案对比**：横向对比基线、开启缓存与裁剪工具输出等配置收益。
- **Explicit Plan Audit**: Sums custom step-by-step tool plans with retry probabilities and surfaces cost/latency hotspots.
  **显式计划审计**：分析自定义多步调用清单并标出成本与延迟瓶颈。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `forecast_chain` | Forecast cumulative tokens, cost, latency, and ceiling status over N agent hops. |
| `compute_max_steps` | Solve for the maximum safe step count fitting within cost, latency, and context ceilings. |
| `audit_step_plan` | Audit an explicit multi-step tool-call plan with per-step tokens, latency, and retry rate. |
| `compare_scenarios` | Compare multiple agent budget configurations against identical ceilings. |

## CLI Usage / 命令行用法

```bash
python -m src.tool_chain_budget --list-tools
python -m src.tool_chain_budget --tool forecast_chain --args '{"steps": 6, "system_tokens": 1200, "output_tokens_per_step": 250, "tool_tokens_per_step": 600}'
```

## Python API Example / Python 调用示例

```python
from src.tool_chain_budget import handle_tool

out = handle_tool("compute_max_steps", {"max_cost_usd": 0.15, "system_tokens": 1000, "tool_tokens_per_step": 500})
print(out["ok"], out["result"]["max_safe_steps"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
