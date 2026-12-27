# Shared Kubernetes/Cluster Cost Splitter (`cloud-bill-split`)

Bilingual FinOps engine for allocating shared Kubernetes/cluster compute, storage, network, and idle-overhead bills across namespaces and teams using CPU/RAM request and usage weights.

共享集群与多命名空间成本分摊器：将共享集群的节点算力、持久化存储与闲置开销按 CPU 与内存申请/实耗权重分摊至各命名空间，并支持多种闲置归因模式与超配浪费分析。

## Tools / 工具列表

1. **`allocate_cluster_costs`** (`分摊共享集群账单`): Splits node compute and storage costs across namespaces using configurable CPU vs RAM cost weights, request-vs-usage blending, and idle-cost attribution modes (`proportional`, `unallocated_pool`, `equal_split`).
2. **`analyze_idle_and_slack`** (`分析闲置与超配浪费`): Quantifies cluster-level unallocated idle overhead plus per-namespace slack (requested minus actually used CPU/RAM) and dollar waste.
3. **`compare_attribution_modes`** (`对比不同闲置归因方案`): Runs side-by-side chargeback totals across `proportional`, `unallocated_pool`, and `equal_split` modes showing delta shifts per namespace.
4. **`aggregate_by_cost_center`** (`按成本中心汇总账单`): Rolls up allocated namespace bills into owning cost centers or business units with percentage shares and reconciliation check.

## CLI Usage / 命令行用法

```bash
python -m src.cloud_bill_split --list-tools
python -m src.cloud_bill_split --tool allocate_cluster_costs --args '{"cluster":{"node_cost_usd":10000,"total_cpu_cores":100,"total_ram_gb":400},"namespaces":[{"name":"api","cpu_request":40,"ram_request_gb":160,"cpu_used":30,"ram_used_gb":120}]}'
```

## Testing / 测试

```bash
python -m pytest -q
```
