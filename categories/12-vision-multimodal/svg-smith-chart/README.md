# SVG Smith & Nyquist Chart / SVG 史密斯圆图与奈奎斯特图

Pure-Python RF normalized impedance Smith chart and Nyquist polar phase-magnitude SVG generator with zero network calls and zero third-party dependencies.
纯 Python 射频归一化阻抗史密斯圆图与奈奎斯特极坐标图 SVG 生成插件，零网络请求、零第三方依赖。

## Features / 功能特性

- **Impedance ↔ Gamma Math / 阻抗与反射系数互转**: Converts normalized `z = r + jx` to `Gamma`, `|Gamma|`, phase angle, `VSWR`, return loss (dB), and mismatch loss (dB), and back to impedance/admittance.
- **RF Match Summary / 匹配性能统计**: Reports best/worst VSWR, min return loss, matched bandwidth fraction, and mean mismatch loss.
- **Smith & Nyquist SVG / 史密斯与奈奎斯特双模式**: Renders constant-R circles, clipped constant-X arcs inside the unit circle, or Nyquist polar grid with critical `(-1, 0)` marker, plus `<title>` tooltips in `light`/`dark` themes.
- **Markdown Export / Markdown 导出**: Produces a tidy frequency-sweep table.

## Tools / 工具列表

| Tool | Description / 说明 |
| --- | --- |
| `impedance_to_gamma` | Convert normalized impedances `z = r + jx` to `Gamma`, VSWR, and return loss. / 将归一化阻抗换算为反射系数、驻波比与回波损耗。 |
| `gamma_to_impedance` | Convert complex reflection coefficients back to impedance & admittance. / 将反射系数逆变换为归一化阻抗与导纳。 |
| `summarize_rf_match` | Summarize best/worst VSWR, return loss, and match ratio. / 汇总最优/最差驻波比与匹配达标率。 |
| `render_smith_svg` | Render accessible dark/light Smith chart or Nyquist polar SVG. / 渲染明暗主题无障碍史密斯圆图或奈奎斯特图 SVG。 |
| `export_rf_markdown` | Export sweep metrics as a Markdown table. / 导出频扫参数 Markdown 表格。 |

## CLI Usage / 命令行用法

```bash
python -m src.svg_smith_chart --list-tools
python -m src.svg_smith_chart --tool impedance_to_gamma --args '{"points":[{"label":"1GHz","r":1.0,"x":0.0},{"label":"2GHz","r":1.5,"x":0.8}]}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

pts = [
    {"label": "1.0 GHz", "r": 0.6, "x": -0.8},
    {"label": "1.5 GHz", "r": 0.9, "x": -0.2},
    {"label": "2.0 GHz", "r": 1.0, "x": 0.0},
    {"label": "2.5 GHz", "r": 1.3, "x": 0.5},
]
result = handle_tool("render_smith_svg", {"points": pts, "mode": "smith", "title": "Antenna Sweep", "theme": "dark"})
assert result["ok"] is True
svg_markup = result["result"]["svg"]
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
