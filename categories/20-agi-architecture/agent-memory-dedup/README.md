# Episodic Memory Semantic Dedup & Merge Engine / 情景记忆去重合并与冲突消解引擎

`superai-agent-memory-dedup` is a pure-stdlib MCP plugin for clustering near-duplicate episodic memories with 64-bit SimHash and Jaccard similarity, detecting contradictions, and merging with full provenance.

本插件为纯 Python 3.12 标准库实现的情景记忆去重与冲突消解引擎，支持 64 位 SimHash 汉明距离与 Jaccard 相似度聚类、极性/键值冲突识别以及溯源保留合并。

## Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `compute_simhash` | Computes a deterministic 64-bit SimHash hex fingerprint and token shingles for memory texts. | 计算记忆文本的确定性 64 位 SimHash 指纹与特征词集合。 |
| `find_duplicates` | Finds near-duplicate memory pairs using combined SimHash Hamming similarity and Jaccard overlap. | 结合 SimHash 汉明相似度与 Jaccard 重叠度找出近重复记忆对。 |
| `merge_memories` | Clusters duplicates via Union-Find, resolves conflicts using recency/confidence priority, and emits canonical provenance-linked records. | 通过并查集聚类去重，按时效性/置信度策略消解冲突并输出带溯源 ID 的合并记录。 |
| `detect_conflicts` | Flags contradictory facts across memories sharing a `fact_key` or opposing polarity phrasing on the same subject. | 识别共享 `fact_key` 但取值不同或同主题正反极性矛盾的记忆冲突。 |

## CLI Usage / 命令行用法

```bash
python -m src.agent_memory_dedup --list-tools
python -m src.agent_memory_dedup --tool compute_simhash --args '{"texts":["User prefers dark mode"]}'
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
