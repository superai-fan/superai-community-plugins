# KDE Density & Ridgeline SVG Forge / 核密度估计与山脊分布图 SVG 生成器

Pure-Python 3.12 stdlib Kernel Density Estimation (Gaussian & Epanechnikov) and accessible ridgeline/joyplot SVG generator with zero external dependencies and zero network calls.
纯 Python 3.12 标准库核密度估计与山脊分布图 SVG 生成插件，零外部依赖、零网络调用。

- Homepage: <https://superai.fan/plugins/chart-density-kde>
- License: MIT

## Features / 核心功能

- **Automatic Bandwidth Selection**: Supports Silverman's rule-of-thumb and Scott's rule.
  **自动带宽选择**：内置 Silverman 与 Scott 带宽估计算法。
- **Dual Kernels & Overlap Metrics**: Evaluates `gaussian` and `epanechnikov` KDE curves, checks numerical integral ≈ 1, and computes distribution overlap coefficients (OVL).
  **双核函数与重叠度**：支持高斯与 Epanechnikov 核函数，计算分布重叠系数与众数偏移。
- **Density & Ridgeline SVGs**: Renders filled density curves with rug ticks and multi-group stacked ridgeline joyplots in `light`/`dark` themes.
  **密度图与山脊图 SVG**：输出带数据须线的密度曲线与堆叠山脊图。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `estimate_bandwidth` | Compute Silverman and Scott KDE bandwidth estimates. |
| `compute_kde_curve` | Evaluate `gaussian` or `epanechnikov` KDE curve, mode, and integral. |
| `compare_distributions_kde` | Compute overlap coefficient (OVL) and mode shift between two samples. |
| `render_kde_svg` | Render an accessible dark/light filled KDE density curve SVG with rug ticks. |
| `render_ridgeline_svg` | Render an accessible dark/light stacked ridgeline/joyplot SVG. |

## CLI Usage / 命令行用法

```bash
python -m src.chart_density_kde --list-tools
python -m src.chart_density_kde --tool estimate_bandwidth --args '{"values":[10,12,13,14,15,18,20]}'
```

## Python API Example / Python 调用示例

```python
from src.chart_density_kde import handle_tool

out = handle_tool("render_ridgeline_svg", {
    "groups": [
        {"name": "Morning", "values": [10, 12, 13, 14, 15, 17]},
        {"name": "Evening", "values": [18, 20, 22, 23, 25, 27]},
    ],
    "title": "Latency Profile",
})
print(out["ok"], out["result"]["group_count"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
