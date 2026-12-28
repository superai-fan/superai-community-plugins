# Cognitive Memory Consolidation & Decay Engine / 认知记忆衰减与巩固引擎

`superai-memory-decay-sim` is a pure-stdlib MCP plugin modeling long-term agent memory retention, spaced repetition scheduling, hybrid retrieval, consolidation, and token-budget pruning.

本插件为纯 Python 3.12 标准库实现的认知记忆引擎，涵盖艾宾浩斯衰减、SM-2 复习调度、BM25/TF-IDF 混合检索、情景到语义巩固与 Token 预算裁剪。

## Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `simulate_decay` | Models Ebbinghaus exponential or power-law forgetting and applies SM-2 spaced repetition review events. | 模拟艾宾浩斯指数/幂律遗忘曲线并执行 SM-2 间隔重复复习状态更新。 |
| `retrieve_memories` | Ranks memories with hybrid BM25 + TF-IDF cosine similarity fused with retention, importance, and recency. | 使用 BM25 与 TF-IDF 余弦相似度混合检索，并融合记忆保持率、重要性与新鲜度评分。 |
| `consolidate_memories` | Clusters related episodic memories via TF-IDF similarity and synthesizes canonical semantic records. | 基于 TF-IDF 相似度聚类情景记忆并归纳合成语义记忆条目，记录溯源 ID。 |
| `prune_to_budget` | Prunes memory items to fit a token budget while preserving pinned entries and category quotas. | 在 Token 预算内按策略裁剪记忆列表，并保留置顶项与分类最低配额。 |

## CLI Usage / 命令行用法

```bash
python -m src.memory_decay_sim --list-tools
python -m src.memory_decay_sim --tool simulate_decay --args '{"memories":[{"id":"m1","text":"User prefers concise summaries","age_days":5,"stability_days":7,"importance":0.8}]}'
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
