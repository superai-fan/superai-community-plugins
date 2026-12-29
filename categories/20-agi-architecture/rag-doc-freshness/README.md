# Knowledge-Base Staleness & Expiry Auditor / 知识库文档时效性与过期内容审计器

`superai-rag-doc-freshness` is a pure-stdlib MCP plugin for auditing RAG knowledge-base staleness, expired review dates, deprecated term references, and prioritizing refresh/re-index queues weighted by query traffic.

本插件为纯 Python 3.12 标准库实现的知识库时效性审计器，支持文档过期检查、废弃术语扫描、流量加权刷新队列生成与分类健康度汇总。

## Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `audit_freshness` | Classifies documents into `fresh`, `review_soon`, `stale`, or `expired` based on `updated_at`, category TTLs, and deprecated terms. | 按更新时间、分类保鲜周期与废弃词引用将文档划分为新鲜、待审、陈旧与过期四档。 |
| `build_refresh_queue` | Ranks stale and high-traffic documents into a prioritized owner-grouped refresh/re-index backlog. | 结合陈旧度与检索流量为负责人生成排序后的重索引与更新队列。 |
| `scan_deprecated_refs` | Scans document contents for deprecated product/API names and maps them to replacement guidance. | 扫描文档正文中的废弃产品/接口名称并输出替代指引。 |
| `summarize_kb_health` | Computes overall freshness index, stale traffic exposure ratio, and per-category expiry stats. | 统计知识库整体健康分、过期文档流量暴露占比及各分类过期数量。 |

## CLI Usage / 命令行用法

```bash
python -m src.rag_doc_freshness --list-tools
python -m src.rag_doc_freshness --tool audit_freshness --args '{"as_of":"2026-12-26","docs":[{"id":"d1","title":"Guide","updated_at":"2026-01-10","category":"api"}]}'
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
