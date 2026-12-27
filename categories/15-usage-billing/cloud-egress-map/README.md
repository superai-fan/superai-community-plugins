# Cross-AZ & Cross-Region Transfer Optimizer (`cloud-egress-map`)

Bilingual FinOps network-cost optimizer that classifies service-to-service traffic flows into `same_az`, `cross_az`, `cross_region`, and `internet_egress`, identifies expensive chatter pairs, and simulates service colocation moves.

跨可用区与跨地域流量传输成本优化器：核算服务间同区、跨可用区、跨地域与公网出口带宽成本，定位高开销通信热点并模拟服务迁移就近部署的收益。

## Tools / 工具列表

1. **`analyze_traffic_matrix`** (`分析服务间跨区流量与成本分布`): Classifies every flow edge by scope (`same_az`, `cross_az`, `cross_region`, `internet_egress`), computes total USD per scope, and ranks costliest edges.
2. **`recommend_colocation_moves`** (`推荐最优服务就近迁移方案`): Tests relocating each movable service to every active AZ/region and reports the single-move savings delta.
3. **`simulate_compression_savings`** (`模拟载荷压缩与缓存减流收益`): Quantifies monthly egress savings from gzip/zstd payload reduction and edge/local caching hit rates.
4. **`aggregate_by_service_pair`** (`按服务对汇总双向流量成本`): Rolls up bidirectional traffic between `(service_a, service_b)` pairs to spot chatty microservice boundaries.

## CLI Usage / 命令行用法

```bash
python -m src.cloud_egress_map --list-tools
python -m src.cloud_egress_map --tool analyze_traffic_matrix --args '{"flows":[{"src_service":"api","dst_service":"db","src_region":"us-east","src_az":"a","dst_region":"us-east","dst_az":"b","monthly_gb":5000}]}'
```

## Testing / 测试

```bash
python -m pytest -q
```
