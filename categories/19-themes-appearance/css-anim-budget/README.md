# CSS Animation GPU-Compositor Perf Auditor (`superai-css-anim-budget`)

Pure Python 3.12 stdlib static auditor checking CSS `@keyframes`, `transition`, and `will-change` declarations against 60fps/120fps GPU compositor budgets.

纯 Python 3.12 标准库实现的 CSS 动画合成层性能与掉帧风险静态审计器。

## Rendering Pipeline Tiers / 渲染流水线分级

- **Compositor (Cheap)**: `transform`, `opacity`, `clip-path`, `translate`, `scale`, `rotate`.
- **Paint (Moderate)**: `background-color`, `color`, `border-color`, `box-shadow`, `filter`, `backdrop-filter`.
- **Layout (Expensive)**: `top`, `left`, `right`, `bottom`, `width`, `height`, `margin`, `padding`, `font-size`.

## Tools / MCP 工具

| Tool | Description |
| --- | --- |
| `audit_animation_css` | Score CSS animations/transitions for layout thrashing, paint costs, `transition: all`, infinite loops, and `prefers-reduced-motion`. |
| `classify_css_property` | Classify a single CSS property by rendering pipeline cost and suggest compositor-friendly alternatives. |
| `suggest_reduced_motion_patch` | Generate a drop-in `@media (prefers-reduced-motion: reduce)` CSS safety override block. |
| `evaluate_frame_budget` | Estimate safe per-frame animation headroom against 60fps (16.67ms) or 120fps (8.33ms) targets. |

## CLI Usage / 命令行用法

```bash
python -m src.css_anim_budget --list-tools

python -m src.css_anim_budget --tool audit_animation_css --args '{"css": ".card { transition: all 300ms ease; }"}'

python -m src.css_anim_budget --tool classify_css_property --args '{"property": "left"}'
```

## License / 许可

MIT — Copyright (c) 2026 SuperAI Open-Source Community.
