# FFT Spectrogram Kit / 短时傅里叶频谱图分析工具

Pure-Python Short-Time Fourier Transform (STFT) spectrogram and spectral-feature extraction toolkit with radix-2 FFT, selectable windows (`hann`, `hamming`, `blackman`, `boxcar`), spectral centroid/rolloff/flatness, and peak frequency tracking.

纯 Python 短时傅里叶变换（STFT）频谱图与频域特征提取工具，内置基-2 FFT、多种窗函数、频谱质心/滚降频率/平坦度、主峰频率追踪及分帧能量统计。

## Features / 核心功能

- **Compute Spectrogram (`compute_spectrogram`)**: Frame 1D real signal with configurable `frame_size` (power of 2), `hop_size`, window type, and `sample_rate`, returning magnitude/dB matrix, time axis, and frequency bins.
- **Spectral Features (`spectral_features`)**: Per-frame spectral centroid, bandwidth, 85% rolloff frequency, Wiener flatness (tonal vs noise), and RMS energy.
- **Track Peaks (`track_peaks`)**: Extract top-`k` dominant frequency peaks per time frame and track dominant frequency drift across time.
- **Generate Test Tone (`generate_chirp_or_tone`)**: Deterministic synthetic sine sum or linear chirp generator for validating STFT frequency resolution.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `compute_spectrogram` | Build STFT magnitude/dB spectrogram matrix | 构建 STFT 幅值与分贝频谱图矩阵 |
| `spectral_features` | Compute centroid, rolloff, bandwidth, flatness | 计算频谱质心、滚降点、带宽与平坦度 |
| `track_peaks` | Track dominant frequency peaks across frames | 追踪每帧主频峰值与频率漂移 |
| `generate_chirp_or_tone` | Generate synthetic sine/chirp signal for testing | 生成合成正弦/线性调频测试信号 |

## CLI Usage / 命令行用法

```bash
python -m src.fft_spectrogram --list-tools
python -m src.fft_spectrogram --tool generate_chirp_or_tone --args '{"sample_rate":64,"duration":1.0,"freqs":[8,16]}'
```

## Python API Example / Python 调用示例

```python
from src.fft_spectrogram import handle_tool

tone = handle_tool("generate_chirp_or_tone", {"sample_rate": 64, "duration": 1.0, "freqs": [8]})
peaks = handle_tool("track_peaks", {"signal": tone["result"]["signal"], "sample_rate": 64, "frame_size": 32, "hop_size": 16})
print(peaks["result"]["dominant_freqs_hz"])  # [8.0, ...]
```

## License / 许可证

MIT License. Copyright (c) 2026 SuperAI Open-Source Community.
