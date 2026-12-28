# Incident Pager & Postmortem Kit (`superai-pager-incident-kit`)

Bilingual incident response utility for engineering and SRE teams. Implemented strictly with the Python 3.12 standard library (zero external dependencies, zero network calls).

面向工程与 SRE 团队的故障响应与复盘工具，基于 Python 3.12 纯标准库实现（零外部依赖、零网络调用）。

## Features / 功能特性

- **SEV1–SEV4 Matrix Classifier / 故障分级矩阵判定**: Scores customer impact, revenue exposure, data-loss risk, workaround availability, service tier, and multi-region blast radius to assign severity, paging policy, SLA targets, and escalation chain.
- **Incident Timeline Builder / 事件时间线构建**: Parses ISO-8601 UTC/offset timestamps, deduplicates records, categorizes lifecycle phases, computes step gaps, and flags communication silences.
- **MTTA / MTTR & SLA Error-Budget Calculator / 指标与错误预算计算**: Computes MTTD, MTTA, MTTM, MTTR, window downtime allowance, error-budget consumption, burn rate, and breach state.
- **Status-Page & Blameless Postmortem Generator / 状态页公告与无指责复盘报告**: Generates concise external status-page updates (with RFC 2606 links such as `https://status.example.test`) and structured blameless postmortem Markdown documents.

## MCP Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `classify_incident` | Classify an incident into SEV1–SEV4 with paging and escalation policy | 根据影响面、风险与服务等级判定 SEV1–SEV4 及升级策略 |
| `build_incident_timeline` | Normalize, sort, deduplicate, and annotate incident timeline events | 标准化、排序、去重并标注故障时间线与沟通静默窗口 |
| `calculate_incident_metrics` | Calculate MTTD/MTTA/MTTM/MTTR and SLA error-budget burn metrics | 计算 MTTD/MTTA/MTTM/MTTR 及 SLA 错误预算消耗率 |
| `generate_postmortem_bundle` | Produce status-page announcement and blameless postmortem Markdown | 生成状态页公告文本与结构化无指责复盘 Markdown |

## CLI Usage / 命令行用法

```bash
python -m src.pager_incident_kit --list-tools

python -m src.pager_incident_kit --tool classify_incident --args '{"title":"Checkout API 5xx spike","impact_scope":"global","affected_users_pct":65,"revenue_impacting":true,"workaround_available":false,"service_tier":"tier0"}'

python -m src.pager_incident_kit --tool calculate_incident_metrics --args '{"started_at":"2026-06-01T10:00:00Z","detected_at":"2026-06-01T10:03:00Z","acknowledged_at":"2026-06-01T10:08:00Z","mitigated_at":"2026-06-01T10:35:00Z","resolved_at":"2026-06-01T11:00:00Z","sla_target_pct":99.9,"window_days":30}'
```

## License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
