# Segment Tree Range Engine / 线段树区间查询引擎

Pure-Python (stdlib only, zero network) Segment Tree and Fenwick/Binary Indexed Tree range-query engine supporting point and lazy range-add updates, `sum`/`min`/`max`/`gcd` queries, prefix-sum binary search, and timeline analytics.

纯 Python（仅标准库、零网络）线段树与树状数组（Fenwick/BIT）区间查询引擎，支持单点与懒标记区间更新、求和/最小/最大/GCD 查询、前缀和二分检索以及时间线区间统计。

## Features / 核心特性

- **Multi-Op Segment Tree**: Iterative O(log N) engine for `sum`, `min`, `max`, and `gcd` interval queries with inline point updates.
- **Lazy Propagation**: Interleaves range-add updates and `sum`/`min`/`max` interval queries in O(log N).
- **Fenwick/BIT Prefix Binary Lifting**: Executes point-add updates, prefix/range sums, and `lower_bound(target)` searches over non-negative timelines.
- **Timeline Window Stats**: Computes named interval summaries (`sum`, `min`, `max`, `avg`) in one call.
- **Operation Benchmark**: Compares Segment Tree node visits against naive linear scan counts.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
|------|------------------|-----------|
| `range_query` | Point updates + `sum`/`min`/`max`/`gcd` range queries | 单点更新与多算子区间查询 |
| `range_add_query` | Lazy range-add updates + `sum`/`min`/`max` queries | 懒标记区间加更新与查询 |
| `fenwick_prefix_search` | BIT updates, prefix sums & binary-lifting search | 树状数组更新与前缀和二分 |
| `timeline_window_stats` | Compute named window aggregates on a timeline | 计算时间线命名窗口统计指标 |
| `benchmark_ops` | Compare tree ops vs naive scan complexity | 对比树结构与暴力扫描操作数 |

## CLI Usage / 命令行用法

```bash
python -m src.segment_tree_rng --list-tools
python -m src.segment_tree_rng --tool range_query --args '{"values":[3,1,4,1,5,9],"op":"min","queries":[[0,2],[2,5]]}'
```

## Python API / Python 调用示例

```python
from src import handle_tool

res = handle_tool("fenwick_prefix_search", {
    "values": [10, 20, 15, 30, 25],
    "lower_bound_targets": [30, 50, 120],
})
print(res["result"]["lower_bounds"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
