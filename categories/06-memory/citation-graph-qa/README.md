# Citation Graph QA / 知识引用图谱分析器

Pure-Python 3.12 stdlib note and knowledge citation-graph analyzer (PageRank, HITS-lite, co-citation, cycles).
纯 Python 3.12 标准库离线笔记与知识引用图谱分析插件。

- Homepage: <https://superai.fan/plugins/citation-graph-qa>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **PageRank Authority**: Computes iterative directed PageRank with damping and dangling-node mass redistribution to surface foundational sources.
  **PageRank 权威度**：基于带阻尼与悬挂节点重分配的迭代 PageRank 识别基石来源。
- **HITS-Lite Hub & Authority**: Runs normalized power iterations separating survey hubs (good citing nodes) from authoritative primary notes.
  **HITS-Lite 枢纽与权威**：同时输出综述型枢纽分与核心权威分。
- **Co-Citation Similarity**: Finds pairs of sources frequently cited together by the same downstream notes using cosine normalization.
  **共引相似度**：发现经常被同一批笔记共同引用的相关知识源。
- **Circular Citation Detection**: Detects self-citations and directed citation cycles using DFS coloring.
  **循环引用检测**：使用 DFS 三色标记识别自引与循环引用环路。
- **Foundational Source Ranking**: Combines PageRank, HITS authority, and in-degree into a single ranked source audit.
  **基石来源综合排序**：融合 PageRank、权威分与入度输出关键知识源榜单。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `compute_pagerank` | Compute directed PageRank scores over citation edges. |
| `compute_hits` | Compute normalized HITS-lite hub and authority scores. |
| `find_cocitations` | Find co-cited source pairs ranked by count and cosine similarity. |
| `detect_cycles` | Detect self-citations and directed circular citation loops. |
| `rank_foundational` | Rank foundational knowledge sources combining PageRank, authority, and in-degree. |

## CLI Usage / 命令行用法

```bash
python -m src.citation_graph_qa --list-tools
python -m src.citation_graph_qa --tool compute_pagerank --args '{"citations": [{"src": "n1", "dst": "core"}, {"src": "n2", "dst": "core"}]}'
```

## Python API Example / Python 调用示例

```python
from src.citation_graph_qa import handle_tool

cites = [{"src": "survey", "dst": "p1"}, {"src": "survey", "dst": "p2"}, {"src": "p2", "dst": "p1"}]
out = handle_tool("rank_foundational", {"citations": cites, "top_k": 3})
print(out["ok"], out["result"]["ranked"][0]["id"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
