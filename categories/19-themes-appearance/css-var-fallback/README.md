# CSS Custom Property Cycle & Fallback QA (`css-var-fallback`)

CSS 变量循环引用与兜底值静态审计器 — Pure Python 3.12 stdlib MCP plugin building `var(--name, fallback)` dependency graphs to detect circular references, undefined variables, unused tokens, and missing safe fallback values.

## Tools / 工具列表

| Tool | Description (EN / ZH) |
| --- | --- |
| `audit_css_vars` | Detect cycles, undefined vars, unused vars, and missing fallbacks / 全面审计 CSS 变量依赖与兜底值 |
| `build_var_graph` | Export adjacency list, roots, leaves, max depth, and detected cycles / 构建变量引用依赖图 |
| `resolve_var_value` | Safely resolve a custom property chain with cycle protection / 安全解析变量引用链与最终值 |
| `inject_safe_fallbacks` | Emit patched CSS adding safe fallback defaults to bare `var()` calls / 自动为裸 `var()` 注入兜底值 |

## CLI Usage / 命令行用法

```bash
python -m src.css_var_fallback --list-tools
python -m src.css_var_fallback --tool audit_css_vars --args '{"css": ":root { --a: var(--b); --b: var(--a); }"}'
python -m src.css_var_fallback --tool build_var_graph --args '{"css": ":root { --bg: #fff; --card: var(--bg); }"}'
```

## Testing / 测试

```bash
python -m pytest -q
```
