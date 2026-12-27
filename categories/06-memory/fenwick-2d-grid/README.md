# 2D Fenwick Prefix Grid / 二维树状数组前缀网格

Pure-Python (stdlib only, zero network) 2D Binary Indexed Tree (Fenwick) and coordinate-compressed sparse prefix-sum matrix supporting point updates, sub-rectangle sum/density queries, hot-region scanning, and complexity benchmarks.

纯 Python（仅标准库、零网络）二维树状数组（Fenwick/BIT）与坐标压缩稀疏前缀和矩阵，支持单点更新、子矩形求和/密度查询、热点窗口挖掘与复杂度基准对比。

## Features / 核心特性

- **Dense 2D Fenwick Tree**: O(log R · log C) point updates and inclusion-exclusion sub-rectangle sums with density metrics.
- **Coordinate-Compressed Sparse Mode**: Queries huge logical coordinate spaces with compact memory proportional to active points.
- **Hot-Region Scanner**: Slides a fixed window over the 2D grid to locate top-K highest-density regions.
- **Quadrant Rollups**: Summarizes delta updates and NW/NE/SW/SE quadrant totals.
- **Complexity Benchmark**: Compares BIT operation counts against naive O(R · C) rectangle scans.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
|------|------------------|-----------|
| `rect_sum_queries` | Point updates + sub-rectangle sum & density queries | 单点更新与子矩形求和/密度查询 |
| `sparse_rect_query` | Coordinate-compressed sparse 2D rectangle queries | 坐标压缩稀疏二维矩形查询 |
| `find_hot_regions` | Mine top-K highest-sum sliding windows | 挖掘总和最高的 Top-K 热点窗口 |
| `matrix_diff` | Apply delta events & report quadrant totals | 应用增量事件并汇总四象限值 |
| `benchmark_2d` | Compare 2D BIT ops vs naive rectangle scan | 对比二维树状数组与暴力扫描开销 |

## CLI Usage / 命令行用法

```bash
python -m src.fenwick_2d_grid --list-tools
python -m src.fenwick_2d_grid --tool rect_sum_queries --args '{"matrix":[[1,2],[3,4]],"queries":[[0,0,1,1]]}'
```

## Python API / Python 调用示例

```python
from src import handle_tool

mat = [[1, 2, 3], [4, 5, 6], [7, 8, 9]]
res = handle_tool("rect_sum_queries", {"matrix": mat, "queries": [[0, 0, 1, 1], [1, 1, 2, 2]]})
print(res["result"]["answers"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
