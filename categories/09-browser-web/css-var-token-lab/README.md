# CSS Design Token Graph Auditor / CSS 变量与设计令牌审计器

Pure-Python 3.12 stdlib CSS custom-property (`--*`) design-token dependency graph auditor.
纯 Python 3.12 标准库 CSS 自定义属性（`--*`）设计令牌依赖图与主题审计插件。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Token Graph Extraction**: Extracts `--token` declarations per selector scope and nested `var(--name, fallback)` references.
  **令牌依赖提取**：按选择器作用域提取全部 `--token` 声明及嵌套 `var()` 引用关系。
- **Circular Reference Detection**: Runs DFS cycle detection across the token dependency graph to catch direct and transitive loops.
  **循环引用检测**：使用 DFS 检测直接与间接的 `var()` 死循环依赖。
- **Unused / Undefined / Fallback Audit**: Finds undefined tokens lacking fallbacks, unused defined tokens, and duplicate declarations.
  **完整度审计**：定位未定义且无回退值的变量、未引用变量及重复定义。
- **Theme Parity & Resolution**: Compares light vs dark theme CSS blocks for missing overrides and resolves chained token references.
  **主题对称与链式求值**：对比明暗主题变量覆盖差异并展开多级变量引用。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `extract_css_tokens` | Extract custom property declarations and `var()` usages by selector scope. |
| `audit_token_graph` | Detect circular references, undefined/unused tokens, and missing fallbacks. |
| `check_theme_parity` | Compare two theme CSS scopes (e.g. `:root` vs `.dark`) for missing token overrides. |
| `resolve_token_value` | Resolve a CSS token through chained `var()` references while catching cycles. |
| `export_tokens_json` | Export extracted `:root` design tokens as a flat or nested JSON map. |

## CLI Usage / 命令行用法

```bash
python -m src.css_var_token_lab --list-tools
python -m src.css_var_token_lab --tool audit_token_graph --args '{"css": ":root { --a: var(--b); --b: var(--a); }"}'
```

## Python API Example / Python 调用示例

```python
from src.css_var_token_lab import handle_tool

out = handle_tool("audit_token_graph", {"css": ":root { --bg: #fff; } .app { color: var(--fg); }"})
print(out["ok"], out["result"]["undefined_tokens"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
