# Multi-Source Feed Deduper & Priority Rank (`superai-digest-dedup-rank`)

Pure Python 3.12 standard-library engine for cleaning and ranking multi-source feed items. Strips tracking query parameters for canonical URL dedup, merges near-duplicate headlines with Jaccard similarity, ranks by topic weights and exponential recency decay, and builds Markdown digests using RFC 2606 links only.

基于 Python 3.12 纯标准库的多源资讯订阅去重与权重排序引擎，支持追踪参数清洗与 URL 规范化、标题相似度合并、主题权重与指数时效衰减排序以及 Markdown 简报输出。

## MCP Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `canonicalize_url` | Normalize URLs by stripping tracking query params (`utm_*`, `ref`), fragments, and trailing slashes | 规范化 URL，去除追踪参数、锚点与多余尾斜杠 |
| `dedup_feed_items` | Deduplicate feed items via canonical URL and Jaccard headline similarity | 按规范 URL 与标题 Jaccard 相似度合并重复资讯条目 |
| `rank_feed_items` | Score feed items using topic weights, editorial priority, and recency decay | 按主题权重、编辑优先级与时效衰减对资讯打分排序 |
| `build_ranked_digest` | Run dedup, ranking, and top-N selection to render a Markdown digest | 一键完成去重、排序与 Top-N 精选并输出 Markdown 简报 |

## CLI Usage / 命令行用法

```bash
python -m src.digest_dedup_rank --list-tools

python -m src.digest_dedup_rank --tool canonicalize_url --args '{"url":"https://docs.example.com/post/?utm_source=rss&id=7#top"}'
```

## License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
