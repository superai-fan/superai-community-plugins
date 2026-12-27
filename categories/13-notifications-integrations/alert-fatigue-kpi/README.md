# On-Call Alert Noise & Actionability KPI (`superai-alert-fatigue-kpi`)

Pure Python 3.12 standard-library KPI calculator for measuring and improving on-call alert quality. Tracks auto-resolve, acknowledgement, and actionability ratios, measures off-hours paging concentration and service Gini inequality, and generates weekly improvement targets.

基于 Python 3.12 纯标准库的告警噪音率与可操作性度量看板，支持自动恢复率/确认率/噪音率计算、非工作时间集中度与基尼系数分析以及周度治理目标生成。

## MCP Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `compute_fatigue_kpis` | Calculate actionability, auto-resolve, ACK, and off-hours alert ratios | 计算可操作率、自动恢复率、确认率与非工作时段告警占比 |
| `rank_noisy_services` | Compute per-service noise rates and service-level alert Gini inequality | 按服务统计噪音率并计算告警集中度基尼系数 |
| `plan_weekly_targets` | Build progressive weekly noise-reduction targets from current baseline KPIs | 基于当前基线生成分周告警降噪与可操作性提升目标 |
| `render_kpi_markdown` | Render an executive Markdown KPI board summarizing alert health | 输出结构化告警健康度与治理目标 Markdown 看板 |

## CLI Usage / 命令行用法

```bash
python -m src.alert_fatigue_kpi --list-tools

python -m src.alert_fatigue_kpi --tool compute_fatigue_kpis --args '{"alerts":[{"service":"api","timestamp":"2026-06-29T02:00:00Z","auto_resolved":true,"acked":false,"actionable":false}]}'
```

## License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
