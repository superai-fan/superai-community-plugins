# Tool Schema Stats / 工具规范复杂度分析器

Cross-registry MCP `TOOL_SPEC` schema complexity and hygiene analyzer. Pure Python 3.12 standard library, zero network calls.

跨注册表 MCP `TOOL_SPEC` 工具规范复杂度与卫生度分析器，纯 Python 3.12 标准库实现，零网络请求。

## Features / 核心功能

- Measure per-tool JSON Schema nesting depth, property count, required ratio, enum count, and approximate token footprint.
- Audit entire registries to surface complexity hotspots, missing descriptions, and oversized schemas.
- Estimate LLM context-window budget consumption when loading tool specs together and suggest pruning targets.
- Check tool naming conventions (`snake_case`, duplicate names, verb-prefix hints).
- Render structured Markdown complexity and budget reports.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `analyze_tool_schema` | Compute complexity and token metrics for one tool spec. | 计算单个工具规范的复杂度与令牌占用指标。 |
| `audit_registry_schemas` | Audit a batch of tool specs and rank hotspots. | 批量审计工具规范并排行复杂度热点。 |
| `estimate_context_budget` | Compare total schema token cost against a budget cap. | 评估规范总令牌占用相对上下文预算的余量。 |
| `check_naming_conventions` | Validate `snake_case`, duplicates, and length limits. | 校验工具命名格式、重复与长度上限。 |
| `render_schema_stats_report` | Render a Markdown schema complexity and budget report. | 输出 Markdown 格式的规范复杂度与预算报告。 |

## CLI Usage / 命令行用法

```bash
python -m src.tool_schema_stats --list-tools
python -m src.tool_schema_stats --tool analyze_tool_schema --args '{"tool": {"name": "list_items", "description": "List items.", "inputSchema": {"type": "object", "properties": {"limit": {"type": "integer"}}, "required": ["limit"]}}}'
```

## Python API / Python 调用示例

```python
from src.tool_schema_stats import handle_tool

spec = [{"name": "get_item", "description": "Fetch item.", "inputSchema": {"type": "object", "properties": {"item_id": {"type": "string"}}, "required": ["item_id"]}}]
res = handle_tool("audit_registry_schemas", {"tools": spec})
print(res["ok"], res["result"]["summary"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
