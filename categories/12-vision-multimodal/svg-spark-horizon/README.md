# SVG Horizon Chart / SVG 地平线多带时序图

Pure-Python multi-band horizon chart SVG generator for dense time-series dashboards with zero network calls and zero third-party dependencies.
纯 Python 多带地平线时序图 SVG 生成插件，适用于高密度监控仪表盘，零网络请求、零第三方依赖。

## Features / 功能特性

- **Multi-Band Folding / 多带折叠**: Folds positive and negative deviations around zero or the series mean into stacked intensity bands.
- **Anomaly Detection / 异常峰谷检测**: Flags samples crossing band thresholds or z-score bounds across every metric row.
- **Range Comparison / 多序列对比**: Computes min, max, mean, stdev, net delta, and % time above baseline per series.
- **Accessible SVG / 无障碍 SVG**: Renders clipped multi-row horizon strips with mirrored negative folds, stacked opacity layers, and `<title>` tooltips in `light`/`dark` themes.
- **Markdown Export / Markdown 导出**: Produces a tidy dashboard summary table.

## Tools / 工具列表

| Tool | Description / 说明 |
| --- | --- |
| `fold_horizon_bands` | Fold a numeric series into positive/negative intensity bands. / 将序列按基线折叠为正负多层色带。 |
| `detect_horizon_anomalies` | Detect extreme peaks/valleys across named series. / 检测多序列中的异常峰值与低谷。 |
| `compare_series_range` | Compute min/max/mean/delta/% above baseline per series. / 对比各序列极值、均值与高于基线占比。 |
| `render_horizon_svg` | Render accessible dark/light multi-band horizon SVG. / 渲染明暗主题无障碍多带地平线图 SVG。 |
| `export_horizon_markdown` | Export series summary table as Markdown. / 导出时序汇总 Markdown 表格。 |

## CLI Usage / 命令行用法

```bash
python -m src.svg_spark_horizon --list-tools
python -m src.svg_spark_horizon --tool compare_series_range --args '{"series":{"CPU":[1,3,5,2,-1],"Mem":[2,2,4,6,3]}}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

result = handle_tool(
    "render_horizon_svg",
    {
        "series": {
            "API Latency": [-2, -1, 0, 2, 4, 6, 3, 1, -3],
            "Queue Depth": [0, 1, 2, 3, 5, 4, 2, 0, -1],
        },
        "bands": 3,
        "title": "Service Horizon",
        "theme": "dark",
    },
)
assert result["ok"] is True
svg_markup = result["result"]["svg"]
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
