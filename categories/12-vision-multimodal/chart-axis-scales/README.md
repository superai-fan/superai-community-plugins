# Chart Axis Scales & Tick Planner / 图表坐标轴刻度与分箱规划工具

Pure-Python 3.12 stdlib math toolkit for chart axis scales, nice ticks, histogram binning, label collision thinning, and banking-to-45 aspect ratios.
纯 Python 3.12 标准库图表坐标轴刻度、非线性比例尺、直方图分箱与标签防重叠规划插件。

- Homepage: <https://superai.fan/plugins/chart-axis-scales>
- License: MIT

## Features / 核心功能

- **Heckbert Nice Linear Ticks**: Computes clean 1-2-5 axis bounds and tick intervals with optional zero-inclusion.
  **规整线性刻度**：使用 Heckbert 1-2-5 算法生成易读坐标范围与刻度。
- **Nonlinear Scales**: Generates `log10`, `symlog` (linear threshold around zero), and `sqrt` axis ticks and normalized `[0, 1]` positions.
  **非线性比例尺**：支持 `log10`、`symlog` 与 `sqrt` 刻度及归一化位置映射。
- **Histogram Binning**: Supports `sturges`, `scott`, `freedman_diaconis`, `equal_width`, and `quantile` bin rules.
  **直方图分箱**：支持多种经典统计学分箱规则并输出密度与计数。
- **Label Thinning & Banking**: Prevents tick-label collisions within pixel budgets and computes Cleveland's 45-degree banking aspect ratio.
  **标签抽稀与宽高比**：按像素宽度预算自动抽稀重叠标签并计算折线图最佳宽高比。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `linear_ticks` | Compute Heckbert nice linear axis bounds, step, and ticks. |
| `nonlinear_ticks` | Compute `log10`, `symlog`, or `sqrt` scale ticks and normalized positions. |
| `compute_histogram_bins` | Bin numeric data via `sturges`, `scott`, `freedman_diaconis`, `equal_width`, or `quantile`. |
| `thin_labels` | Select non-overlapping axis labels within a pixel budget. |
| `compute_banking_aspect` | Estimate Cleveland's 45-degree banking aspect ratio for line plots. |

## CLI Usage / 命令行用法

```bash
python -m src.chart_axis_scales --list-tools
python -m src.chart_axis_scales --tool linear_ticks --args '{"lo":3,"hi":97,"target_ticks":6}'
```

## Python API Example / Python 调用示例

```python
from src.chart_axis_scales import handle_tool

out = handle_tool("compute_histogram_bins", {
    "values": [1, 2, 2, 3, 5, 8, 13, 21],
    "method": "sturges",
})
print(out["ok"], out["result"]["bin_count"], out["result"]["counts"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
