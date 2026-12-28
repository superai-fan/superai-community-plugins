# 1D Kalman & Signal Smoothing Kit / 一维卡尔曼与信号平滑工具

Pure-Python 3.12 stdlib 1D signal denoising and forecasting toolkit implementing discrete Kalman filtering, Holt double exponential smoothing, Hampel outlier despiking, and SNR/RMSE comparison metrics.
纯 Python 3.12 标准库一维信号平滑与去噪工具包，支持离散卡尔曼滤波、Holt 双指数平滑、Hampel 脉冲剔除与滤波效果对比，零外部依赖、零联网调用。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Discrete 1D Kalman Filter**: Tracks latent signal state with tunable process variance `q` and measurement variance `r`, outputting smoothed estimates, Kalman gains, and posterior uncertainties.
  **离散一维卡尔曼滤波**：输出平滑估计、卡尔曼增益与后验协方差轨迹。
- **Holt Double Exponential Smoothing**: Captures level and trend components for smooth tracking and multi-step ahead forecasts.
  **Holt 双指数平滑**：同时建模水平与趋势并支持多步预测。
- **Hampel Outlier Despiker**: Uses rolling median and scaled MAD to replace isolated spikes without smearing step transitions.
  **Hampel 毛刺消除**：稳健替换孤立尖刺而保留真实跳变沿。
- **Filter Quality Comparison**: Computes RMSE, MAE, roughness reduction, and SNR (dB) comparing raw vs filtered or ground-truth signals.
  **滤波质量评估**：量化均方根误差、平滑度改善与信噪比提升。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `kalman_filter_1d` | Smooth a 1D signal using a discrete scalar Kalman filter returning estimates and gains. |
| `holt_smooth` | Apply Holt double exponential smoothing with optional multi-step forecast. |
| `hampel_despike` | Detect and replace isolated spikes using a rolling MAD Hampel filter. |
| `signal_metrics` | Compute RMSE, MAE, max error, SNR (dB), and roughness reduction between signals. |
| `compare_filters` | Run Kalman, Holt, and Hampel on a signal and compare RMSE/roughness against target or raw. |

## CLI Usage / 命令行用法

```bash
python -m src.kalman_1d_filter --list-tools
python -m src.kalman_1d_filter --tool kalman_filter_1d --args '{"values": [10, 12, 9, 11, 10], "q": 0.1, "r": 1.0}'
```

## Python API Example / Python 调用示例

```python
from src.kalman_1d_filter import handle_tool

out = handle_tool("hampel_despike", {"values": [1, 1, 1, 50, 1, 1, 1], "window": 2})
print(out["ok"], out["result"]["spike_indices"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
