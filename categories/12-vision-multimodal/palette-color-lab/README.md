# Palette & Color Lab / 配色与色彩实验室

Pure-Python 3.12 standard-library color engineering toolkit for HEX/RGB/HSL/OKLCH conversion, WCAG 2.1 contrast auditing, harmonic palette generation, and CSS/SVG swatch export.

纯 Python 3.12 标准库实现的色彩工具箱，支持 HEX/RGB/HSL/OKLCH 近似互转、WCAG 2.1 对比度校验、和谐色板生成以及 CSS 变量/SVG 色卡导出。

## Features / 核心特性

- **Color Conversion (`convert_color`)**: Parses `#rgb`, `#rrggbb`, `rgb(...)`, or `hsl(...)` and outputs HEX, RGB, HSL, relative luminance, and approximate OKLCH values.
- **WCAG 2.1 Contrast Checker (`check_contrast`)**: Computes luminance contrast ratio and AA/AAA compliance for normal and large text.
- **Harmonic Palette Exporter (`generate_palette`)**: Builds `complementary`, `analogous`, `triadic`, `split_complementary`, or `monochrome` palettes with CSS custom properties and standalone SVG swatch strip.

## Tools / 工具规范 (SuperAI / MCP / DSH)

| Tool | Description |
|---|---|
| `convert_color` | Convert a color across HEX, RGB, HSL, and approximate OKLCH. |
| `check_contrast` | Check WCAG 2.1 contrast ratio and AA/AAA pass status between foreground and background. |
| `generate_palette` | Generate a harmonic color palette and export CSS variables and SVG swatch strip. |

## CLI Usage / 命令行用法

```bash
python src/palette_color_lab.py --list-tools
python src/palette_color_lab.py --tool check_contrast --args '{"foreground": "#ffffff", "background": "#1e3a8a"}'
```

## Python API Example / Python 调用示例

```python
from palette_color_lab import handle_tool

res = handle_tool("generate_palette", {"base": "#2563eb", "harmony": "triadic"})
assert res["ok"]
print(res["result"]["css"])
```

## License & Links / 许可证与链接

- License: MIT
- Homepage: [https://superai.fan](https://superai.fan)
- Repository: [https://github.com/superai-fan](https://github.com/superai-fan)
