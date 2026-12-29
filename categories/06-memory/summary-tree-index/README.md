# Summary Tree Index / 分层摘要树记忆索引器

Pure-Python 3.12 stdlib RAPTOR-style hierarchical summary tree builder and coarse-to-fine retriever.
纯 Python 3.12 标准库离线类 RAPTOR 分层摘要树索引与由粗到细检索工具。

- Homepage: <https://superai.fan/plugins/summary-tree-index>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Multi-Level Summary Tree**: Segments long text into leaf passages and recursively groups them into higher-level extractive summary nodes with keyword rollups.
  **多层摘要树构建**：将长文本切分为叶节点并逐层聚合抽取式摘要与核心关键词。
- **Extractive Sentence Scoring**: Ranks sentences by EN+CJK term-frequency/IDF salience, length balance, and position without external LLM calls.
  **抽取式句子打分**：基于中英文词频/IDF 显著性、长度平衡与位置特征离线挑选关键句。
- **Top-Down Retrieval Under Budget**: Traverses from root summaries down to matching leaves within a strict token budget.
  **预算约束由粗到细检索**：从顶层摘要向下钻取相关叶节点并严格遵守 token 预算。
- **Tree Inspection & Flattening**: Reports level counts, compression ratios, keyword rollups, and exports a flat node list for downstream indexing.
  **树统计与扁平导出**：统计各层节点与压缩比，并支持导出扁平节点列表。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `build_tree` | Build a RAPTOR-style hierarchical summary tree from raw text or section objects. |
| `retrieve_coarse_to_fine` | Retrieve tree nodes top-down for a query under a strict token budget. |
| `summarize_level` | Return all summary nodes and rolled-up keywords at a selected hierarchy level. |
| `flatten_tree` | Export tree nodes as a flat array with parent/child references and token estimates. |
| `tree_stats` | Compute depth, level counts, token compression ratio, and top keywords. |

## CLI Usage / 命令行用法

```bash
python -m src.summary_tree_index --list-tools
python -m src.summary_tree_index --tool tree_stats --args '{"text": "Paragraph one explains BM25. Paragraph two explains RRF fusion.\n\nParagraph three explains memory pruning."}'
```

## Python API Example / Python 调用示例

```python
from src.summary_tree_index import handle_tool

text = "BM25 uses inverted index term frequency.\n\nRRF fuses rankings across channels.\n\nMemory decay prunes stale notes."
out = handle_tool("build_tree", {"text": text, "branch_factor": 2, "chunk_tokens": 20})
print(out["ok"], out["result"]["levels"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
