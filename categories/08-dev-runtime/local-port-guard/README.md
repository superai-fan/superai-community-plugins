# Local Port Guard / 本地端口卫士

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](https://github.com/superai-fan)

- **Plugin ID**: `superai-local-port-guard`
- **Category**: `开发与运行时`
- **Execution Mode**: `local_bridge`
- **Compatibility**: `superai`, `mcp`, `dsh`
- **Homepage**: [https://superai.fan/plugins/local-port-guard](https://superai.fan/plugins/local-port-guard)

## Overview / 概述

**Local Port Guard** is a pure Python 3.12 stdlib port inventory analyzer, listener conflict detector, service-port registry mapper, and safe non-destructive port remediation planner. It accepts structured port snapshots or `/proc/net` text fixtures without opening sockets, spawning child processes, or terminating services.

**本地端口卫士**是一款纯 Python 3.12 标准库实现的端口清单分析器、监听冲突检测器、服务端口注册表映射器与安全的非破坏性端口修复规划工具。仅处理结构化端口快照或 `/proc/net` 文本样本，不打开网络套接字、不启动子进程、不终止任何服务。

## Features / 核心功能

- Parse harmless `/proc/net/tcp` and `/proc/net/udp` text fixtures into normalized port records.
- Detect duplicate binds, wildcard overlaps, and collisions against desired service ports.
- Flag high/critical exposure risks (databases, caches, runtime APIs bound to wildcard interfaces).
- Map ports against a built-in service registry (web, database, cache, dev servers, observability, local AI runtime).
- Generate non-destructive remediation plans recommending free alternative ports and loopback-only bindings.

## MCP / DSH / SuperAI Tools

| Tool Name | Purpose |
|---|---|
| `analyze_port_snapshot` | Analyze structured port entries or `/proc/net` text fixtures for conflicts and exposures. |
| `plan_port_remediation` | Produce a safe, plan-only remediation checklist with free alternative ports. |
| `lookup_service_ports` | Map port numbers to canonical service metadata and risk ratings. |

## CLI Usage / 命令行用法

```bash
python src/local_port_guard.py --list-tools
python src/local_port_guard.py --tool lookup_service_ports --args '{"ports":[5432,6379,8080]}'
python src/local_port_guard.py --tool analyze_port_snapshot --args '{"entries":[{"port":6379,"address":"0.0.0.0","process":"redis"}]}'
```

## Python API Example / Python 调用示例

```python
from src.local_port_guard import handle_tool

res = handle_tool(
    "plan_port_remediation",
    {
        "entries": [{"port": 8080, "address": "loopback", "process": "svc-a"}],
        "desired_ports": [{"service": "svc-b", "port": 8080}],
    },
)
print(res["result"]["actions"])
```

## License / 许可证

Released under the MIT License. Maintained by the [SuperAI Open-Source Community](https://github.com/superai-fan) ([https://superai.fan](https://superai.fan)).
