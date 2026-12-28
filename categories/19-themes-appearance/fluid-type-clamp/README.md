# Fluid CSS clamp() Typography Scale Builder (`superai-fluid-type-clamp`)

Pure Python 3.12 stdlib generator for exact viewport-interpolated CSS `clamp()` type scales with WCAG 1.4.4 200% zoom checks.

纯 Python 3.12 标准库实现的精确 CSS `clamp()` 流式字阶编译器与 WCAG 200% 缩放合规校验器。

## Features / 核心功能

- **Exact Linear Interpolation / 精确线性插值**: Solves slope (`vw`) and y-intercept (`rem`) between `(min_vw, min_px)` and `(max_vw, max_px)`.
- **WCAG 1.4.4 Zoom Check / 200% 缩放校验**: Verifies `max_px <= 2.5 * min_px` so browser zoom scales text cleanly to at least 200%.
- **Fluid Scale Ramps / 完整流式字阶**: Pairs different modular ratios at mobile vs desktop viewports with optical `line-height` interpolation.
- **CSS & JSON Export / 令牌导出**: Generates `:root` custom properties and utility token maps.

## Tools / MCP 工具

| Tool | Description |
| --- | --- |
| `compute_clamp` | Calculate a single exact CSS `clamp()` expression with slope, intercept, and WCAG 200% zoom check. |
| `build_fluid_scale` | Generate a multi-step fluid typography scale pairing mobile and desktop modular ratios. |
| `check_zoom_compliance` | Verify whether a `clamp(min, preferred, max)` rule scales to 200% at browser zoom. |
| `export_fluid_css` | Export a complete `:root` CSS typography stylesheet with fluid sizes and optical line-heights. |

## CLI Usage / 命令行用法

```bash
python -m src.fluid_type_clamp --list-tools

python -m src.fluid_type_clamp --tool compute_clamp --args '{"min_px": 18, "max_px": 48, "min_vw": 360, "max_vw": 1280}'

python -m src.fluid_type_clamp --tool export_fluid_css --args '{"prefix": "type"}'
```

## License / 许可

MIT — Copyright (c) 2026 SuperAI Open-Source Community.
