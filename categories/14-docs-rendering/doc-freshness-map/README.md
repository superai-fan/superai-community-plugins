# Docs Review-Date & Ownership Decay Map / 技术文档评审到期与维护归属看板

**Plugin ID:** `superai-doc-freshness-map`  
**Category:** 文档与渲染  
**Execution Mode:** `cloud_mcp`  
**License:** MIT

## Overview / 简介

Pure Python 3.12 standard-library documentation lifecycle dashboard: audits `owner`, `last_reviewed`, `ttl_days`, and `monthly_views` metadata across doc sets; prioritizes stale pages by traffic-weighted decay score; aggregates freshness metrics per team/owner; builds weekly/quarterly refresh schedules; and renders zero-CDN self-contained HTML dashboards.

纯 Python 3.12 标准库实现的技术文档时效性与归属看板，审计负责人、上次评审日期、有效期（TTL）与月度访问量，按流量权重对过期文档排序，按团队汇总衰减风险，规划季度/周度刷新排期，并渲染零外链 HTML 看板。

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `audit_doc_freshness` | Score document staleness, owner gaps, and traffic-weighted decay priority. | 核查文档过期状态、无主文档及流量加权维护优先级。 |
| `build_refresh_schedule` | Assign stale/due-soon docs into capacity-capped refresh batches. | 将过期与临期文档按每周处理上限排入刷新计划批次。 |
| `summarize_owner_decay` | Aggregate fresh %, stale count, and traffic at risk per owner. | 按负责人/团队汇总新鲜率、过期数量与受影响访问量。 |
| `render_freshness_html` | Render a zero-CDN self-contained HTML freshness dashboard. | 渲染含 KPI 卡片与状态徽章的零外链 HTML 时效看板。 |

## CLI Usage / 命令行用法

```bash
python -m src.doc_freshness_map --list-tools

python -m src.doc_freshness_map --tool audit_doc_freshness --args '{"reference_date":"2026-12-26","docs":[{"path":"auth.md","owner":"sec","last_reviewed":"2026-01-01","ttl_days":180,"monthly_views":1200}]}'
```

## Testing / 测试

```bash
python -m pytest -q
```
