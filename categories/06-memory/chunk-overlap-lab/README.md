# Chunk Overlap Lab / RAG 文档分块重叠实验器

Pure-Python 3.12 stdlib document chunking and overlap optimizer for RAG memory pipelines.
纯 Python 3.12 标准库离线 RAG 文档分块与重叠优化插件，支持多策略切分与质量评估。

- Homepage: <https://superai.fan/plugins/chunk-overlap-lab>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Four Chunking Strategies**: `fixed_token`, `sentence`, `markdown_header`, and `recursive` separator chunking with exact character spans and breadcrumb headings.
  **四种分块策略**：支持定长词元、句子边界、Markdown 标题感知与递归分隔切分，保留字符偏移与标题路径。
- **Strategy Comparison**: Compares chunk size distributions (min/median/max/p90/std), heading preservation, boundary split quality, and overlap redundancy.
  **多策略对比**：横向评估块大小分布、标题保留率、切分边界质量与重叠冗余度。
- **Overlap Optimization**: Sweeps `(chunk_size, overlap)` candidates to recommend an optimal trade-off between quality and redundancy.
  **重叠参数寻优**：遍历候选块长与重叠配置，推荐兼顾边界完整性与低冗余的组合。
- **Boundary & Audit Tools**: Inspects chunk-to-chunk transitions and audits pre-chunked passages for outliers, tiny fragments, and duplicates.
  **边界检查与审计**：检查相邻块衔接质量并审计已有切片集合的异常与重复问题。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `chunk_document` | Chunk text with `fixed_token`, `sentence`, `markdown_header`, or `recursive` strategy. |
| `compare_strategies` | Compare chunk size distributions, heading preservation, boundary quality, and redundancy. |
| `optimize_overlap` | Sweep candidate `(chunk_size, overlap)` pairs and rank the best configuration. |
| `inspect_boundaries` | Analyze break types and overlapping text across consecutive chunks. |
| `audit_chunk_set` | Audit pre-chunked passages for size outliers, tiny fragments, duplicates, and redundancy. |

## CLI Usage / 命令行用法

```bash
python -m src.chunk_overlap_lab --list-tools
python -m src.chunk_overlap_lab --tool chunk_document --args '{"text": "# Title\nFirst sentence. Second sentence.", "strategy": "markdown_header", "chunk_size": 20, "overlap": 4}'
```

## Python API Example / Python 调用示例

```python
from src.chunk_overlap_lab import handle_tool

doc = "# Overview\nMemory indexing relies on clean chunks.\n\n## Details\nOverlap prevents context loss across boundaries."
out = handle_tool("compare_strategies", {"text": doc, "chunk_size": 20, "overlap": 4})
print(out["ok"], out["result"]["recommended_strategy"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
