# Union-Find Equivalence Linker / 并查集等价链接器

Pure-Python (stdlib only, zero network) Weighted Quick-Union Disjoint-Set (DSU) equivalence linker supporting path compression, checkpoint/rollback replay, connected-component statistics, and merge-explanation trees.

纯 Python（仅标准库、零网络）加权并查集（DSU）等价链接工具，支持路径压缩、快照回滚重放、连通分量统计、巨型簇过度合并检测以及合并证据解释树。

## Features / 核心特性

- **Weighted Quick-Union + Path Compression**: Fast amortized O(α(N)) entity merging with canonical lexicographic roots.
- **Equivalence Proofs**: Computes the shortest recorded merge-edge path explaining why two entities belong to the same cluster.
- **Rollback Snapshots**: Supports `union`, `snapshot`, `rollback`, and `connected` queries via an undo-stack DSU (no path compression during rollback segments).
- **Component & Over-Merge Stats**: Reports singleton counts, size histograms, giant-component share, and average link confidence.
- **Merge-Tree Explanation**: Renders the rooted provenance tree for auditing transitive alias merges.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
|------|------------------|-----------|
| `build_clusters` | Merge entities via weighted DSU and emit clusters | 执行加权并查集聚类并返回分量 |
| `check_equivalence` | Test pairwise equivalence with shortest proof chain | 判断等价性并返回最短证明链 |
| `rollback_replay` | Replay union/snapshot/rollback/query operations | 重放带快照回滚的并查集操作 |
| `component_stats` | Compute component distribution & mega-cluster risk | 输出分量分布与过度合并预警 |
| `explain_merge_tree` | Export rooted merge provenance tree for an entity | 导出目标实体的合并来源解释树 |

## CLI Usage / 命令行用法

```bash
python -m src.union_find_cluster --list-tools
python -m src.union_find_cluster --tool build_clusters --args '{"merges":[{"a":"u1","b":"u2","reason":"same_email"},{"a":"u2","b":"u3","reason":"same_phone"}]}'
```

## Python API / Python 调用示例

```python
from src import handle_tool

res = handle_tool("check_equivalence", {
    "merges": [
        {"a": "alice", "b": "a.smith", "reason": "alias"},
        {"a": "a.smith", "b": "user_42", "reason": "id_link"},
    ],
    "queries": [["alice", "user_42"]],
})
print(res["result"]["results"][0]["proof_path"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
