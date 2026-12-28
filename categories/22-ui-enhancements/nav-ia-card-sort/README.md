# Information Architecture & Card-Sort Lab (`superai-nav-ia-card-sort`)

## English

Pure Python 3.12 standard-library MCP plugin for analyzing user card-sorting sessions with pairwise similarity matrices, average-linkage (UPGMA) hierarchical clustering, canonical label suggestions, and zero-CDN SVG heatmaps.

### Tools

- `compute_similarity_matrix`: Calculate exact percentage co-occurrence similarity matrix across participant card-sorting sessions and surface top co-grouped pairs.
- `cluster_cards_dendrogram`: Run average-linkage hierarchical clustering, cut clusters at a similarity threshold, and produce an ASCII dendrogram.
- `analyze_group_labels`: Rank participant-created group labels per cluster and suggest canonical navigation menu headings.
- `render_similarity_svg`: Emit a self-contained zero-CDN inline SVG heatmap for the card similarity matrix.

### CLI Usage

```bash
python -m src.nav_ia_card_sort --list-tools
python -m src.nav_ia_card_sort --tool compute_similarity_matrix --args '{"sessions":[{"participant":"p1","groups":{"Account":["Profile","Billing"],"Docs":["API","Guides"]}},{"participant":"p2","groups":{"Settings":["Profile","Billing"],"Help":["API","Guides"]}}]}'
python -m src.nav_ia_card_sort --tool cluster_cards_dendrogram --args '{"sessions":[{"participant":"p1","groups":{"A":["x","y"],"B":["z"]}}],"threshold":50}'
python -m src.nav_ia_card_sort --tool analyze_group_labels --args '{"sessions":[{"participant":"p1","groups":{"Account":["Profile","Billing"]}}],"clusters":[["Profile","Billing"]]}'
python -m src.nav_ia_card_sort --tool render_similarity_svg --args '{"sessions":[{"participant":"p1","groups":{"A":["x","y"],"B":["z"]}}]}'
```

---

## 中文说明

纯 Python 3.12 标准库实现的信息架构与卡片分类聚类分析工坊，零外部依赖、零网络请求。

### 工具列表

- `compute_similarity_matrix`：基于多份卡片分类测试会话计算两两共现百分比相似度矩阵与高频共组配对。
- `cluster_cards_dendrogram`：执行平均连接层次聚类（UPGMA），支持按阈值切分导航分组并输出 ASCII 树状图。
- `analyze_group_labels`：统计每个聚类在用户测试中的高频分组名称并推荐规范导航标题。
- `render_similarity_svg`：导出零 CDN、自包含的内联 SVG 相似度热力图。

### 命令行用法

```bash
python -m src.nav_ia_card_sort --list-tools
python -m src.nav_ia_card_sort --tool cluster_cards_dendrogram --args '{"sessions":[{"participant":"p1","groups":{"A":["x","y"]}}]}'
```

### License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
