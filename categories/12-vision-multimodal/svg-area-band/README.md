# SVG Forecast Fan Chart / SVG 预测不确定性扇形带图

Pure-Python forecast uncertainty-band fan chart SVG generator with zero network calls and zero third-party dependencies.
纯 Python 预测不确定性扇形带图 SVG 生成插件，零网络请求、零第三方依赖。

## Features / 功能特性

- **Quantile Monotonicity Validation / 分位数校验**: Checks `p10 <= p25 <= p50 <= p75 <= p90` and computes 50%/80% interval widths and spread expansion ratio.
- **Empirical Coverage Calibration / 覆盖率校准**: Evaluates realized actuals against P10–P90 and P25–P75 intervals, computing MAE vs. P50 and bias.
- **Horizon Summary / 终端展望**: Reports final P50 projection, upside (`P90 - P50`), downside (`P50 - P10`), and fan skew.
- **Accessible SVG / 无障碍 SVG**: Renders nested P10–P90 and P25–P75 ribbons, solid P50 line, optional actuals markers, legend, and `<title>` tooltips in `light`/`dark` themes.
- **Markdown Export / Markdown 导出**: Produces a tidy quantile forecast table.

## Tools / 工具列表

| Tool | Description / 说明 |
| --- | --- |
| `validate_fan_quantiles` | Verify monotonicity of P10..P90 ribbons and compute interval spreads. / 校验分位数单调性并计算区间宽度。 |
| `evaluate_forecast_coverage` | Check empirical actual coverage inside 50% and 80% bands plus MAE. / 评估实际值落入预测带的覆盖率与误差。 |
| `summarize_fan_horizon` | Summarize terminal P50, upside/downside range, and skew. / 汇总末端中位值、上下行区间与偏度。 |
| `render_fan_svg` | Render accessible dark/light nested fan-chart SVG. / 渲染明暗主题无障碍预测扇形带图 SVG。 |
| `export_fan_markdown` | Export quantile forecast rows as Markdown. / 导出预测分位数 Markdown 表格。 |

## CLI Usage / 命令行用法

```bash
python -m src.svg_area_band --list-tools
python -m src.svg_area_band --tool summarize_fan_horizon --args '{"rows":[{"label":"M1","p10":90,"p25":95,"p50":100,"p75":105,"p90":110},{"label":"M2","p10":85,"p25":95,"p50":108,"p75":120,"p90":135}]}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

rows = [
    {"label": "Q1", "p10": 95, "p25": 98, "p50": 100, "p75": 102, "p90": 105, "actual": 101},
    {"label": "Q2", "p10": 92, "p25": 99, "p50": 106, "p75": 113, "p90": 122, "actual": 109},
    {"label": "Q3", "p10": 88, "p25": 100, "p50": 114, "p75": 128, "p90": 144},
]
result = handle_tool("render_fan_svg", {"rows": rows, "title": "Revenue Fan", "theme": "dark"})
assert result["ok"] is True
svg_markup = result["result"]["svg"]
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
