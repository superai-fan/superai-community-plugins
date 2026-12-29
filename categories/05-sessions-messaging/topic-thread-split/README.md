# Topic Thread Splitter / 会话话题切分器

Pure-Python 3.12 stdlib bilingual transcript segmenter and interleaved topic clusterer using TF-IDF cosine similarity.
纯 Python 3.12 标准库双语多轮会话话题切分与交错主题聚类插件。

- Homepage: <https://superai.fan/plugins/topic-thread-split>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Topic Shift Detection**: Computes sliding-window TF-IDF cosine similarity curves (Latin tokens + CJK bigrams) and detects explicit transition cues.
  **话题转折检测**：计算滑动窗口双语 TF-IDF 余弦相似度曲线并识别显式转场词。
- **Coherent Sub-Thread Splitting**: Splits transcripts into labeled sub-threads with keywords, participant lists, and cohesion scores.
  **连贯子线程切分**：将长对话切分为带关键词标签、参与者与内聚度的子线程。
- **Interleaved Turn Clustering**: Groups alternating topics (e.g., A1, B1, A2, B2) into non-contiguous topic buckets using greedy centroid similarity.
  **交错对话聚类**：将穿插讨论的多个话题重新聚合为独立主题簇并统计切换次数。
- **Fragment Merging & Outline Export**: Merges short fragments into neighboring topics and exports Markdown or JSON threaded outlines.
  **短片段合并与大纲导出**：合并过短碎片并导出 Markdown 或 JSON 线程大纲。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `split_topic_threads` | Split a transcript or messages list into coherent labeled sub-threads. |
| `score_topic_shifts` | Compute turn-by-turn TF-IDF similarity curve and candidate shift indices. |
| `cluster_interleaved_turns` | Cluster interleaved turns into non-contiguous topic threads with switch stats. |
| `merge_short_threads` | Merge fragments smaller than `min_turns` into best-matching neighbors. |
| `export_threaded_outline` | Export segmented or clustered threads as a Markdown or JSON outline. |

## CLI Usage / 命令行用法

```bash
python -m src.topic_thread_split --list-tools
python -m src.topic_thread_split --tool score_topic_shifts --args '{"transcript": "Alice: Database index tuning.\nBob: By the way, payroll bonus schedule?"}'
```

## Python API Example / Python 调用示例

```python
from src.topic_thread_split import handle_tool

out = handle_tool(
    "cluster_interleaved_turns",
    {
        "messages": [
            {"speaker": "Alice", "content": "Kubernetes pod scaling memory limits."},
            {"speaker": "Bob", "content": "Lunch menu sushi ramen restaurant."},
            {"speaker": "Alice", "content": "Pod scaling autoscaler CPU threshold."},
        ],
    },
)
print(out["ok"], out["result"]["cluster_count"], out["result"]["is_interleaved"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
