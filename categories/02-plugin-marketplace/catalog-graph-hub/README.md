# Catalog Graph Hub / 生态依赖枢纽分析器

Ecosystem dependency-hub and centrality analyzer. Pure Python 3.12 standard library, zero network calls.

生态依赖枢纽与中心度分析器，纯 Python 3.12 标准库实现，零网络请求。

## Features / 核心功能

- Compute in-degree, out-degree, and iterative PageRank centrality across plugin dependency edges.
- Detect isolated singleton plugins and weakly connected components in the ecosystem graph.
- Identify cross-category bridge plugins connecting distinct marketplace categories.
- Assemble cohesive starter kits anchored on top ecosystem hubs.
- Render structured Markdown hub and centrality reports.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `analyze_hub_centrality` | Rank core shared plugins by degree and PageRank score. | 按出入度与 PageRank 评分排行核心枢纽插件。 |
| `detect_isolated_singletons` | Find isolated singletons and connected components. | 检测孤立单点插件与弱连通分量分布。 |
| `find_bridge_categories` | Spot edges and nodes bridging multiple categories. | 识别跨分类连接的桥接边与枢纽插件。 |
| `recommend_starter_kits` | Build starter kits anchored on top hubs and neighbors. | 基于核心枢纽与邻接节点推荐新手套装。 |
| `render_ecosystem_hub_report` | Render a Markdown ecosystem hub analysis report. | 输出 Markdown 格式的生态枢纽分析报告。 |

## CLI Usage / 命令行用法

```bash
python -m src.catalog_graph_hub --list-tools
python -m src.catalog_graph_hub --tool analyze_hub_centrality --args '{"nodes": [{"id": "core"}, {"id": "app"}], "edges": [{"source": "app", "target": "core"}]}'
```

## Python API / Python 调用示例

```python
from src.catalog_graph_hub import handle_tool

nodes = [{"id": "core", "category": "market"}, {"id": "app-a", "category": "security"}]
edges = [{"source": "app-a", "target": "core"}]
res = handle_tool("analyze_hub_centrality", {"nodes": nodes, "edges": edges})
print(res["ok"], res["result"]["top_hubs"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
