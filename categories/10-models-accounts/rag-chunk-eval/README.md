# RAG Chunking Evaluator / RAG 分块策略评测器

Offline RAG chunking-strategy benchmark built with pure Python 3.12 stdlib and zero network calls.

基于纯 Python 3.12 标准库的离线 RAG 分块策略评测基准插件，零网络依赖。

## Features / 核心功能

- Split documents with `fixed`, `sentence`, or `paragraph` chunking strategies and configurable overlap sizes.
- Measure exact answer-span integrity, boundary-split rate, duplication factor, and context-bloat ratios.
- Sweep grids of `(strategy, chunk_size, overlap)` candidates to map integrity-vs-bloat trade-offs.
- Recommend the optimal chunk/overlap configuration meeting a target integrity threshold with minimal bloat.

- 支持固定窗口、句子边界与段落边界三种分块策略及可配置重叠窗口。
- 精确计算答案片段完整命中率、边界截断率、冗余膨胀倍率与平均块大小。
- 批量扫描 `(strategy, chunk_size, overlap)` 参数网格，量化完整性与膨胀权衡。
- 在满足目标完整率约束下自动推荐最低膨胀率的最优分块参数。

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `chunk_document` | Split a document using fixed, sentence, or paragraph chunking with overlap. | 使用固定、句子或段落策略及重叠度切分文档。 |
| `evaluate_span_integrity` | Score intact answer-span recall, boundary splits, and context bloat. | 评估答案片段完整性、边界截断率与上下文膨胀度。 |
| `sweep_chunk_configs` | Benchmark multiple `(strategy, chunk_size, overlap)` configurations. | 批量评测多组 `(strategy, chunk_size, overlap)` 配置。 |
| `recommend_chunk_size` | Pick the minimal-bloat configuration satisfying target span integrity. | 推荐满足目标完整性要求且上下文膨胀最小的参数组合。 |

## CLI Usage / 命令行用法

```bash
python -m src.rag_chunk_eval --list-tools
python -m src.rag_chunk_eval --tool chunk_document --args '{"text": "First sentence. Second sentence. Third sentence.", "strategy": "sentence", "chunk_size": 35, "overlap": 0}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

res = handle_tool(
    "evaluate_span_integrity",
    {
        "text": "Alpha service runs on port 8080. Beta handles retries.",
        "answer_spans": ["Alpha service runs on port 8080"],
        "strategy": "sentence",
        "chunk_size": 40,
        "overlap": 0,
    },
)
assert res["ok"] is True
print(res["result"]["integrity_rate"], res["result"]["bloat_ratio"])
```

## License / 许可证

MIT License. Copyright (c) 2026 SuperAI Open-Source Community.
