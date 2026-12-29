# Randomized Treap Order Store / 随机树堆有序统计库

Pure-Python (stdlib only, zero network) randomized Treap (Cartesian BST + heap) supporting deterministic seeded inserts/deletes, `split`/`merge`, `kth`/`rank` order statistics, and augmented O(log N) range sums.

纯 Python（仅标准库、零网络）随机树堆（BST + 大根堆）有序统计存储，支持可复现随机种子下的增删、分裂/合并、`kth`/`rank` 顺序统计与子树增广区间求和。

## Features / 核心特性

- **Deterministic Seeded Priorities**: Maintains both BST key ordering and max-heap priority invariants with reproducible seeds.
- **Split & Merge Primitives**: Splits at any pivot key and merges disjoint ordered trees in O(log N) expected time.
- **Order Statistics**: Answers 0-indexed `kth(k)` and `rank(key)` queries via augmented subtree sizes.
- **Augmented Range Sum**: Computes exact count, value sum, and min/max keys over `[low, high]` via two splits and re-merges.
- **Invariant Verification**: Reports tree height, ideal height, and verified BST + heap integrity.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
|------|------------------|-----------|
| `treap_ops` | Run insert, delete, lookup, and invariant checks | 执行树堆增删查与不变量校验 |
| `order_stats` | Compute `kth(k)` and `rank(key)` order statistics | 查询第 k 小元素与键排名 |
| `split_at` | Partition Treap at pivot key into left/right halves | 按枢轴键分裂为左右子树 |
| `range_sum` | Compute count, sum, and bounds over `[low, high]` | 基于分裂合并计算区间求和与极值 |
| `merge_treaps` | Merge two disjoint ordered Treaps and verify order | 合并两个有序不相交树堆 |

## CLI Usage / 命令行用法

```bash
python -m src.treap_order_mem --list-tools
python -m src.treap_order_mem --tool range_sum --args '{"items":[[1,10],[5,20],[9,30]],"low":2,"high":9}'
```

## Python API / Python 调用示例

```python
from src import handle_tool

res = handle_tool("order_stats", {
    "items": [[10, 1], [30, 3], [20, 2], [40, 4]],
    "kth": [0, 2],
    "rank": [25, 40],
})
print(res["result"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
