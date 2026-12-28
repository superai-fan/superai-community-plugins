---
name: graphql-api-skill
description: GraphQL schema design-review skill: audit query depth and complexity exposure, Relay Connection pagination, nullability defaults, enum evolution, breaking schema diffs, and deprecation hygiene. / GraphQL Schema 设计评审技能包。
---

# GraphQL Schema Review Skill / GraphQL 设计评审技能包

Use this skill when designing, reviewing, or evolving **GraphQL SDL schemas** and validating query depth/complexity budgets.
在设计、评审或演进 **GraphQL SDL Schema** 及治理查询深度/复杂度风险时使用本技能。

## Core Principles / 核心原则

1. **Paginate Lists via Relay Connections / 列表使用 Relay 分页**: Prefer `OrderConnection` (`edges`/`pageInfo`) over unbounded `[Order!]!` lists.
2. **Bound Query Depth & Complexity / 限制深度与复杂度**: Enforce `max_depth` and `max_complexity` gates to stop denial-of-service style nested queries.
3. **Evolve Safely / 安全演进**: Never delete fields abruptly—annotate `@deprecated(reason: "...")` first. Keep output fields nullable where partial errors should degrade gracefully.
4. **Consistent Naming / 统一命名**: `PascalCase` types/inputs/enums, `camelCase` fields, and `SCREAMING_SNAKE_CASE` enum values.

## Recommended Workflow / 推荐工作流

1. **Audit Schema (`audit_schema`)**: Check naming conventions, unbounded lists, mutation payloads, and `@deprecated` reason hygiene.
2. **Audit Nullability & Enums (`audit_nullability_and_enums`)**: Flag uppercase/lowercase enum drift and risky non-null output/list defaults.
3. **Analyze Query Risk (`analyze_query_risk`)**: Measure nesting depth, field count, alias amplification, and complexity score against ceilings.
4. **Diff Schema Evolution (`diff_schema_evolution`)**: Compare `v1` vs `v2` SDL for breaking removals and type changes.
5. **Render Review Report (`render_review_report`)**: Export a clean Markdown GraphQL design-review report.

## Example / 示例

```python
from src.graphql_api_skill import handle_tool

sdl = """
type Query {
  orders(first: Int): OrderConnection
}
type OrderConnection {
  edges: [OrderEdge]
  pageInfo: PageInfo!
}
"""
out = handle_tool("audit_schema", {"sdl": sdl})
print(out["result"]["score"])
```
