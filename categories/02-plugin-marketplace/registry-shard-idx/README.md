# Registry Shard & Search Index / 插件注册表倒排检索与分片器

Pure-Python 3.12 stdlib offline inverted search index, multi-facet query engine, autocomplete suggester, and deterministic registry sharder.
纯 Python 3.12 标准库离线插件注册表倒排索引与分片插件，支持多维分面检索、分页、前缀补全与均衡哈希分片。

- Homepage: <https://superai.fan/plugins/registry-shard-idx>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Inverted Index Builder**: Tokenize Latin words, prefixes, CJK bigrams, and exact intent tags into a compact JSON-serializable index.
  **倒排索引构建**：生成包含英文词元、前缀、中文二元组与精确标签的可序列化倒排索引。
- **Multi-Facet Search & Pagination**: Filter by `category`, `execution_mode`, `compat`, and `tag`, rank results, and paginate cleanly.
  **分面检索与分页**：支持分类、模式、宿主与标签组合筛选及分页。
- **Autocomplete & Facet Stats**: Provide prefix suggestions for slugs/tags and distribution counts across facets.
  **前缀补全与分面统计**：支持输入补全并输出各维度覆盖统计。
- **Deterministic Sharding**: Partition catalogs across `N` shards using stable SHA-256 hashing or round-robin with skew metrics.
  **确定性分片**：通过 SHA-256 哈希或轮询策略均衡切分注册表。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `build_inverted_index` | Build a JSON-serializable inverted index and facet maps from a catalog. |
| `search_index` | Execute multi-term, multi-facet filtered search with pagination. |
| `compute_facets` | Compute category, mode, compat, and top-tag facet distributions. |
| `suggest_query_completions` | Return prefix autocomplete suggestions across indexed slugs and tags. |
| `shard_registry_index` | Partition catalog entries into `N` balanced shards with skew metrics. |

## CLI Usage / 命令行用法

```bash
python -m src.registry_shard_idx --list-tools
python -m src.registry_shard_idx --tool compute_facets --args '{"catalog": [{"id": "a", "category": "工具与能力", "execution_mode": "local_bridge", "compat": ["superai"], "intent_tags": ["sql"]}]}'
```

## Python API Example / Python 调用示例

```python
from src.registry_shard_idx import handle_tool

catalog = [{"id": "superai-sql", "slug": "sql", "category": "工具与能力", "intent_tags": ["sql", "query"]}]
idx = handle_tool("build_inverted_index", {"catalog": catalog})["result"]
hits = handle_tool("search_index", {"index": idx, "query": "sql"})
print(hits["ok"], hits["result"]["total"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
