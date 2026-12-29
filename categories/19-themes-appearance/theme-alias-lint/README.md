# Semantic-to-Primitive Token Layer Auditor (`theme-alias-lint`)

语义令牌到基础色板分层引用审计器 — Pure Python 3.12 stdlib MCP plugin verifying three-tier design token architectures (`primitive` -> `semantic` -> `component`) for direct primitive leaks, hardcoded literals, inverted tier references, broken aliases, and circular cycles.

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `lint_token_layers` | Audit three-tier token hierarchy for leaks, literals, cycles, and broken refs / 审计三层令牌引用规范 |
| `trace_alias_chain` | Trace a token alias chain across layers to its final resolved value / 追踪令牌引用链路至基础值 |
| `find_unused_primitives` | Detect primitive tokens unreferenced by semantic or component layers / 查找未被引用基础令牌 |
| `build_layer_summary` | Summarize per-tier counts, alias ratio, and Mermaid flow diagram / 汇总各层令牌统计与流向图 |

## CLI Usage / 命令行用法

```bash
python -m src.theme_alias_lint --list-tools
python -m src.theme_alias_lint --tool lint_token_layers --args '{"tokens": {"primitive": {"blue": "#2563eb"}, "semantic": {"accent": "{primitive.blue}"}, "component": {"btn-bg": "{semantic.accent}"}}}'
```

## Testing / 测试

```bash
python -m pytest -q
```
