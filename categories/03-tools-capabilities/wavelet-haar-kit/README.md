# Wavelet Haar & DB4 Kit / 小波变换与去噪工具箱

Pure-Python 1D and 2D Discrete Wavelet Transform (DWT / IDWT) toolkit supporting orthogonal Haar and Daubechies-4 (db4) multi-level transforms, soft/hard thresholding denoising, exact round-trip verification, and energy compaction analysis.

纯 Python 一维与二维离散小波变换（DWT/IDWT）工具箱，支持正交 Haar 与 Daubechies-4（db4）多层分解重构、软/硬阈值去噪、无损往返验证以及能量集中度统计。

## Features / 核心功能

- **1D DWT / IDWT (`dwt_1d`)**: Multi-level orthogonal `haar` or `db4` forward and inverse transforms returning approximation/detail bands, reconstruction error, and energy compaction ratio.
- **2D Haar DWT (`dwt_2d_haar`)**: Single-level 2D separable Haar decomposition returning `LL`, `LH`, `HL`, `HH` sub-bands plus round-trip reconstruction MSE.
- **Wavelet Denoise (`denoise_1d`)**: Multi-level soft or hard threshold shrinkage (explicit threshold or VisuShrink universal rule `σ √(2 ln n)`), returning denoised signal, sparsity, and SNR gain stats.
- **Energy Compaction (`energy_compaction`)**: Measure what fraction of signal energy is retained when keeping only the top `k%` largest wavelet coefficients.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `dwt_1d` | Multi-level 1D Haar or DB4 DWT & optional roundtrip | 一维多层 Haar/DB4 小波变换与重构校验 |
| `dwt_2d_haar` | 2D separable Haar DWT into LL/LH/HL/HH subbands | 二维 Haar 小波四子带分解与重构 |
| `denoise_1d` | Soft/hard threshold wavelet shrinkage denoising | 小波软/硬阈值去噪与稀疏度统计 |
| `energy_compaction` | Top-K coefficient retention energy & RMSE curve | 计算保留前 K% 小波系数的能量与误差 |

## CLI Usage / 命令行用法

```bash
python -m src.wavelet_haar_kit --list-tools
python -m src.wavelet_haar_kit --tool dwt_1d --args '{"signal":[4,6,10,12,8,6,5,5],"wavelet":"haar","levels":2}'
```

## Python API Example / Python 调用示例

```python
from src.wavelet_haar_kit import handle_tool

res = handle_tool("dwt_1d", {"signal": [4, 6, 10, 12, 8, 6, 5, 5], "wavelet": "haar", "levels": 2})
print(res["result"]["roundtrip_rmse"])  # ~0.0
```

## License / 许可证

MIT License. Copyright (c) 2026 SuperAI Open-Source Community.
