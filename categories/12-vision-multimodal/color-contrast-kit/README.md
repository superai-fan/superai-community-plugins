# Color Contrast & Accessibility Kit / WCAG 色彩对比度与无障碍配色工具

Pure-Python 3.12 stdlib WCAG 2.1/2.2 color contrast checker, color-vision deficiency simulator, and palette ramp generator with zero external dependencies and zero network calls.
纯 Python 3.12 标准库 WCAG 色彩对比度检测、色盲模拟与设计色阶生成插件，零外部依赖、零网络调用。

- Homepage: <https://superai.fan/plugins/color-contrast-kit>
- License: MIT

## Features / 核心功能

- **Color Format Parsing**: Supports `#RGB`, `#RRGGBB`, `rgb()`, `rgba()`, and `hsl()` notation with alpha compositing.
  **多格式解析**：支持 `#RGB`、`#RRGGBB`、`rgb()`、`rgba()` 与 `hsl()` 颜色解析及透明度混合。
- **WCAG 2.1/2.2 Contrast Checks**: Computes relative luminance, contrast ratio, and AA/AAA pass/fail for normal text, large text, and UI components.
  **WCAG 评级**：计算相对亮度与对比度，输出正文、大字号与 UI 组件的 AA/AAA 达标状态。
- **CVD Simulation**: Simulates `protanopia`, `deuteranopia`, and `tritanopia` shifts and evaluates simulated contrast deltas.
  **色盲模拟**：模拟红/绿/蓝色盲视觉差异及对比度偏移。
- **Auto-Tuning & Token Ramps**: Finds the nearest lightness-adjusted passing color and builds 50–950 tonal scales with accessible foreground pairings.
  **自动调色与色阶**：自动寻找满足目标对比度的最近色彩并生成 50–950 设计系统色阶。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `check_contrast` | Evaluate WCAG 2.1/2.2 luminance and contrast ratios for a foreground/background pair. |
| `simulate_colorblind` | Simulate protanopia, deuteranopia, and tritanopia appearance and contrast delta. |
| `suggest_accessible_color` | Adjust foreground or background lightness to satisfy a target contrast ratio. |
| `generate_palette_ramp` | Generate a 50–950 tonal color ramp with accessible text color recommendations. |
| `audit_palette` | Audit multiple fg/bg theme pairs and flag low-contrast or CVD-confusable tokens. |

## CLI Usage / 命令行用法

```bash
python -m src.color_contrast_kit --list-tools
python -m src.color_contrast_kit --tool check_contrast --args '{"foreground":"#1f2937","background":"#ffffff"}'
```

## Python API Example / Python 调用示例

```python
from src.color_contrast_kit import handle_tool

out = handle_tool("suggest_accessible_color", {
    "foreground": "#94a3b8",
    "background": "#ffffff",
    "target_ratio": 4.5,
})
print(out["ok"], out["result"]["suggested_color"], out["result"]["ratio"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
