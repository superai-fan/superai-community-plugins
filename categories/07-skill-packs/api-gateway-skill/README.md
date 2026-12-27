# API Gateway & BFF Design-Review Skill / API 网关与 BFF 架构评审技能包

Offline API gateway and BFF design-review skill built with pure Python 3.12 stdlib and zero network calls.

基于纯 Python 3.12 标准库的离线 API 网关与 BFF 设计评审技能包，零网络调用，覆盖鉴权卸载、CORS 安全、限流配额、熔断超时、版本路由与链路追踪透传审计。

## Features / 核心特性
- **Auth & CORS audit**: Validate gateway JWT/mTLS checks, internal header stripping, and block unsafe wildcard CORS with credentials.
- **Rate-limit auditor**: Check per-tenant/client quotas, burst ceilings, algorithms, and `Retry-After` compliance.
- **Resilience & tracing check**: Audit upstream timeouts, circuit breakers, idempotent-only retries, API versioning, and W3C `traceparent` propagation.
- **Tailored checklist**: Emit a checklist scoped to public APIs or internal BFF services.
- **Markdown sign-off report**: Combine findings into an executive-ready review report.

## Tools / 工具列表
| Tool | Description |
| --- | --- |
| `audit_auth_and_cors` | Audit auth offloading, identity header stripping, and CORS safety rules. |
| `audit_rate_limits` | Audit route rate-limit quotas, burst caps, and `429 Retry-After` behavior. |
| `audit_routing_resilience` | Check upstream timeouts, circuit breakers, retries, versioning, and tracing. |
| `build_gateway_checklist` | Generate a tailored API gateway or BFF design-review checklist. |
| `render_gateway_review` | Render a Markdown API gateway & BFF design-review report. |

## CLI Usage / 命令行用法
```text
python -m src.api_gateway_skill --list-tools
python -m src.api_gateway_skill --tool audit_auth_and_cors --args '{"auth_mode":"jwt","validates_audience":true,"strips_internal_headers":true,"cors_origins":["https://app.example.com"],"cors_allow_credentials":true}'
```

## Python API / Python 调用示例
```python
from src.api_gateway_skill import handle_tool

res = handle_tool(
    "audit_rate_limits",
    {"routes": [{"path": "/v1/orders", "limit_per_min": 600, "burst": 60, "scoped_by": "tenant", "returns_retry_after": True}]},
)
print(res["result"]["status"])
```

## License / 许可证
MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
