# CSS Fluid Clamp Scale Generator / CSS 流体 Clamp 字号缩放生成器

Pure-Python 3.12 stdlib generator and validator for fluid CSS `clamp()` typography and spacing scales.
纯 Python 3.12 标准库流体 CSS `clamp()` 字号与间距比例尺生成及校验插件。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Linear Slope `clamp()` Math**: Computes exact `rem` intercept + `vw` slope values between any min/max viewport and min/max size.
  **精确线性斜率计算**：根据最小/最大视口与尺寸精确求解 `rem + vw` 线性插值表达式。
- **Modular Type Scales**: Builds full fluid type ladders (`xs` through `4xl`) across classic ratios (`1.125`, `1.2`, `1.25`, `1.333`, `1.414`, `1.5`, `1.618`).
  **模块化字号阶梯**：支持多种经典排版比例尺生成完整流体字号与间距令牌。
- **WCAG Zoom-Safety Audit**: Checks whether `clamp()` expressions allow at least 200% browser zoom (WCAG 1.4.4 / SC resize text).
  **WCAG 缩放安全检查**：校验 `clamp()` 表达式是否允许用户顺利放大至 200%。
- **Viewport Sampling Table**: Evaluates computed pixel sizes across standard mobile, tablet, laptop, and desktop viewports.
  **视口采样表**：预览各主流分辨率下的实际渲染像素值。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `generate_clamp` | Compute a single fluid CSS `clamp(min, preferred, max)` formula. |
| `generate_modular_type_scale` | Generate a complete fluid typography scale and `:root` CSS tokens. |
| `generate_spacing_scale` | Generate a fluid spacing token ladder (`--space-1`..`--space-8`). |
| `audit_clamp_accessibility` | Audit a CSS `clamp()` expression for WCAG 200% zoom safety and valid bounds. |
| `sample_clamp_viewports` | Sample rendered pixel values of a `clamp()` formula across viewport widths. |

## CLI Usage / 命令行用法

```bash
python -m src.css_clamp_scale --list-tools
python -m src.css_clamp_scale --tool generate_clamp --args '{"min_px": 16, "max_px": 24, "min_vp": 375, "max_vp": 1280}'
```

## Python API Example / Python 调用示例

```python
from src.css_clamp_scale import handle_tool

out = handle_tool("generate_clamp", {"min_px": 18, "max_px": 40, "min_vp": 360, "max_vp": 1440})
print(out["ok"], out["result"]["clamp"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
