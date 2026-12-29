# Spline Interp Kit / 样条插值曲线工具

Pure-Python 1D interpolation and resampling toolkit supporting natural/clamped cubic splines, monotone PCHIP, Catmull-Rom curves, and piecewise linear interpolation with exact derivatives and definite integrals.

纯 Python 一维插值与重采样工具箱，支持自然与夹持三次样条、保单调 PCHIP、Catmull-Rom 及分段线性插值，提供解析导数与精确积分计算。

## Features / 核心功能

- **Cubic Spline (`fit_cubic_spline`)**: Solve tridiagonal system for natural or clamped cubic splines, returning segment coefficients `[a, b, c, d]`, evaluated samples, first/second derivatives, and total integral.
- **PCHIP (`eval_pchip`)**: Fritsch-Carlson monotone piecewise cubic Hermite interpolation avoiding overshoot on step/monotone data.
- **Catmull-Rom (`eval_catmull_rom`)**: Smooth tension-tunable Catmull-Rom interpolation across ordered knot sequences.
- **Resample Curve (`resample_curve`)**: Uniformly resample data onto `n` evenly spaced points using `linear`, `cubic`, `pchip`, or `catmull_rom`.
- **Integrate & Differentiate (`integrate_spline`)**: Compute exact definite integral over `[a, b]` and first/second derivatives at query positions.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `fit_cubic_spline` | Fit natural or clamped cubic spline and evaluate queries | 拟合自然/夹持三次样条并在查询点求值 |
| `eval_pchip` | Evaluate shape-preserving monotone PCHIP curve | 计算保单调 PCHIP 曲线值与导数 |
| `eval_catmull_rom` | Evaluate Catmull-Rom spline with adjustable tension | 计算可调张力的 Catmull-Rom 曲线 |
| `resample_curve` | Uniformly resample curve via chosen interpolator | 使用指定插值方法均匀重采样曲线 |
| `integrate_spline` | Definite integral over `[a, b]` and derivative queries | 计算区间定积分与指定位置导数 |

## CLI Usage / 命令行用法

```bash
python -m src.spline_interp_kit --list-tools
python -m src.spline_interp_kit --tool fit_cubic_spline --args '{"x": [0,1,2,3], "y": [0,1,4,9], "queries": [0.5,1.5,2.5]}'
```

## Python API Example / Python 调用示例

```python
from src.spline_interp_kit import handle_tool

res = handle_tool(
    "integrate_spline",
    {"x": [0, 1, 2, 3], "y": [0, 2, 4, 6], "method": "cubic", "a": 0, "b": 3},
)
print(res["result"]["integral"])  # 9.0
```

## License / 许可证

MIT License. Copyright (c) 2026 SuperAI Open-Source Community.
