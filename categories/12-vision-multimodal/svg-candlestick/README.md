# SVG Candlestick Chart / SVG K线蜡烛图

Pure-Python financial OHLC candlestick chart SVG generator with volume sub-chart, moving-average overlays, and colorblind-safe styling. Zero network calls and zero third-party dependencies.
纯 Python 金融 OHLC K 线蜡烛图 SVG 生成插件，内置成交量副图、均线叠加与色盲友好样式，零网络请求、零第三方依赖。

## Features / 功能特性

- **OHLCV Validation / 数据校验**: Validates `high >= max(open, close)`, `low <= min(open, close)`, and non-negative volumes with clear error reporting.
- **Moving Averages / 均线计算**: Computes both SMA and EMA overlays for arbitrary window sizes.
- **Market Stats & Patterns / 统计与形态**: Calculates period return, volatility, bullish/bearish counts, range bounds, doji bars, and engulfing signals.
- **Colorblind-Safe SVG / 色盲友好 SVG**: Supports `colorblind` (blue/orange hollow-vs-filled) and `classic` (teal/red) palettes across `light`/`dark` themes, plus `<title>` tooltips.
- **Markdown Export / Markdown 导出**: Outputs a concise OHLC summary table with bar signals.

## Tools / 工具列表

| Tool | Description / 说明 |
| --- | --- |
| `validate_ohlc_bars` | Validate OHLCV bar arrays or dicts and flag anomalies. / 校验 OHLCV 数据并标记异常值。 |
| `compute_moving_averages` | Compute SMA and EMA close-price overlays. / 计算收盘价 SMA 与 EMA 均线序列。 |
| `compute_ohlc_stats` | Compute return, volatility, bounds, and doji/engulfing patterns. / 计算收益率、波动率、区间极值与形态信号。 |
| `render_candlestick_svg` | Render accessible dark/light candlestick + volume + MA SVG. / 渲染明暗主题无障碍 K 线与成交量均线图 SVG。 |
| `export_ohlc_summary` | Export bar breakdown as a Markdown table. / 导出 K 线明细 Markdown 汇总表。 |

## CLI Usage / 命令行用法

```bash
python -m src.svg_candlestick --list-tools
python -m src.svg_candlestick --tool compute_ohlc_stats --args '{"bars":[{"date":"D1","open":100,"high":104,"low":99,"close":103,"volume":1200},{"date":"D2","open":103,"high":106,"low":101,"close":102,"volume":980}]}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

bars = [
    {"date": "D1", "open": 100, "high": 105, "low": 98, "close": 104, "volume": 1200},
    {"date": "D2", "open": 104, "high": 106, "low": 101, "close": 102, "volume": 950},
    {"date": "D3", "open": 102, "high": 108, "low": 101, "close": 107, "volume": 1500},
]
result = handle_tool(
    "render_candlestick_svg",
    {"bars": bars, "sma_windows": [2], "palette": "colorblind", "theme": "dark", "title": "DEMO OHLC"},
)
assert result["ok"] is True
svg_markup = result["result"]["svg"]
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
