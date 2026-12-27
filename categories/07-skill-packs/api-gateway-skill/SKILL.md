---
name: api-gateway-skill
description: Bilingual API gateway and BFF design-review skill for auditing auth offloading, rate limits, versioning, circuit breakers, CORS safety, and tracing checklists.
---

# API Gateway & BFF Design-Review Skill / API 网关与 BFF 架构评审技能包

## When to Use / 适用场景
- Before exposing new public or partner APIs behind a gateway or Backend-for-Frontend (BFF) layer.
- Auditing gateway route configurations for CORS leaks, missing rate limits, unsafe retries, or broken trace context.
- 在网关与 BFF 上线前评审鉴权卸载、限流配额、熔断超时、CORS 安全及链路追踪透传。

## Workflow / 标准评审流程
1. **Audit Auth & CORS / 审计鉴权与 CORS**: Call `audit_auth_and_cors` to verify JWT/OIDC offloading, header sanitization, and block wildcard CORS (`*`) paired with credentials.
2. **Audit Rate Limits / 审计限流策略**: Call `audit_rate_limits` to confirm per-key/tenant quotas, burst caps, and `429` + `Retry-After` response headers.
3. **Audit Routing & Resilience / 审计路由与韧性**: Call `audit_routing_resilience` to check upstream timeouts, circuit breakers, idempotent-only retries, versioned paths, and W3C `traceparent` forwarding.
4. **Build Checklist / 生成定制检查表**: Call `build_gateway_checklist` tailored to public API vs internal BFF.
5. **Render Review Report / 输出评审报告**: Call `render_gateway_review` to generate a Markdown sign-off report with `READY`, `CONDITIONAL`, or `BLOCKED` status.

## Review Rubric / 评审检查表
- [ ] **Auth offloaded cleanly**: Signature, expiry, issuer, and audience verified at gateway; spoofed internal identity headers stripped.
- [ ] **Safe CORS**: Explicit origin allowlist; never `Access-Control-Allow-Origin: *` with `Allow-Credentials: true`.
- [ ] **Bounded traffic**: Per-tenant/client rate limits + `Retry-After` enabled on every public route.
- [ ] **Resilient upstreams**: Timeouts set, circuit breakers active, retries restricted to idempotent methods.
- [ ] **Observable edge**: W3C `traceparent` propagated and structured access logs exclude auth tokens.

## Example / 调用示例
```json
{
  "tool": "audit_auth_and_cors",
  "args": {
    "auth_mode": "jwt",
    "validates_audience": true,
    "strips_internal_headers": true,
    "cors_origins": ["https://app.example.com"],
    "cors_allow_credentials": true
  }
}
```
