# Modern CSS Reset & Cascade Layer Auditor (`superai-css-reset-audit`)

Pure Python 3.12 stdlib auditor for `@layer` cascade ordering, modern CSS resets, and element-default hygiene.

纯 Python 3.12 标准库实现的现代 CSS 重置与 `@layer` 级联层规范审计器。

## Tools / MCP 工具

| Tool | Description |
| --- | --- |
| `audit_css_reset` | Inspect CSS for `box-sizing`, margin/line-height resets, media defaults, form font inheritance, and `prefers-reduced-motion`. |
| `audit_cascade_layers` | Validate `@layer` order declarations, duplicate layer names, and unlayered style rules that override layers. |
| `generate_modern_reset` | Emit a compact modern `@layer reset { ... }` stylesheet tailored for web apps or editorial docs. |
| `lint_layer_order` | Check a declared layer list against canonical specificity order (`reset`, `tokens`, `base`, `components`, `utilities`). |

## CLI Usage / 命令行用法

```bash
python -m src.css_reset_audit --list-tools

python -m src.css_reset_audit --tool generate_modern_reset --args '{"use_layer": true}'

python -m src.css_reset_audit --tool lint_layer_order --args '{"layers": ["reset", "tokens", "base", "components", "utilities"]}'
```

## License / 许可

MIT — Copyright (c) 2026 SuperAI Open-Source Community.
