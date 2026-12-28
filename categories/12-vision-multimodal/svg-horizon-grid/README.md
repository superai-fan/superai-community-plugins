# SVG Executive Spark Panels / SVG 高管 SLA 迷你面板墙

Pure-Python multi-metric small-multiples spark-panel SVG generator with SLA red-zone bands, anomaly dots, and executive summary headers. Zero network calls and zero third-party dependencies.
纯 Python 多指标高管 SLA 迷你面板墙 SVG 生成插件，支持红区阈值带、异常点与汇总抬头，零网络请求、零第三方依赖。

## Features / 功能特性

- **SLA Panel Evaluation / SLA 面板评估**: Evaluates each metric against optional `sla_limit` (`breach_above` or `breach_below`) to assign `ok`/`warn`/`breach` status, red-zone %, and z-score anomalies.
- **Breach Ranking / 违约排序**: Surfaces currently breaching and historically degraded panels ranked by severity.
- **Executive Health Rollup / 全局健康度汇总**: Computes green/amber/red counts, overall 0–100 health score, and top degraded metric.
- **Accessible Spark-Panel SVG / 无障碍面板墙 SVG**: Draws an executive summary header bar, multi-column metric cards, shaded SLA red-zone bands, sparkline curves, anomaly dots, status pills, and `<title>` tooltips in `light`/`dark` themes.
- **Markdown Export / Markdown 导出**: Outputs a crisp executive status summary table.

## Tools / 工具列表

| Tool | Description / 说明 |
| --- | --- |
| `evaluate_sla_panels` | Evaluate metrics against SLA thresholds and z-score anomalies. / 评估各指标 SLA 状态与异常点。 |
| `find_breached_panels` | Return breached or degraded panels ranked by severity. / 返回违约或告警面板并按严重度排序。 |
| `summarize_exec_health` | Roll up fleet status counts and 0–100 health score. / 汇总全局红黄绿数量与健康度评分。 |
| `render_spark_panel_svg` | Render accessible dark/light executive spark-panel SVG. / 渲染明暗主题无障碍高管迷你面板墙 SVG。 |
| `export_panel_markdown` | Export panel health table as Markdown. / 导出面板健康状态 Markdown 表格。 |

## CLI Usage / 命令行用法

```bash
python -m src.svg_horizon_grid --list-tools
python -m src.svg_horizon_grid --tool summarize_exec_health --args '{"panels":[{"name":"API p99","values":[120,130,145,280],"sla_limit":200}]}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

panels = [
    {"name": "API p99 (ms)", "values": [120, 128, 134, 140, 240, 215], "sla_limit": 200, "breach_above": True},
    {"name": "Uptime %", "values": [99.98, 99.99, 99.95, 99.97, 99.96, 99.99], "sla_limit": 99.9, "breach_above": False},
    {"name": "Error %", "values": [0.2, 0.3, 0.2, 0.8, 0.4, 0.3], "sla_limit": 1.0, "breach_above": True},
]
result = handle_tool("render_spark_panel_svg", {"panels": panels, "title": "Platform Executive Brief", "theme": "dark"})
assert result["ok"] is True
svg_markup = result["result"]["svg"]
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
