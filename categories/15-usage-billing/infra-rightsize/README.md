# Compute CPU/RAM Utilization Right-Sizer / 计算节点 CPU/内存利用率缩容推荐器

`superai-infra-rightsize` is a pure Python stdlib MCP plugin that evaluates CPU and memory utilization series (p50/p95/p99) against instance SKU catalogs to recommend safe right-sizing downgrades, catch under-provisioned nodes, and summarize fleet-wide annual savings.

`superai-infra-rightsize` 是一个纯 Python 标准库实现的 MCP 插件，用于根据 CPU 与内存分位利用率序列匹配实例规格目录，输出安全缩容、扩容告警以及全集群年化节省报告。

## Tools / 工具列表

1. **`recommend_instance_sku`** — Recommend the cheapest SKU fitting observed p95/p99 CPU and RAM consumption with configurable headroom factors.
   - 根据 P95/P99 资源消耗与安全余量系数推荐最低成本实例规格。
2. **`audit_fleet_rightsizing`** — Batch-audit an entire fleet of compute nodes classifying `downsize`, `upsize`, `optimal`, and `idle_candidate`.
   - 批量审计集群节点并分类为可缩容、需扩容、合适或疑似闲置。
3. **`summarize_utilization_stats`** — Compute p50, p95, p99, mean, and peak stats for CPU and memory utilization samples.
   - 计算 CPU 与内存采样序列的均值、峰值与 P50/P95/P99 分位统计。
4. **`rank_savings_opportunities`** — Rank fleet right-sizing changes by annual USD savings and risk level.
   - 按年化节省金额与风险等级排序节点调整清单。

## CLI Usage / 命令行用法

```bash
python -m src.infra_rightsize --list-tools

python -m src.infra_rightsize --tool recommend_instance_sku --args '{"current_sku":"m-8x32","cpu_pct_samples":[12,15,18,14,20],"ram_pct_samples":[22,24,25,23,26]}'
```

## Testing / 测试

```bash
python -m pytest -q
```

## Security & Privacy / 安全与隐私

- 100% Python 3.12 stdlib, zero external dependencies, zero network access.
- Executes locally on caller-provided utilization metrics and SKU catalogs.
