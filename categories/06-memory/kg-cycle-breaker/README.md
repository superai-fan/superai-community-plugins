# KG Cycle Breaker / 知识图谱环路破除器

Pure-Python (stdlib only, zero network) knowledge-graph hierarchy cycle detector, weighted feedback-arc-set (FAS) solver, DAG restorer, and ontology repair explainer.

纯 Python（仅标准库、零网络）知识图谱层级环路检测、加权反馈弧集（FAS）求解、DAG 恢复与本体修复说明工具。

## Features / 核心特性

- **Tarjan SCC & Cycle Enumeration**: Detects self-loops, strongly connected components, and elementary directed cycles filtered by relation type (e.g., `is_a`, `part_of`).
- **Weighted Feedback-Arc-Set Break Set**: Uses confidence/weight-aware breaking with pinned-edge protection and iterative SCC verification until acyclic.
- **DAG Restoration & Topological Layers**: Produces verified topological ordering, root/leaf inventories, and layer depths.
- **Ontology Fix Explanations**: Suggests `remove_self_loop`, `reverse_direction`, `change_relation`, or `remove_low_confidence_edge` with rationale.
- **Hierarchy Health Audit**: Computes cyclomatic metrics, per-relation cycle participation, and a 0–100 DAG readiness score.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
|------|------------------|-----------|
| `detect_cycles` | Detect self-loops, SCCs, and elementary directed cycles | 检测自环、强连通分量与有向环 |
| `compute_feedback_arc_set` | Compute weighted minimal break set to eliminate cycles | 计算加权反馈弧集以消除环路 |
| `restore_dag` | Remove break edges and return verified DAG topology | 移除破环边并输出拓扑排序与层级 |
| `explain_fixes` | Explain recommended ontology repairs for cycle breaks | 生成本体修复建议与原因说明 |
| `audit_hierarchy_health` | Summarize cycle density, SCCs, and DAG readiness score | 评估知识图谱层级健康度与 DAG 得分 |

## CLI Usage / 命令行用法

```bash
python -m src.kg_cycle_breaker --list-tools
python -m src.kg_cycle_breaker --tool detect_cycles --args '{"edges":[{"src":"cat","dst":"mammal","rel":"is_a"},{"src":"mammal","dst":"cat","rel":"is_a"}]}'
```

## Python API / Python 调用示例

```python
from src import handle_tool

edges = [
    {"src": "widget", "dst": "component", "rel": "is_a", "confidence": 0.95},
    {"src": "component", "dst": "module", "rel": "is_a", "confidence": 0.9},
    {"src": "module", "dst": "widget", "rel": "is_a", "confidence": 0.3},
]
res = handle_tool("restore_dag", {"edges": edges})
print(res["result"]["removed_edges"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
