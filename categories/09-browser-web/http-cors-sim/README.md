# HTTP CORS Policy Simulator (`superai-http-cors-sim`)

Offline browser HTTP CORS simple-request and `OPTIONS` preflight policy simulator for SuperAI, MCP, and DSH workflows.
离线模拟浏览器 HTTP CORS 简单请求与 `OPTIONS` 预检机制，输出允许/拦截判定与修复建议。

## Features / 核心功能

- Classify requests as same-origin, CORS simple request, or preflight-required based on method, headers, and `Content-Type`.
- Simulate `OPTIONS` preflight responses against `Access-Control-Allow-Origin`, `-Allow-Methods`, `-Allow-Headers`, `-Allow-Credentials`, and `-Max-Age`.
- Catch wildcard `*` + `Allow-Credentials: true` browser rejections and missing `Vary: Origin` warnings on dynamic origins.
- Verify `Access-Control-Expose-Headers` visibility for client JS reading response headers.
- Audit a policy configuration for overly permissive defaults and security gaps.

## Tools / 工具列表

| Tool | Description |
| --- | --- |
| `classify_cors_request` | Determine whether a request is same-origin, simple CORS, or requires an `OPTIONS` preflight. |
| `simulate_preflight` | Evaluate an `OPTIONS` preflight request against server `Access-Control-*` response headers. |
| `simulate_cors_request` | Run an end-to-end browser CORS allow/block simulation including exposed-header visibility. |
| `audit_cors_policy` | Audit server CORS response headers for wildcard credential conflicts, missing `Vary`, and broad allows. |
| `cors_matrix_test` | Batch-evaluate multiple origin/method/header test cases against one CORS policy. |

## CLI Usage / 命令行用法

```bash
python -m src.http_cors_sim --list-tools
python -m src.http_cors_sim --tool simulate_cors_request --args '{"request": {"origin": "https://app.example.com", "target": "https://api.example.com/items", "method": "POST", "headers": {"Content-Type": "application/json"}}, "policy": {"allow_origin": "https://app.example.com", "allow_methods": ["POST"], "allow_headers": ["Content-Type"]}}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

res = handle_tool(
    "audit_cors_policy",
    {"policy": {"allow_origin": "*", "allow_credentials": True, "allow_methods": ["GET", "DELETE"]}},
)
assert res["ok"] is True
print(res["result"]["findings"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
