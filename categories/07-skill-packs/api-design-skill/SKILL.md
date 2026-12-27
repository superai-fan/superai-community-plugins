---
name: api-design-skill
description: REST and RPC API design review and OpenAPI 3.1 generation skill: lint endpoint paths (plural nouns, casing, nesting depth, verb leaks, versioning), validate status codes, pagination, and error envelopes, score Richardson maturity, and produce OpenAPI 3.1 skeletons from concise routes. / REST/RPC API 设计评审与 OpenAPI 3.1 骨架生成技能包。
---

# API Design Review Skill / API 设计评审技能包

Use this skill whenever designing new HTTP APIs, reviewing endpoint proposals, auditing REST conventions, or bootstrapping an OpenAPI 3.1 specification.
当设计新 HTTP API、评审接口草案、审计 REST 规范或快速生成 OpenAPI 3.1 骨架时使用本技能。

## Design Principles / 设计原则

1. **Resource-Oriented Paths / 资源导向路径**: Use plural nouns (`/v1/orders`, `/v1/users/{id}/invoices`), avoid action verbs inside CRUD paths, and limit nesting depth (prefer <= 2 parent-child hops).
2. **Consistent Naming & Versioning / 统一命名与版本**: Pick one segment casing style (default `kebab-case`), avoid trailing slashes, use `{param}` braces, and prefix public routes with a major version (`/v1` or `/api/v1`).
3. **HTTP Semantics / 准确 HTTP 语义**: Match method to status codes (`POST` -> `201`/`202`, `DELETE` -> `204`/`200`/`202`, `GET` -> `200`, `PUT`/`PATCH` -> `200`/`204`). Never return `200 OK` wrapping an error body.
4. **Predictable Pagination & Errors / 可预期分页与错误**: Standardize on one pagination scheme across collection endpoints (`cursor`/`limit` or `page`/`page_size`) and a uniform error envelope (RFC 9457 Problem Details or structured `error.code` + `error.message` + `request_id`).

## Recommended Workflow / 推荐工作流

1. **Lint Endpoint Paths (`lint_paths`)**: Check plural nouns, casing consistency, verb leaks, nesting depth, trailing slashes, parameter syntax, and versioning.
2. **Validate Conventions (`validate_conventions`)**: Audit HTTP method/status mappings, pagination parameter consistency, and error envelope schema compliance.
3. **Score Maturity (`score_maturity`)**: Assess Richardson Maturity Model (Levels 0-3), naming consistency, and overall quality score (`A`-`D`) with prioritized fixes.
4. **Generate OpenAPI 3.1 (`generate_openapi`)**: Turn concise route specs (e.g., `"GET /v1/users -> List users"`) into a valid OpenAPI 3.1.0 skeleton with path params, pagination queries, and error schemas.
5. **Run Full Review (`review_api_spec`)**: Combine all checks into a single shareable Markdown review report.

## API Review Checklist / 评审清单

- [ ] All public routes share a consistent major version prefix (`/v1` or `/api/v1`).
- [ ] Segments use consistent casing (`kebab-case` recommended) with no trailing slash.
- [ ] Collection resources use plural nouns; verbs only appear in explicit RPC suffixes (e.g., `:cancel`).
- [ ] Nesting depth stays concise (<= 3 resource segments / <= 2 `{id}` hops).
- [ ] `POST` creation returns `201`; `DELETE` returns `204` or `200`; validation errors return `400` or `422`.
- [ ] All list endpoints share one pagination convention.
- [ ] Error responses follow a single consistent schema including a machine-readable code and message.
- [ ] OpenAPI 3.1 skeleton defines `info`, `servers`, `paths`, and reusable error schemas.

## Example / 示例

```python
from src.api_design_skill import handle_tool

review = handle_tool(
    "review_api_spec",
    {
        "title": "Orders API",
        "routes": [
            "GET /v1/orders -> List orders",
            "POST /v1/orders -> Create order",
            "GET /v1/orders/{order_id} -> Get order",
            "POST /v1/orders/{order_id}:cancel -> Cancel order",
        ],
    },
)
print(review["result"]["maturity"]["grade"])
```

## Anti-Patterns to Avoid / 应避免的反模式

- `POST /getUsers` or `GET /deleteOrder?id=1` (RPC verb leaks over wrong HTTP methods).
- Mixing `/v1/order_items` and `/v1/shippingAddresses` in the same API surface.
- Deep paths like `/v1/orgs/{o}/teams/{t}/projects/{p}/tasks/{k}/comments` when flat sub-resources work better.
- Returning `200 OK` with `{"ok": false, "error": "not found"}` instead of HTTP `404`.
