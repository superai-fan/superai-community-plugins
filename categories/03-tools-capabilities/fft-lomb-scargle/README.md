# Lomb-Scargle Periodogram / 非均匀采样 Lomb-Scargle 周期图

Pure-Python Lomb-Scargle periodogram analyzer for unevenly-sampled time series (astronomy, IoT telemetry, irregular sensor logs), supporting normalized power spectra, top-peak period detection, false-alarm probability (FAP) estimation, and phase-folded light curves.

纯 Python 非均匀采样时间序列 Lomb-Scargle 周期图工具，适用于天文观测、物联网遥测及不规则传感器日志，支持归一化功率谱、主导周期检测、虚警概率（FAP）估算与相位折叠曲线。

## Features / 核心功能

- **Periodogram (`periodogram`)**: Exact Scargle phase-offset `tau` formulation returning normalized power spectrum across a frequency grid, top-`k` peaks, and dominant period.
- **False-Alarm Probability (`false_alarm_prob`)**: Exponential single-frequency / Horne-Baliunas effective-independent-frequencies FAP estimate for peak significance testing.
- **Phase Fold (`phase_fold`)**: Fold irregular `(t, y)` observations modulo a candidate period onto `[0, 1)` with binned mean/std summary.
- **Find Dominant Period (`find_dominant_period`)**: End-to-end period search + significance verdict + optional phase-folded profile.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `periodogram` | Compute normalized Lomb-Scargle power spectrum | 计算归一化 Lomb-Scargle 功率谱 |
| `false_alarm_prob` | Estimate FAP significance for a spectral peak | 估算谱峰的虚警概率显著性 |
| `phase_fold` | Fold irregular observations by candidate period | 按候选周期执行相位折叠与分箱统计 |
| `find_dominant_period` | Detect dominant period, FAP, and phase curve | 一站式检测主导周期、FAP 与折叠曲线 |

## CLI Usage / 命令行用法

```bash
python -m src.fft_lomb_scargle --list-tools
python -m src.fft_lomb_scargle --tool find_dominant_period --args '{"times":[0,0.3,1.1,1.9,2.4,3.1,4.0,4.8],"values":[1,0.5,-0.8,0.2,0.9,-0.6,1.0,-0.2],"min_freq":0.1,"max_freq":1.5}'
```

## Python API Example / Python 调用示例

```python
import math
from src.fft_lomb_scargle import handle_tool

times = [0.0, 0.37, 0.81, 1.42, 2.05, 2.71, 3.19, 3.94, 4.55, 5.12]
vals = [math.sin(2 * math.pi * 0.5 * t) for t in times]
res = handle_tool("find_dominant_period", {"times": times, "values": vals, "min_freq": 0.1, "max_freq": 1.0})
print(res["result"]["best_period"])  # ~2.0
```

## License / 许可证

MIT License. Copyright (c) 2026 SuperAI Open-Source Community.
