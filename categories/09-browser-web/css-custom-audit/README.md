# CSS Flex & Mobile Viewport Linter (`superai-css-custom-audit`)

Offline CSS Flexbox anti-pattern and mobile-viewport linter for SuperAI, MCP, and DSH workflows.
离线检测 CSS Flexbox 常见反模式与移动端视口溢出/高度兼容问题。

## Features / 核心功能

- Parse CSS rule blocks for flex containers, flex items, widths, heights, overflow, and wrapping properties.
- Flag `flex: 1` / `flex-grow` children missing `min-width: 0` (or `min-height: 0` in column layouts) that cause text/grid overflow.
- Detect `flex-shrink` collapse risks, rigid fixed-pixel widths exceeding mobile viewports, and `100vh` mobile browser chrome caveats (prefer `100dvh`/`100svh`).
- Spot horizontal-scroll traps (`width: 100vw`), missing `flex-wrap: wrap` on wide flex rows, and deprecated `overflow: overlay`.
- Produce a combined mobile-readiness score and prioritized CSS fix snippets.

## Tools / 工具列表

| Tool | Description |
| --- | --- |
| `extract_flex_rules` | Extract flex containers, flex items, and viewport-sensitive sizing declarations from CSS. |
| `audit_flex_antipatterns` | Flag missing `min-width: 0`, `flex-shrink` collapse, and nowrap overflow hazards. |
| `audit_mobile_viewport` | Detect `100vh`, `100vw`, wide rigid `px` widths, and small-target mobile hazards. |
| `suggest_viewport_fixes` | Generate concrete CSS patches for flagged Flexbox and mobile-viewport rules. |
| `css_layout_summary` | Combine flex and mobile-viewport audits into a single score and remediation report. |

## CLI Usage / 命令行用法

```bash
python -m src.css_custom_audit --list-tools
python -m src.css_custom_audit --tool audit_mobile_viewport --args '{"css": ".hero { height: 100vh; width: 480px; }"}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

css = ".panel { display: flex; } .panel-body { flex: 1; overflow: hidden; } .hero { height: 100vh; }"
res = handle_tool("css_layout_summary", {"css": css})
assert res["ok"] is True
print(res["result"]["overall_score"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
