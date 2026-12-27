# API Mock Sandbox / 离线 API Mock 沙箱引擎

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](https://github.com/superai-fan)

- **Plugin ID**: `superai-api-mock-sandbox`
- **Category**: `开发与运行时`
- **Execution Mode**: `local_bridge`
- **Compatibility**: `superai`, `mcp`, `dsh`
- **Homepage**: [https://superai.fan/plugins/api-mock-sandbox](https://superai.fan/plugins/api-mock-sandbox)

## Overview / 概述

**API Mock Sandbox** is an offline declarative HTTP API mock engine written in pure Python 3.12 stdlib. It matches HTTP routes with path parameters and wildcards, renders fixture response templates, and simulates status codes, conditional rules, and latency metadata without opening any sockets or importing HTTP clients.

**离线 API Mock 沙箱引擎**是一款纯 Python 3.12 标准库声明式接口模拟引擎，支持路径参数提取、通配路由匹配、响应模板渲染、条件规则与延迟/状态码模拟，完全离线运行，不打开网络套接字、不引入任何 HTTP 客户端依赖。

## Features / 核心功能

- Specificity-ranked route matching (`{param}`, `:param`, and trailing `*` wildcards).
- Safe recursive fixture template engine (`{{path.*}}`, `{{query.*}}`, `{{header.*}}`, `{{body.*}}`).
- Conditional override rules based on headers, query params, path params, or body content.
- Deterministic latency range and failure-rate simulation metadata (zero sleeping).
- Batch scenario runner and route table validator.

## MCP / DSH / SuperAI Tools

| Tool Name | Purpose |
|---|---|
| `match_mock_route` | Match a single request descriptor and render its mock response. |
| `simulate_mock_scenario` | Run a sequence of requests and aggregate status/latency telemetry. |
| `validate_mock_routes` | Lint route definitions for invalid methods, duplicates, or bad status codes. |

## CLI Usage / 命令行用法

```bash
python src/api_mock_sandbox.py --list-tools
python src/api_mock_sandbox.py --tool match_mock_route --args '{"routes":[{"method":"GET","path":"/users/{id}","body":{"id":"{{path.id}}"}}],"request":{"method":"GET","path":"/users/42"}}'
```

## Python API Example / Python 调用示例

```python
from src.api_mock_sandbox import handle_tool

routes = [{"method": "GET", "path": "/items/:id", "delay_ms": 25, "body": {"item_id": "{{path.id}}"}}]
res = handle_tool("match_mock_route", {"routes": routes, "request": {"method": "GET", "path": "/items/99"}})
print(res["result"]["response"])
```

## License / 许可证

Released under the MIT License. Maintained by the [SuperAI Open-Source Community](https://github.com/superai-fan) ([https://superai.fan](https://superai.fan)).
