# GraphQL Schema Review Skill / GraphQL 设计评审技能包

Pure-Python 3.12 stdlib GraphQL SDL design-review toolkit covering Relay pagination, query depth/complexity analysis, nullability & enum audits, breaking diffs, and deprecation hygiene.
纯 Python 3.12 标准库实现的 GraphQL Schema 设计评审技能包。

- Homepage: <https://superai.fan/plugins/graphql-api-skill>
- License: MIT

## Features / 核心功能

- **SDL Convention Audit**: Checks `PascalCase`/`camelCase`/`SCREAMING_SNAKE_CASE` naming, unbounded lists lacking Relay Connection, and `@deprecated` missing `reason`.
  **SDL 规范审计**：检查命名风格、未分页列表与弃用原因完整性。
- **Query Depth & Complexity**: Computes max depth, alias count, selection count, and complexity score against policy caps.
  **查询深度与复杂度**：预防深层嵌套与别名放大查询。
- **Nullability & Enum Audit**: Checks non-null error blast radius and enum naming/evolution hygiene.
  **可空性与枚举检查**：降低局部错误导致的整块响应失败风险。
- **Breaking Evolution Diff**: Compares v1 vs v2 SDL for removed types/fields/enum values and type changes.
  **破坏性变更对比**：自动识别不兼容演进。
- **Markdown Review Report**: Produces a shareable design-review report.
  **评审报告导出**：输出规范 Markdown 文档。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `audit_schema` | Audit GraphQL SDL naming, Relay pagination, and deprecation hygiene. |
| `analyze_query_risk` | Measure query nesting depth, alias count, and complexity score. |
| `audit_nullability_and_enums` | Inspect enum conventions and non-null field defaults. |
| `diff_schema_evolution` | Diff old vs new SDL for breaking changes. |
| `render_review_report` | Render a Markdown GraphQL schema review report. |

## CLI Usage / 命令行用法

```bash
python -m src.graphql_api_skill --list-tools
python -m src.graphql_api_skill --tool analyze_query_risk --args '{"query": "{ a { b { c { d } } } }"}'
```

## Python API Example / Python 调用示例

```python
from src.graphql_api_skill import handle_tool

out = handle_tool("audit_schema", {"sdl": "type User { id: ID! name: String }"})
print(out["ok"], out["result"]["score"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
