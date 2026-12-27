# edge-geo-latency

**Multi-Region Edge PoP Latency Estimator / 多区域边缘节点地理时延估算器**

Pure Python 3.12 stdlib plugin that computes great-circle Haversine distance and optical-fiber RTT latency between user regions and candidate CDN/edge PoPs, models failover penalties to secondary PoPs, computes traffic-weighted average and p95 latency, and performs greedy `k`-PoP placement optimization.

纯 Python 3.12 标准库插件：基于 Haversine 大圆距离与光纤折射传输模型估算多区域用户与候选边缘节点之间的往返时延（RTT），评估主备容灾切换增量、加权平均与 p95 时延，并执行贪心 `k`-PoP 节点选址优化。

## Tools / 工具清单

| Tool | Description (EN / ZH) |
| --- | --- |
| `estimate_pair_rtt` | Compute Haversine distance, routed fiber length, and estimated RTT between two lat/lon points. / 计算两组经纬度坐标间的球面距离、光纤路径长度与预估 RTT。 |
| `evaluate_pop_coverage` | Map user regions to primary & failover PoPs reporting weighted mean, p95 RTT, and SLA pass rate. / 为各区域分配主备边缘节点，统计加权均值、p95 时延与 SLA 达标率。 |
| `optimize_pop_placement` | Greedily select `k` PoPs from a candidate pool minimizing traffic-weighted global RTT. / 从候选节点池中贪心挑选 `k` 个节点以最小化全球加权时延。 |
| `list_reference_pops` | Return a compact built-in catalog of major global edge PoP hub coordinates. / 返回内置全球主要边缘节点参考坐标清单。 |

## CLI Usage / 命令行用法

```bash
python -m src.edge_geo_latency --list-tools

python -m src.edge_geo_latency --tool estimate_pair_rtt --args '{"lat_a":35.6762,"lon_a":139.6503,"lat_b":1.3521,"lon_b":103.8198}'
```

## Testing / 测试

```bash
python -m pytest -q
```
