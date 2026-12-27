# Hybrid Route Switch / 云端本地混合路由切换器

**ID:** `superai-hybrid-route-switch`  
**Category:** 插件市场与管理  
**Execution Mode:** `hybrid`  
**Compat:** `superai`, `mcp`, `dsh`  
**License:** MIT

## Overview / 简介

Hybrid Route Switch chooses dynamically between `cloud_mcp` and `local_bridge` execution paths using deterministic privacy rules, payload-size limits, latency thresholds, offline detection, and a stateless circuit breaker state machine.

云端本地混合路由切换器基于隐私规则、载荷大小限制、延迟阈值、离线状态与无状态熔断器状态机，在 `cloud_mcp` 与 `local_bridge` 之间执行确定性动态路由决策。

## Features / 核心特性

- **Privacy-first gating / 隐私优先拦截**: Routes `confidential`/`secret` or PII-bearing requests strictly to `local_bridge` (or blocks when local execution is unavailable).
- **Latency & payload routing / 延迟与载荷切换**: Fails over to `local_bridge` when cloud latency or payload size exceeds configured policy thresholds.
- **Circuit breaker / 熔断器状态机**: Handles `closed -> open -> half_open -> closed` transitions cleanly via pure-function state updates.
- **Batch simulation / 批量仿真**: Evaluates scenario lists against a shared policy and circuit map to measure routing distribution.

## Tool Specs / 工具接口 (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `decide_route` | Compute the route (`cloud_mcp`, `local_bridge`, or `blocked`), fallback, and trace reasons for a request. |
| `record_outcome` | Advance a circuit-breaker state object after a `success` or `failure` outcome. |
| `simulate_routes` | Run a batch of routing requests and summarize target distribution. |

## CLI Usage / 命令行用法

```text
python src/hybrid_route_switch.py --list-tools
python src/hybrid_route_switch.py --tool decide_route --args '{"plugin_id":"superai-demo","privacy_level":"confidential"}'
python src/hybrid_route_switch.py --tool record_outcome --args '{"circuit":{"state":"closed","failure_count":2},"outcome":"failure","failure_threshold":3}'
```

## Python API Example / Python 调用示例

```python
from src.hybrid_route_switch import handle_tool

decision = handle_tool(
    "decide_route",
    {"plugin_id": "superai-demo", "privacy_level": "public", "cloud_latency_ms": 95, "local_latency_ms": 140},
)
assert decision["ok"] is True and decision["result"]["route"] == "cloud_mcp"
```

## Links & License / 链接与许可证

- Portal: <https://superai.fan>
- Source: <https://github.com/superai-fan>
- License: MIT (`Copyright (c) 2026 SuperAI Open-Source Community`)
