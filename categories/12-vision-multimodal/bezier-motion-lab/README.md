# Bezier & Spring Motion Lab / 贝塞尔缓动与弹簧动效曲线实验室

Pure-Python 3.12 stdlib cubic-bezier easing and damped-spring physics curve analyzer, CSS snippet generator, and accessible SVG curve previewer.
纯 Python 3.12 标准库贝塞尔缓动与阻尼弹簧曲线分析、CSS 片段导出与 SVG 预览插件。

- Homepage: <https://superai.fan/plugins/bezier-motion-lab>
- License: MIT

## Features / 核心功能

- **Cubic-Bezier Sampling**: Evaluates `(x1, y1, x2, y2)` with Newton-Raphson inversion for exact progress-over-time samples and velocity profiles.
  **三次贝塞尔采样**：使用牛顿迭代求解进度曲线与速度剖面。
- **Curve Classification**: Detects overshoot, anticipation, monotonicity, slopes, and nearest standard CSS easing preset.
  **曲线分类**：识别过冲、预备回弹、单调性及最接近的标准 CSS 缓动预设。
- **Spring Physics Simulator**: Models damped harmonic oscillators (`stiffness`, `damping`, `mass`) and generates keyframe samples plus CSS `linear(...)` timing functions.
  **弹簧物理模拟**：模拟阻尼谐振子并输出关键帧与 CSS `linear(...)` 近似。
- **SVG Preview & CSS Snippets**: Emits dark/light accessible SVG curve plots with control handles and ready-to-use CSS timing snippets.
  **SVG 预览与 CSS 片段**：输出带控制柄的明暗主题 SVG 曲线图及 CSS 过渡代码。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `sample_bezier` | Sample a cubic-bezier easing curve across `steps` points with overshoot metrics. |
| `classify_curve` | Classify monotonicity, overshoot/anticipation, and nearest CSS preset. |
| `simulate_spring` | Simulate a damped spring and emit settling time, keyframes, and CSS `linear()`. |
| `render_curve_svg` | Render an accessible dark/light SVG preview for a bezier or spring curve. |
| `generate_css_snippets` | Emit CSS `transition-timing-function` and `@keyframes` snippets. |

## CLI Usage / 命令行用法

```bash
python -m src.bezier_motion_lab --list-tools
python -m src.bezier_motion_lab --tool classify_curve --args '{"x1":0.34,"y1":1.56,"x2":0.64,"y2":1}'
```

## Python API Example / Python 调用示例

```python
from src.bezier_motion_lab import handle_tool

out = handle_tool("simulate_spring", {"stiffness": 180, "damping": 18, "mass": 1.0})
print(out["ok"], out["result"]["regime"], out["result"]["settling_time_s"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
