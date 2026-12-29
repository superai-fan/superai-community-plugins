# Time-Series Resampler & Anomaly Kit / 时间序列重采样与异常检测器

Pure-Python 3.12 stdlib time-series bucketing, gap interpolation, rolling averages, trend summary, and spike anomaly detector with zero external dependencies and zero network calls.
纯 Python 3.12 标准库时间序列分桶聚合、缺口插值、滑动均值/指数平滑、趋势分析与尖刺异常检测工具，零外部依赖、零联网调用。

- Homepage: <https://superai.fan>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Flexible Window Resampling**: Aggregates irregular Unix or ISO-8601 points into fixed windows using `mean`, `sum`, `min`, `max`, `count`, `p95`, or full `ohlc` candlesticks.
  **多模式窗口重采样**：支持均值、求和、极值、计数、P95 与 OHLC 聚合。
- **Gap Filling & Interpolation**: Reindexes missing buckets with `forward`, `backward`, `linear`, or `zero` strategies and reports fill counts.
  **缺口补全与插值**：自动补齐缺失时间桶并标注插值来源。
- **Rolling SMA / EMA & Deltas**: Computes trailing Simple Moving Average, Exponential Moving Average, rolling min/max/stdev, and period-over-period change.
  **滑动窗口指标**：支持 SMA、EMA、滚动波动率与环比增量。
- **Spike Detection & Trend Summary**: Flags outliers via `zscore` or robust `mad` thresholds and summarizes OLS trend slope, lag-1 autocorrelation, and gaps.
  **尖刺检测与趋势画像**：精准定位异常毛刺并量化序列趋势。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `resample_series` | Bucket irregular `(ts, value)` points into fixed windows (mean/sum/min/max/count/p95/ohlc). |
| `fill_gaps` | Fill missing fixed-interval buckets via `forward`, `backward`, `linear`, or `zero`. |
| `rolling_stats` | Compute rolling SMA, EMA, min, max, stdev, and deltas. |
| `detect_spikes` | Detect anomalous spikes/drops using `zscore` or `mad` methods. |
| `series_summary` | Summarize trend slope, min/max timestamps, gap stats, and lag-1 autocorrelation. |

## CLI Usage / 命令行用法

```bash
python -m src.time_series_agg --list-tools
python -m src.time_series_agg --tool detect_spikes --args '{"points": [{"ts": 0, "value": 10}, {"ts": 60, "value": 11}, {"ts": 120, "value": 10}, {"ts": 180, "value": 95}], "method": "mad"}'
```

## Python API Example / Python 调用示例

```python
from src.time_series_agg import handle_tool

out = handle_tool(
    "resample_series",
    {"points": [{"ts": 0, "value": 10}, {"ts": 30, "value": 20}, {"ts": 65, "value": 5}], "window_seconds": 60, "agg": "mean"},
)
print(out["ok"], out["result"]["buckets"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
