# UI Motion & Spring Easing Studio (`superai-motion-curve-studio`)

Pure Python 3.12 stdlib motion physics and easing token generator for modern CSS and UI systems.

纯 Python 3.12 标准库实现的贝塞尔缓动与阻尼弹簧物理动效工坊。

## Features / 核心功能

- **Cubic-Bezier Solver / 三次贝塞尔求解**: Newton-Raphson + bisection root-finder with overshoot, undershoot, monotonicity, and velocity peak metrics.
- **Analytical Spring Physics / 阻尼弹簧解析解**: Exact closed-form solutions for underdamped, critically damped, and overdamped regimes with settling time, overshoot %, and perceptual `(duration_ms, bounce)` conversion.
- **CSS Emitters / CSS 生成器**: Outputs `linear(...)`, `@keyframes`, custom properties, and `@media (prefers-reduced-motion: reduce)` fallbacks.

## Tools / MCP 工具

| Tool | Description |
| --- | --- |
| `sample_bezier` | Sample a cubic-bezier curve or preset and compute overshoot/slope metrics. |
| `solve_spring` | Solve damped-spring physics from physical parameters, perceptual `(duration_ms, bounce)`, or preset name. |
| `emit_css_motion` | Emit CSS `linear(...)`, `@keyframes`, and optional reduced-motion media override. |
| `export_motion_tokens` | Export CSS custom-property or JSON motion token bundles with reduced-motion defaults. |

## CLI Usage / 命令行用法

```bash
python -m src.motion_curve_studio --list-tools

python -m src.motion_curve_studio --tool sample_bezier --args '{"preset": "emphasized", "samples": 12}'

python -m src.motion_curve_studio --tool solve_spring --args '{"preset": "snappy", "samples": 16}'

python -m src.motion_curve_studio --tool emit_css_motion --args '{"mode": "spring", "preset": "bouncy", "keyframe_name": "pop-in"}'

python -m src.motion_curve_studio --tool export_motion_tokens --args '{"format": "css"}'
```

## License / 许可

MIT — Copyright (c) 2026 SuperAI Open-Source Community.
