# Incident Status Page & RSS Builder (`superai-status-page-gen`)

Pure Python 3.12 standard-library status page generator. Compiles component health states and incident histories into a standalone zero-CDN HTML page, JSON API summary, Atom/RSS feeds, and 30/90-day SLA nines uptime calculations using RFC 2606 example links only.

基于 Python 3.12 纯标准库的服务状态页与订阅源生成器，零外部 CDN，支持生成独立 HTML 状态页、JSON 摘要、Atom/RSS 订阅源以及 30/90 天 SLA 可用率报告。

## MCP Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `compute_sla_uptime` | Calculate 30-day and 90-day SLA availability percentages, nines tier, and downtime allowances | 计算 30 天与 90 天 SLA 可用率、几个九等级及允许停机预算 |
| `build_status_summary_json` | Aggregate component states and incidents into a canonical status JSON payload | 聚合组件健康状态与故障历史，生成标准状态 JSON 摘要 |
| `render_status_html` | Render a standalone zero-CDN responsive HTML status page with inline styles | 生成零外部 CDN、内联样式的响应式 HTML 服务状态页 |
| `render_status_feeds` | Build valid RSS 2.0 and Atom 1.0 XML incident feeds with RFC 2606 links | 生成符合规范的 RSS 2.0 与 Atom 1.0 故障订阅源 XML |

## CLI Usage / 命令行用法

```bash
python -m src.status_page_gen --list-tools

python -m src.status_page_gen --tool compute_sla_uptime --args '{"components":[{"name":"API","downtime_30d_minutes":12,"downtime_90d_minutes":25}]}'
```

## License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
