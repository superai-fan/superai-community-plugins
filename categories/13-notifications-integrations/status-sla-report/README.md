# Monthly Uptime & SLA Credit Report Engine (`superai-status-sla-report`)

Pure Python 3.12 standard-library SLA reporting engine. Merges overlapping incident intervals per service, excludes scheduled maintenance exclusions, calculates availability percentages and tiered SLA service-credit liability, and renders bilingual Markdown reports.

基于 Python 3.12 纯标准库的月度可用性统计与 SLA 赔付报表引擎，支持故障区间合并、维护窗口豁免扣除、阶梯赔付金额测算及双语 Markdown 报表生成。

## MCP Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `compute_net_downtime` | Merge incident intervals and subtract overlapping maintenance exclusions per service | 合并故障停机区间并扣除重叠的计划维护窗口时长 |
| `calculate_sla_credits` | Map monthly uptime percentages onto tiered SLA credit percentages and liability | 根据月度可用率匹配阶梯 SLA 赔付比例与估算赔付金额 |
| `build_monthly_sla_report` | Compute full multi-service SLA metrics and render bilingual Markdown summary | 汇总多服务月度 SLA 指标并输出双语 Markdown 报告 |
| `compare_sla_periods` | Compare current vs prior month uptime, downtime minutes, and credit exposure | 对比本月与上月可用率、净停机时长与赔付风险变化 |

## CLI Usage / 命令行用法

```bash
python -m src.status_sla_report --list-tools

python -m src.status_sla_report --tool build_monthly_sla_report --args '{"month":"2026-06","services":[{"name":"api","monthly_fee_usd":10000,"target_sla_pct":99.9}],"incidents":[{"service":"api","start_at":"2026-06-10T10:00:00Z","end_at":"2026-06-10T11:30:00Z"}]}'
```

## License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
