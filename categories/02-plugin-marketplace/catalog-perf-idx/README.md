# Catalog Perf Indexer / 检索索引性能画像器

Marketplace search-index latency and memory profiler. Pure Python 3.12 standard library, zero network calls.

插件市场检索索引延迟与内存性能画像器，纯 Python 3.12 标准库实现，零网络请求。

## Features / 核心功能

- Estimate inverted-index postings, term dictionary, doc-store, and replicated storage footprints.
- Model query p50/p95/p99 latency accounting for shard fanout, term intersections, cache hit ratio, and tail jitter.
- Inspect shard doc-count and disk utilization to catch skew hotspots and emit rebalance plans.
- Recommend optimal shard counts satisfying RAM, doc-per-shard, and p95 latency targets.
- Render structured Markdown search-index sizing and latency reports.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `estimate_index_footprint` | Estimate dictionary, postings, doc-store, and replica sizes. | 估算词典、倒排列表、文档存储与副本总体积。 |
| `model_query_latency` | Model query p50/p95/p99 latency across shards and cache hits. | 预测多分片与缓存命中下的查询 p50/p95/p99 延迟。 |
| `evaluate_shard_rebalance` | Detect shard skew hotspots and flag rebalance triggers. | 检测分片倾斜热点并判定是否触发重均衡。 |
| `recommend_shard_count` | Sweep shard counts against RAM and p95 latency SLAs. | 扫描分片数量以匹配内存与 p95 延迟目标。 |
| `render_perf_idx_report` | Render a Markdown search-index performance profile report. | 输出 Markdown 格式的索引性能与分片报告。 |

## CLI Usage / 命令行用法

```bash
python -m src.catalog_perf_idx --list-tools
python -m src.catalog_perf_idx --tool model_query_latency --args '{"doc_count": 50000, "shard_count": 4, "cache_hit_ratio": 0.75}'
```

## Python API / Python 调用示例

```python
from src.catalog_perf_idx import handle_tool

res = handle_tool(
    "estimate_index_footprint",
    {"doc_count": 20000, "avg_terms_per_doc": 180, "replicas": 2},
)
print(res["ok"], res["result"]["total_replicated_mb"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
