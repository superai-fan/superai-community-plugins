# FFT Spectral Signal Analyzer / FFT 频谱与信号滤波分析器

Pure-Python 3.12 stdlib radix-2 Cooley-Tukey FFT/DFT spectral analyzer with window functions, PSD peaks, THD harmonic ratios, and frequency-domain filtering.
纯 Python 3.12 标准库基-2 FFT/DFT 频谱分析插件，支持窗函数、功率谱密度峰值提取、谐波比计算与频域滤波，零外部依赖、零联网调用。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Windowed FFT / IFFT**: Applies `rect`, `hann`, `hamming`, or `blackman` windows and runs exact radix-2 FFT (with zero-padding) or general-length DFT.
  **加窗 FFT / IFFT**：自动补零至 2 的幂次或执行任意长度 DFT。
- **PSD & Dominant Frequencies**: Computes one-sided amplitude and power spectral density bins and ranks top spectral peaks.
  **功率谱与主频提取**：识别信号主频成分与归一化能量占比。
- **Harmonic Analysis (THD)**: Measures fundamental tone power and higher-order harmonics (`2f`, `3f`, ...) to estimate Total Harmonic Distortion.
  **谐波与失真比 (THD)**：量化基波与各次谐波能量分布。
- **Frequency-Domain Filtering**: Implements low-pass, high-pass, and band-pass ideal spectral masks with clean inverse FFT reconstruction.
  **频域滤波重构**：支持低通、高通与带通滤波并输出滤波后时域序列。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `compute_spectrum` | Compute windowed FFT/DFT magnitude, phase, and one-sided PSD bins. |
| `find_dominant_freqs` | Extract top-K dominant frequencies and energy shares from a sampled signal. |
| `harmonic_distortion` | Estimate Total Harmonic Distortion (THD) around a fundamental frequency. |
| `bandpass_filter` | Apply low-pass, high-pass, or band-pass filtering in the frequency domain. |
| `apply_window` | Apply `rect`, `hann`, `hamming`, or `blackman` window weights with coherent gain stats. |

## CLI Usage / 命令行用法

```bash
python -m src.fft_signal_kit --list-tools
python -m src.fft_signal_kit --tool apply_window --args '{"samples": [1, 1, 1, 1], "window": "hann"}'
```

## Python API Example / Python 调用示例

```python
import math
from src.fft_signal_kit import handle_tool

sig = [math.sin(2 * math.pi * 5 * i / 64) for i in range(64)]
out = handle_tool("find_dominant_freqs", {"samples": sig, "sample_rate": 64})
print(out["ok"], out["result"]["peaks"][0])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
