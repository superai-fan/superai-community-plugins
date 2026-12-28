# K-Means & DBSCAN Kit / K-Means 与 DBSCAN 聚类工具

Pure-Python N-dimensional clustering toolkit featuring seeded k-means++ initialization, Lloyd iterations, DBSCAN density-based clustering with outlier detection, Silhouette score, Davies-Bouldin index, and elbow WCSS sweeps.

纯 Python 多维聚类工具箱，内置可复现 k-means++ 初始化与 Lloyd 迭代、DBSCAN 密度聚类及离群点识别、轮廓系数、Davies-Bouldin 指数与肘部法则 WCSS 曲线扫描。

## Features / 核心功能

- **K-Means++ (`kmeans_fit`)**: Seeded distance-weighted centroid initialization and Lloyd convergence returning cluster assignments, centroids, WCSS inertia, Silhouette score, and Davies-Bouldin index.
- **DBSCAN (`dbscan_fit`)**: Density-based clustering returning core/border/noise classifications (`-1` for outliers), cluster sizes, and quality scores over non-noise points.
- **Evaluate Clusters (`evaluate_clustering`)**: Compute mean Silhouette score, Davies-Bouldin index, and cluster-size stats for any labeled dataset.
- **Elbow Sweep (`elbow_sweep`)**: Run k-means++ across `k_values` and recommend `k` by maximum Silhouette score alongside WCSS inertia drops.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `kmeans_fit` | Run seeded k-means++ clustering with quality metrics | 运行 k-means++ 聚类并输出质量指标 |
| `dbscan_fit` | Density-based DBSCAN clustering with noise detection | 运行 DBSCAN 密度聚类并识别噪声点 |
| `evaluate_clustering` | Score Silhouette and Davies-Bouldin indices | 计算轮廓系数与 Davies-Bouldin 指数 |
| `elbow_sweep` | Sweep K values returning WCSS and Silhouette scores | 扫描 K 值返回肘部惯量与最优 K 推荐 |

## CLI Usage / 命令行用法

```bash
python -m src.kmeans_dbscan_kit --list-tools
python -m src.kmeans_dbscan_kit --tool kmeans_fit --args '{"points":[[0,0],[0.2,0.1],[5,5],[5.1,4.9]],"k":2,"seed":42}'
```

## Python API Example / Python 调用示例

```python
from src.kmeans_dbscan_kit import handle_tool

pts = [[0, 0], [0.2, 0.2], [5, 5], [5.2, 4.9], [10, 0]]
res = handle_tool("dbscan_fit", {"points": pts, "eps": 1.0, "min_samples": 2})
print(res["result"]["cluster_count"], res["result"]["noise_count"])  # 2 1
```

## License / 许可证

MIT License. Copyright (c) 2026 SuperAI Open-Source Community.
