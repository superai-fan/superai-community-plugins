# Service Catalog to SLO & Alert Coverage / 服务目录与 SLO 告警覆盖度映射审计器

`superai-alert-slo-mapper` is a pure Python 3.12 stdlib MCP plugin that cross-maps service catalogs, SLO objectives, and alert rules. It flags unmonitored critical services, orphan alerts referencing unknown services, missing multi-window burn-rate tiers (fast page / slow ticket), and produces actionable Markdown audit reports.

`superai-alert-slo-mapper` 是一个零依赖、纯 Python 3.12 标准库的 MCP 插件，用于交叉审计服务目录、SLO 目标和告警规则覆盖度，识别核心服务漏配、孤儿告警以及快慢错误预算燃烧率分级缺失。

## MCP Tools / 工具列表

| Tool | Description |
| --- | --- |
| `map_service_coverage` | Cross-maps services, SLOs, and alerts to compute per-service coverage status and orphan alerts. |
| `audit_burn_rate_tiers` | Checks each SLO for required fast-page, slow-page, and ticket burn-rate alert tiers. |
| `prioritize_coverage_gaps` | Ranks coverage gaps by service tier criticality and missing control severity. |
| `render_coverage_report` | Generates a structured Markdown coverage matrix and remediation summary. |

## CLI Usage / 命令行用法

```bash
python -m src.alert_slo_mapper --list-tools
python -m src.alert_slo_mapper --tool map_service_coverage --args '{"services":[{"id":"auth-api","tier":"tier0","owner":"identity"}],"slos":[{"id":"auth-avail","service_id":"auth-api","sli":"availability","target_pct":99.95}],"alerts":[{"id":"a1","service_id":"auth-api","slo_id":"auth-avail","severity":"page","burn_tier":"fast"}]}'
```

## Zero-Trust Guarantee / 零信任声明

- 100% Python 3.12 standard library (`json`, `argparse`, `sys`, `typing`).
- Zero network calls, zero file writes, zero external dependencies.
- Safe RFC 2606 links only (`https://status.example.test`).
