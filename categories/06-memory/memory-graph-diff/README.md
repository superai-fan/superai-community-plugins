# Memory Graph Diff / 知识图谱快照差异对比器

Pure-Python 3.12 stdlib knowledge-graph snapshot differ and migration patch generator.
纯 Python 3.12 标准库离线知识图谱快照差异对比与迁移补丁生成插件。

- Homepage: <https://superai.fan/plugins/memory-graph-diff>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Node & Edge Snapshot Diff**: Detects added, removed, relabeled, and property-changed nodes plus added/removed/reweighted edges across v1 and v2 snapshots.
  **节点与边差异对比**：识别新增、删除、重命名与属性变更节点，以及增删改边。
- **Cluster Merge / Split Detection**: Compares connected components or explicit `cluster` tags to spot graph merges and splits.
  **簇合并与拆分检测**：对比连通分量或显式簇标签以识别合并与分裂事件。
- **Orphan & Regression Alerts**: Highlights newly isolated orphan nodes and lost high-degree hubs.
  **孤立节点与回退预警**：标记新产生的孤立节点与度数显著下降的枢纽。
- **Ordered Migration Patch**: Emits deterministic patch ops (`add_node`, `update_node`, `add_edge`, `remove_edge`, `remove_node`) and can apply them to verify round-trip fidelity.
  **有序迁移补丁**：生成确定性变更指令并支持回放验证。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `diff_graphs` | Compare v1 vs v2 graph snapshots into node/edge changes, new orphans, and churn metrics. |
| `detect_merges_splits` | Detect cluster merges and splits across two graph snapshots. |
| `generate_patch` | Produce an ordered migration patch transforming v1 into v2. |
| `apply_patch` | Apply a migration patch onto a v1 snapshot and return the resulting graph. |
| `summarize_churn` | Compute concise entity/edge churn ratios and breaking-change risk level. |

## CLI Usage / 命令行用法

```bash
python -m src.memory_graph_diff --list-tools
python -m src.memory_graph_diff --tool diff_graphs --args '{"before": {"nodes": [{"id": "a", "label": "A"}], "edges": []}, "after": {"nodes": [{"id": "a", "label": "Alpha"}], "edges": []}}'
```

## Python API Example / Python 调用示例

```python
from src.memory_graph_diff import handle_tool

v1 = {"nodes": [{"id": "a", "label": "A"}, {"id": "b", "label": "B"}], "edges": [{"src": "a", "dst": "b", "rel": "link"}]}
v2 = {"nodes": [{"id": "a", "label": "Alpha"}, {"id": "b", "label": "B"}], "edges": []}
out = handle_tool("generate_patch", {"before": v1, "after": v2})
print(out["ok"], out["result"]["op_count"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
