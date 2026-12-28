# OpenAI Failover Gateway / OpenAI 兼容多网关故障转移路由器

**ID:** `superai-openai-failover-gw`  
**Category:** 模型与账号接入  
**Execution Mode:** `hybrid`  
**Compat:** `superai`, `mcp`, `dsh`  
**License:** MIT

## Overview / 简介

OpenAI Failover Gateway is a pure-Python 3.12 stdlib multi-gateway routing engine for OpenAI-compatible endpoints. It performs deterministic health scoring, circuit breaker management, weighted/priority/latency-based selection, retry/backoff planning, and failover execution through a pluggable transport adapter without making any built-in network calls.

OpenAI 兼容多网关故障转移路由器是一款纯 Python 3.12 标准库实现的多网关调度引擎，支持健康度评分、熔断状态机、权重/优先级/低延迟选路、指数退避重试计划以及可插拔传输适配器（内置零网络调用）。

## Features / 核心特性

- **Health scoring / 健康度评分**: Combines success rate, observed latency, and circuit breaker state into a 0–100 score.
- **Circuit breaker / 熔断器状态机**: Stateless `closed -> open -> half_open -> closed` transitions with retryable HTTP status awareness (429 / 5xx).
- **Routing strategies / 路由策略**: Supports `priority`, `weighted` (deterministic seed or request key), and `lowest_latency` selection.
- **Retry & backoff plan / 重试与退避**: Exponential backoff with capped delay and optional deterministic jitter.
- **Pluggable transport / 可插拔传输层**: Pass your own callable transport in Python or simulate outcomes via MCP JSON input.

## Tool Specs / 工具接口 (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `plan_route` | Score gateways, filter open circuits, order the failover chain, and build retry/backoff timings. |
| `record_gateway_outcome` | Advance a gateway's health statistics and circuit breaker after a call outcome. |
| `simulate_failover` | Execute a failover sequence using simulated per-gateway outcomes and return the attempt trace. |

## CLI Usage / 命令行用法

```text
python src/openai_failover_gw.py --list-tools
python src/openai_failover_gw.py --tool plan_route --args '{"gateways":[{"id":"gw-a","base_url":"https://api.example.com/v1","priority":1,"weight":2},{"id":"gw-b","base_url":"https://api.example.org/v1","priority":2,"weight":1}],"strategy":"priority"}'
python src/openai_failover_gw.py --tool record_gateway_outcome --args '{"gateway":{"id":"gw-a","consecutive_failures":2},"outcome":"failure","status_code":503,"failure_threshold":3}'
```

## Python API Example / Python 调用示例

```python
from src.openai_failover_gw import handle_tool, execute_with_transport

res = handle_tool(
    "plan_route",
    {
        "gateways": [
            {"id": "primary", "base_url": "https://api.example.com/v1", "priority": 1, "weight": 3},
            {"id": "backup", "base_url": "https://api.example.org/v1", "priority": 2, "weight": 1},
        ],
        "strategy": "priority",
    },
)
assert res["ok"] is True

def fake_transport(gateway, payload):
    return {"ok": gateway["id"] == "backup", "status_code": 200 if gateway["id"] == "backup" else 503}

trace = execute_with_transport(res["result"]["chain"], {"model": "demo-chat"}, fake_transport)
assert trace["ok"] is True and trace["selected_gateway"] == "backup"
```

## Links & License / 链接与许可证

- Portal: <https://superai.fan>
- Source: <https://github.com/superai-fan>
- License: MIT (`Copyright (c) 2026 SuperAI Open-Source Community`)
