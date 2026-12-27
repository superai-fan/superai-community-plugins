# DSP Wave Filters / 数字信号滤波工具箱

Pure-Python 1D digital signal processing filter toolkit supporting FIR/IIR filtering, moving-average and Savitzky-Golay smoothing, direct convolution, frequency magnitude response analysis, and linear signal resampling.

纯 Python 一维数字信号处理工具箱，提供 FIR/IIR 滤波、移动平均与 Savitzky-Golay 平滑、卷积、频响幅值曲线计算及线性重采样。

## Features / 核心功能

- **Moving Average / FIR (`apply_fir`)**: Convolve signals with custom FIR kernels or auto-generated boxcar/Hann moving-average taps (`mode`: `full`, `same`, `valid`).
- **IIR Filter (`apply_iir`)**: Arbitrary rational difference equation `(b, a)` filtering plus built-in 1st-order RC low-pass and high-pass helpers.
- **Savitzky-Golay (`smooth_savgol`)**: Polynomial least-squares smoothing (odd window, arbitrary polynomial order) computed via pure-Python Vandermonde normal equations.
- **Frequency Response (`freq_response`)**: Evaluate `|H(e^{jω})|` linear magnitude, dB magnitude, and phase across `n_bins` normalized frequency points.
- **Resample Signal (`resample_linear`)**: Upsample or downsample 1D signals to a target sample count or rate ratio via linear interpolation.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `apply_fir` | Apply FIR kernel or boxcar/Hann moving average | 应用 FIR 卷积核或移动平均滤波 |
| `apply_iir` | Apply IIR (b, a) filter or 1st-order low/high-pass | 应用 IIR 差分方程或一阶低通/高通 |
| `smooth_savgol` | Smooth signal with Savitzky-Golay polynomial filter | 使用 Savitzky-Golay 多项式平滑信号 |
| `freq_response` | Compute digital filter magnitude/phase response | 计算滤波器幅频与相频响应 |
| `resample_linear` | Linearly resample 1D signal to new length/rate | 对一维信号执行线性重采样 |

## CLI Usage / 命令行用法

```bash
python -m src.dsp_wave_filters --list-tools
python -m src.dsp_wave_filters --tool apply_fir --args '{"signal": [0,0,1,0,0], "kernel": [0.25,0.5,0.25], "mode": "same"}'
```

## Python API Example / Python 调用示例

```python
from src.dsp_wave_filters import handle_tool

res = handle_tool("smooth_savgol", {"signal": [1, 2, 3, 4, 5, 6, 7], "window": 5, "poly_order": 2})
print(res["result"]["output"])
```

## License / 许可证

MIT License. Copyright (c) 2026 SuperAI Open-Source Community.
