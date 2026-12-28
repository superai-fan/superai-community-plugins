# SVG Hierarchical Dendrogram / SVG 层次聚类树状图

Pure-Python agglomerative hierarchical clustering (single/complete/average) and dendrogram SVG generator with zero network calls and zero third-party dependencies.
纯 Python 凝聚式层次聚类（单/全/平均连接）与树状图 SVG 生成插件，零网络请求、零第三方依赖。

## Features / 功能特性

- **Agglomerative Linkage / 凝聚式连接算法**: Supports `single`, `complete`, and `average` linkage from either numeric feature vectors or a symmetric distance matrix.
- **Cut-Height Clustering / 高度切割分簇**: Cuts the tree at a specified distance height or target cluster count `k` and assigns leaf cluster IDs.
- **Cophenetic Correlation / 共表型相关系数**: Measures how faithfully dendrogram merge heights preserve the original pairwise distance matrix.
- **Accessible SVG / 无障碍 SVG**: Draws right-angle linkage branches, cluster colors below cut height, dashed threshold line, distance ticks, and `<title>` tooltips in `light`/`dark` themes.
- **Markdown Export / Markdown 导出**: Outputs a merge-step history table.

## Tools / 工具列表

| Tool | Description / 说明 |
| --- | --- |
| `compute_agglomerative_tree` | Run agglomerative clustering returning merge steps and leaf order. / 执行凝聚聚类并返回合并步骤与叶节点顺序。 |
| `cut_dendrogram_clusters` | Cut the dendrogram by `cut_height` or cluster count `k`. / 按切割高度或簇数量划分聚类标签。 |
| `compute_cophenetic_corr` | Compute cophenetic correlation coefficient against raw distances. / 计算树状图共表型相关系数。 |
| `render_dendrogram_svg` | Render accessible dark/light dendrogram SVG with cut line. / 渲染带切割线的明暗主题无障碍树状图 SVG。 |
| `export_merge_markdown` | Export merge steps as a Markdown table. / 导出合并历史 Markdown 表格。 |

## CLI Usage / 命令行用法

```bash
python -m src.svg_dendrogram --list-tools
python -m src.svg_dendrogram --tool compute_agglomerative_tree --args '{"vectors":{"N1":[0,0],"N2":[1,0],"N3":[8,8],"N4":[9,8]}}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

vecs = {"Alpha": [0.0, 0.0], "Beta": [0.8, 0.2], "Gamma": [5.0, 5.0], "Delta": [5.5, 4.8]}
result = handle_tool("render_dendrogram_svg", {"vectors": vecs, "linkage": "average", "k": 2, "theme": "dark"})
assert result["ok"] is True
svg_markup = result["result"]["svg"]
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
