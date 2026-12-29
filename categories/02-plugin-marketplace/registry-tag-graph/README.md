# Registry Tag Graph / 注册表标签共现图谱器

Catalog `intent_tags` co-occurrence network analyzer. Pure Python 3.12 standard library, zero network calls.

插件目录 `intent_tags` 标签共现网络分析器，纯 Python 3.12 标准库实现，零网络请求。

## Features / 核心功能

- Compute tag frequencies, co-occurrence edges, Jaccard affinity, and pointwise mutual information (PMI).
- Recommend related plugins for a target plugin ID or seed tag list using IDF-weighted overlap.
- Detect orphan single-use tags, near-duplicate spellings, and untagged plugin entries.
- Cluster strongly co-occurring tags into candidate marketplace bundle themes.
- Render structured Markdown tag-graph summaries.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `build_tag_cooccurrence` | Compute tag counts, co-occurrence pairs, Jaccard, and PMI. | 计算标签频次、共现边、Jaccard 与 PMI 亲和度。 |
| `recommend_related_plugins` | Rank related plugins by IDF-weighted tag similarity. | 基于 IDF 加权标签相似度推荐相关插件。 |
| `detect_orphan_tags` | Flag single-use orphan tags and near-duplicate spellings. | 检测低频孤立标签与近似拼写重复标签。 |
| `cluster_bundle_themes` | Group cohesive tags into marketplace bundle themes. | 按共现阈值聚类生成市场套装主题。 |
| `render_tag_graph_report` | Render a Markdown tag-network analysis report. | 输出 Markdown 格式的标签共现图谱分析报告。 |

## CLI Usage / 命令行用法

```bash
python -m src.registry_tag_graph --list-tools
python -m src.registry_tag_graph --tool build_tag_cooccurrence --args '{"plugins": [{"id": "alpha", "intent_tags": ["audit", "security"]}, {"id": "beta", "intent_tags": ["audit", "ledger"]}]}'
```

## Python API / Python 调用示例

```python
from src.registry_tag_graph import handle_tool

plugins = [
    {"id": "alpha", "intent_tags": ["audit", "security", "policy"]},
    {"id": "beta", "intent_tags": ["audit", "security", "sbom"]},
]
res = handle_tool("cluster_bundle_themes", {"plugins": plugins, "min_jaccard": 0.4})
print(res["ok"], res["result"]["themes"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
