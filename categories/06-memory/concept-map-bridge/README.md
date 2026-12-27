# Concept Map Bridge / 跨文档概念桥接分析器

Pure-Python 3.12 stdlib cross-document shared-concept linker and bridge-term analyzer.
纯 Python 3.12 标准库离线跨文档共享概念链接、主题覆盖与阅读路径推荐工具。

- Homepage: <https://superai.fan/plugins/concept-map-bridge>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Doc-Term Bipartite Matrix**: Extracts EN+CJK concepts per document and builds a sparse document-concept adjacency index.
  **文档-概念二部图**：提取中英文概念词并构建稀疏文档-概念二部索引。
- **Bridge Concept Ranking**: Scores concepts that span distinct document clusters/topics using cross-cluster spread and document frequency balance.
  **桥接概念排序**：识别连接多个不同主题簇或文档群的关键桥接概念。
- **Cross-Document Link Discovery**: Computes shared-concept edges between document pairs using Jaccard overlap.
  **跨文档关联发现**：基于共享概念与 Jaccard 相似度生成文档间链接。
- **Topic Coverage & Reading Paths**: Audits coverage of target topics and finds the shortest concept-bridging reading path between two documents.
  **主题覆盖与阅读路径**：统计目标主题覆盖度并规划连接两篇文档的最短阅读路径。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `build_concept_matrix` | Extract EN+CJK concepts and summarize the document-concept bipartite matrix. |
| `find_bridge_concepts` | Rank bridge terms spanning multiple documents or distinct topic clusters. |
| `link_documents` | Compute shared-concept document pairs ranked by overlap score. |
| `topic_coverage` | Measure how thoroughly a document corpus covers a target list of topics. |
| `suggest_reading_path` | Find the shortest concept-bridging reading path between two documents. |

## CLI Usage / 命令行用法

```bash
python -m src.concept_map_bridge --list-tools
python -m src.concept_map_bridge --tool find_bridge_concepts --args '{"documents": [{"id": "d1", "text": "BM25 index tuning", "cluster": "ir"}, {"id": "d2", "text": "BM25 pruning policy", "cluster": "ops"}]}'
```

## Python API Example / Python 调用示例

```python
from src.concept_map_bridge import handle_tool

docs = [
    {"id": "a", "text": "BM25 inverted index ranking", "cluster": "search"},
    {"id": "b", "text": "Ranking fusion with RRF", "cluster": "fusion"},
    {"id": "c", "text": "RRF memory pruning policy", "cluster": "lifecycle"},
]
out = handle_tool("suggest_reading_path", {"documents": docs, "start_id": "a", "end_id": "c"})
print(out["ok"], out["result"]["path"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
