# Quadtree Spatial Memory Index / 四叉树空间记忆索引

Pure-Python (stdlib only, zero network) 2D Quadtree spatial memory index supporting point and bounding-box insertion, range and circle queries, branch-and-bound k-NN search, split-depth telemetry, and density clustering.

纯 Python（仅标准库、零网络）二维四叉树空间记忆索引，支持点与包围盒插入、矩形与圆形范围查询、优先队列分支定界 k-NN 检索、分裂深度遥测与高密度聚类。

## Features / 核心特性

- **Point & BBox Insertion**: Recursively subdivides quadrants (NW, NE, SW, SE) when leaf capacity is exceeded up to `max_depth`.
- **Pruned Range & Circle Queries**: Returns matching records plus visited-node counts and pruning efficiency ratios.
- **Best-First k-NN Search**: Priority-queue search using exact point-to-AABB lower-bound distance pruning.
- **Density Clustering**: Merges adjacent dense leaf cells into connected clusters with centroids and bounding boxes.
- **Subdivision Telemetry**: Reports depth histograms, quadrant balance, split counts, and occupancy stats.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
|------|------------------|-----------|
| `build_index` | Build a 2D Quadtree over points or bounding boxes | 构建点或包围盒二维四叉树索引 |
| `query_range` | Execute pruned rectangular or circular range search | 执行矩形或圆形剪枝范围查询 |
| `query_knn` | Best-first heap k-NN search with distance bounds | 基于优先队列剪枝的 k 近邻查询 |
| `density_clusters` | Merge adjacent dense leaves into spatial clusters | 合并高密度叶子单元为空间簇 |
| `get_telemetry` | Report depth histogram, splits, and quadrant counts | 输出树深度分布、分裂数与象限统计 |

## CLI Usage / 命令行用法

```bash
python -m src.quadtree_spatial --list-tools
python -m src.quadtree_spatial --tool query_knn --args '{"points":[{"id":"p1","x":1,"y":2},{"id":"p2","x":9,"y":8}],"x":0,"y":0,"k":1}'
```

## Python API / Python 调用示例

```python
from src import handle_tool

pts = [
    {"id": "a", "x": 1.0, "y": 1.0},
    {"id": "b", "x": 1.5, "y": 1.2},
    {"id": "c", "x": 9.0, "y": 9.0},
]
res = handle_tool("query_knn", {"points": pts, "x": 1.1, "y": 1.1, "k": 2})
print(res["result"]["neighbors"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
