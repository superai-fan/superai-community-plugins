# Perceptual OKLCH Gradient & SVG Mesh Studio (`superai-gradient-mesh-svg`)

Pure Python 3.12 stdlib studio for banding-free OKLCH gradients, progressive sRGB fallback stops, and soft radial-mesh SVG backgrounds.

纯 Python 3.12 标准库实现的 OKLCH 平滑渐变、sRGB 回退色标与柔和 SVG 网格壁纸工坊。

## Features / 核心功能

- **OKLCH Interpolation / OKLCH 感知插值**: Interpolates color stops smoothly through Oklab/OKLCH with shortest or longest hue arcs and sRGB gamut mapping.
- **Progressive CSS Fallback / 渐进增强 CSS**: Emits both dense sRGB hex fallback gradients and modern `in oklch` CSS declarations.
- **Radial-Mesh SVG / SVG 径向网格壁纸**: Deterministic seeded blob placement with crisp radial falloff and zero external dependencies.
- **Overlay Contrast Advisor / 文字遮罩建议**: Evaluates worst-case WCAG contrast across stops and suggests minimum dark/light scrim opacity.

## Tools / MCP 工具

| Tool | Description |
| --- | --- |
| `generate_oklch_gradient` | Interpolate 2+ hex stops in OKLCH space and emit CSS linear/radial gradient with fallback stops. |
| `generate_mesh_svg` | Generate a deterministic soft radial-mesh SVG wallpaper from a palette and seed. |
| `audit_gradient_overlay` | Audit worst-case WCAG text contrast across gradient stops and compute recommended scrim opacity. |
| `list_gradient_presets` | Return curated multi-color harmonic presets ready for hero sections and slides. |

## CLI Usage / 命令行用法

```bash
python -m src.gradient_mesh_svg --list-tools

python -m src.gradient_mesh_svg --tool generate_oklch_gradient --args '{"stops": ["#2563eb", "#10b981"], "steps": 7, "angle_deg": 135}'

python -m src.gradient_mesh_svg --tool generate_mesh_svg --args '{"colors": ["#0f172a", "#2563eb", "#06b6d4", "#8b5cf6"], "seed": 42}'
```

## License / 许可

MIT — Copyright (c) 2026 SuperAI Open-Source Community.
