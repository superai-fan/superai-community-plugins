# CSS @layer Cascade Auditor (`superai-css-layers-audit`)

Offline CSS `@layer` ordering, cascade-layer override, and unlayered-style leak auditor.
离线审计 CSS `@layer` 声明顺序、级联层块、未分层样式泄漏与 `!important` 反转风险。

## Features / 核心功能

- Extract upfront `@layer reset, base, components, utilities;` order declarations and named/anonymous `@layer { ... }` blocks.
- Flag unlayered rules that silently override every layered rule regardless of specificity.
- Detect undeclared layer names missing from the upfront `@layer` order statement and duplicate order entries.
- Flag `!important` declarations inside `@layer` blocks (which invert normal layer priority).
- Suggest a clean canonical `@layer` declaration and migration checklist.

## Tools / 工具列表

| Tool | Description |
| --- | --- |
| `extract_css_layers` | Parse `@layer` order declarations, layer blocks, and unlayered rule selectors from CSS. |
| `audit_layer_leaks` | Detect unlayered-style leaks, undeclared layers, anonymous layers, and duplicate order items. |
| `audit_layer_important` | Flag `!important` declarations inside `@layer` blocks that invert cascade precedence. |
| `compare_layer_precedence` | Explain which of two layers (or unlayered styles) wins for normal and `!important` declarations. |
| `layers_audit_summary` | Combine extraction, leak audit, and `!important` check into a single score and refactor plan. |

## CLI Usage / 命令行用法

```bash
python -m src.css_layers_audit --list-tools
python -m src.css_layers_audit --tool layers_audit_summary --args '{"css": "@layer base, theme; @layer base { body { margin: 0; } } .leak { color: red; }"}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

css = "@layer reset, base, utilities; @layer base { p { color: #333; } } @layer utilities { .muted { color: #666; } }"
res = handle_tool("layers_audit_summary", {"css": css})
assert res["ok"] is True
print(res["result"]["overall_score"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
