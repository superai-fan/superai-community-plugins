# KG Link Predict / 知识图谱缺失链路预测器

Pure-Python 3.12 stdlib knowledge-graph link prediction and missing-edge explanation toolkit.
纯 Python 3.12 标准库离线知识图谱缺失链路预测与依据解释工具包。

- Homepage: <https://superai.fan/plugins/kg-link-predict>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Five Link-Prediction Metrics**: Scores non-existing edges using `common_neighbors`, `adamic_adar`, `jaccard`, `preferential_attachment`, and `resource_allocation`.
  **五种链路预测指标**：支持共同邻居、Adamic-Adar、Jaccard、优先连接与资源分配打分。
- **Explainable Common Neighbors**: Lists the exact shared intermediate nodes contributing to each predicted edge.
  **可解释预测依据**：输出支撑候选边的共享中间节点及各自权重贡献。
- **Node-Scoped Recommendations**: Recommends top-K missing links for a specific entity without scanning irrelevant subgraphs.
  **单节点推荐**：面向指定实体推荐最可能缺失的关联节点。
- **Holdout Evaluation (AUC-lite & Hits@K)**: Evaluates heuristic accuracy by holding out existing edges and comparing scores against negative pairs.
  **留出评估**：通过隐去部分已知边评估各预测指标的 AUC-lite 与 Hits@K。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `predict_links` | Rank top-K candidate missing edges across the graph using a chosen metric. |
| `recommend_for_node` | Suggest top-K missing neighbors for one target entity node. |
| `explain_pair` | Compute all five heuristic scores and shared neighbor weights for one `(u, v)` pair. |
| `compare_metrics` | Compare top-K agreement across all five link-prediction metrics. |
| `evaluate_holdout` | Evaluate AUC-lite and Hits@K by scoring held-out edges against negative pairs. |

## CLI Usage / 命令行用法

```bash
python -m src.kg_link_predict --list-tools
python -m src.kg_link_predict --tool explain_pair --args '{"edges": [{"src": "a", "dst": "b"}, {"src": "b", "dst": "c"}], "u": "a", "v": "c"}'
```

## Python API Example / Python 调用示例

```python
from src.kg_link_predict import handle_tool

edges = [{"src": "a", "dst": "b"}, {"src": "b", "dst": "c"}, {"src": "a", "dst": "d"}, {"src": "d", "dst": "c"}]
out = handle_tool("predict_links", {"edges": edges, "metric": "adamic_adar", "top_k": 3})
print(out["ok"], out["result"]["predictions"][0]["pair"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
