# Inference Batch & Replica Autoscaling Modeler / 推理集群副本数与批处理扩缩容建模器

`superai-gpu-cluster-sched` is a pure Python stdlib MCP plugin for modeling LLM inference dynamic-batching throughput, M/M/c-style queueing latency, replica autoscaling schedules, and GPU fleet cost comparisons across traffic curves.

`superai-gpu-cluster-sched` 是一个纯 Python 标准库实现的 MCP 插件，用于建模大模型推理动态批处理吞吐、排队 P95 延时、副本扩缩容策略与潮汐流量下的 GPU 集群成本。

## Tools / 工具列表

1. **`model_dynamic_batching`** — Sweep batch sizes (`1..max_batch`) to compute effective throughput (req/s), average/p95 batching + service latency, and optimal batch size meeting an SLA deadline.
   - 扫描动态批大小（`1..max_batch`），计算有效吞吐、批处理与服务延时，找到满足 SLA 的最优批大小。
2. **`size_replica_count`** — Estimate minimum replica count required to handle peak RPS under a target utilization ceiling and p95 latency budget, including warm-spare headroom.
   - 在目标利用率上限与 P95 时延预算下，估算承载峰值 RPS 所需的最小副本数与热备余量。
3. **`simulate_autoscale_curve`** — Replay an hourly RPS traffic curve comparing static peak provisioning against dynamic replica autoscaling with scale-up/down cooldown limits.
   - 回放每小时 RPS 流量曲线，对比静态峰值常驻与动态扩缩容的 GPU 小时数与成本节省。
4. **`estimate_fleet_cost`** — Compute daily, monthly, and annual fleet spend across on-demand, reserved, and spot replica mixes.
   - 计算按需、预留与抢占式实例混合部署下的日/月/年集群总成本。

## CLI Usage / 命令行用法

```bash
python -m src.gpu_cluster_sched --list-tools

python -m src.gpu_cluster_sched --tool model_dynamic_batching --args '{"base_latency_ms":120,"per_item_latency_ms":18,"max_batch_size":16,"sla_p95_ms":600}'
```

## Testing / 测试

```bash
python -m pytest -q
```

## Security & Privacy / 安全与隐私

- 100% Python 3.12 stdlib, zero external dependencies, zero network access.
- Executes locally on caller-supplied traffic curves and replica pricing.
