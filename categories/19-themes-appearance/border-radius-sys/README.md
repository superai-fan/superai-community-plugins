# Nested Border-Radius & Surface Geometry Kit (`superai-border-radius-sys`)

Pure Python 3.12 stdlib concentric border-radius calculator, nesting auditor, and SVG geometry previewer.

纯 Python 3.12 标准库实现的同心嵌套圆角几何计算器、偏差审计与 SVG 预览工坊。

## Features / 核心功能

- **Concentric Nesting Math / 同心圆角公式**: Computes exact `r_inner = max(0, r_outer - padding)` recursively across N nested containers.
- **Cohesive Radius Scales / 圆角令牌体系**: Presets for `sharp`, `crisp`, `balanced`, `soft`, and `playful` aesthetics with CSS `:root` export.
- **Nesting Drift Audit / 嵌套偏差审计**: Flags pinched or mismatched inner corners in UI component trees.
- **Standalone SVG Preview / SVG 预览**: Renders concentric rounded-rectangle frames with zero external dependencies.

## Tools / MCP 工具

| Tool | Description |
| --- | --- |
| `compute_nested_radii` | Compute concentric corner radii across 1 or more nested container paddings from an outer radius. |
| `generate_radius_scale` | Generate a semantic CSS/JSON radius scale (`none` through `full`) for a style preset. |
| `audit_nesting_pair` | Audit an `(outer_radius, padding, inner_radius)` triple for visual pinching or gaps. |
| `render_concentric_svg` | Render a standalone SVG diagram illustrating concentric nested surface corners. |

## CLI Usage / 命令行用法

```bash
python -m src.border_radius_sys --list-tools

python -m src.border_radius_sys --tool compute_nested_radii --args '{"outer_radius_px": 24, "paddings_px": [8, 6]}'

python -m src.border_radius_sys --tool generate_radius_scale --args '{"preset": "balanced"}'
```

## License / 许可

MIT — Copyright (c) 2026 SuperAI Open-Source Community.
