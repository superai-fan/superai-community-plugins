# R-Tree Spatial BBox Index / R树空间包围盒索引

Pure-Python (stdlib only, zero network) 2D R-Tree spatial bounding-box index implementing Guttman quadratic splits, intersection range queries, best-first nearest-bbox search, MBR overlap audits, and recall benchmarks.

纯 Python（仅标准库、零网络）二维 R 树空间包围盒索引，实现 Guttman 二次分裂算法、相交范围检索、优先队列最近包围盒搜索、MBR 重叠审计与基准验证。

## Features / 核心特性

- **Guttman Quadratic Split**: Implements classic `pick_seeds` (max wasted area) and `pick_next` (max enlargement diff) node splitting with configurable `max_entries` / `min_entries`.
- **Intersection Range Queries**: Prunes subtrees via MBR intersection and reports exact visited-node ratios.
- **Best-First Nearest BBox**: Priority-queue search using exact point-to-MBR `mindist` pruning.
- **Overlap & Dead-Space Audit**: Measures sibling MBR overlap area and wasted dead-space ratio across levels.
- **Batch Recall Benchmark**: Verifies 100% exact recall against linear scans across multiple query rectangles.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
|------|------------------|-----------|
| `build_rtree` | Build 2D R-Tree with Guttman quadratic splits | 使用 Guttman 二次分裂构建二维 R 树 |
| `query_intersect` | Find all entries intersecting a query bbox | 检索与查询矩形相交的全部条目 |
| `query_nearest` | Best-first k-nearest bbox search from a point | 优先队列查询最近 k 个包围盒 |
| `audit_overlap` | Measure sibling MBR overlap & dead-space ratio | 审计兄弟节点 MBR 重叠与死区率 |
| `benchmark_queries` | Verify 100% recall & pruning vs linear scan | 验证精确召回率与剪枝收益 |

## CLI Usage / 命令行用法

```bash
python -m src.r_tree_spatial --list-tools
python -m src.r_tree_spatial --tool query_intersect --args '{"boxes":[{"id":"b1","bbox":[0,0,2,2]}],"query":[1,1,3,3]}'
```

## Python API / Python 调用示例

```python
from src import handle_tool

boxes = [
    {"id": "r1", "bbox": [0, 0, 2, 2]},
    {"id": "r2", "bbox": [5, 5, 7, 7]},
    {"id": "r3", "bbox": [1, 1, 3, 3]},
]
res = handle_tool("query_nearest", {"boxes": boxes, "x": 0.5, "y": 0.5, "k": 2})
print(res["result"]["neighbors"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
