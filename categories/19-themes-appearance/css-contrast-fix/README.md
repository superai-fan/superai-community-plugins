# Automatic WCAG Color Contrast Auto-Tuner (`superai-css-contrast-fix`)

Pure Python 3.12 stdlib OKLCH contrast solver that repairs inaccessible colors with minimal perceptual shift.

纯 Python 3.12 标准库实现的 WCAG 对比度自动微调修复器，保持品牌色相并最小化色差。

## Features / 核心功能

- **Minimal-Shift OKLCH Solver / 最小色差 OKLCH 求解**: Binary-searches both lighter and darker directions in OKLCH space with sRGB gamut mapping, selecting the smallest perceptual Delta-E fix.
- **Batch Token Tuning / 批量色板修复**: Repairs an entire foreground token map against one reference background.
- **CSS Block Autofixer / CSS 自动修复**: Detects `color` + `background`/`background-color` pairs inside CSS rule blocks and patches failing colors in place.

## Tools / MCP 工具

| Tool | Description |
| --- | --- |
| `fix_color_contrast` | Adjust a foreground hex color minimally in OKLCH lightness to reach a target WCAG ratio against a background. |
| `fix_palette_against_bg` | Batch-tune a dictionary of named hex colors against a common surface background. |
| `autofix_css_contrast` | Scan CSS rules containing `color` and `background(-color)` hex pairs and rewrite failing colors with receipts. |
| `pick_accessible_ink` | Compare dark vs light ink options against a surface color and return the higher-contrast choice. |

## CLI Usage / 命令行用法

```bash
python -m src.css_contrast_fix --list-tools

python -m src.css_contrast_fix --tool fix_color_contrast --args '{"foreground": "#94a3b8", "background": "#ffffff", "target_ratio": 4.5}'

python -m src.css_contrast_fix --tool autofix_css_contrast --args '{"css": ".btn { color: #cbd5e1; background: #ffffff; }"}'
```

## License / 许可

MIT — Copyright (c) 2026 SuperAI Open-Source Community.
