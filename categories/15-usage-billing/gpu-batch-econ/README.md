# Inference Concurrency vs Cost-Per-Token (`gpu-batch-econ`)

Bilingual FinOps capacity modeler linking GPU hourly pricing, dynamic batch concurrency, KV-cache memory limits, TTFT/TPOT latency SLAs, and effective cost per 1M tokens across utilization regimes.

推理并发批大小与百万 Token 成本曲线：在 GPU 显存与延迟 SLA 约束下，测算动态批大小（Batch Size）与集群利用率对吞吐量及百万令牌单价的影响，对比自建托管与按量 API 盈亏平衡点。

## Tools / 工具列表

1. **`sweep_batch_economics`** (`扫描批大小与百万 Token 成本曲线`): Evaluates candidate batch sizes reporting throughput (tok/s), estimated TTFT/TPOT latency, KV-cache VRAM headroom, and cost per 1M tokens with SLA feasibility flags.
2. **`utilization_cost_curve`** (`测算不同利用率下的有效单价`): Shows how diurnal GPU utilization (e.g., 15%–90%) scales real cost per 1M tokens compared against peak theoretical cost.
3. **`compare_selfhost_vs_api`** (`对比自建 GPU 与按量 API 成本`): Compares blended self-hosted cost per 1M tokens (including ops overhead) against a commercial API rate card.
4. **`size_gpu_fleet`** (`按峰值吞吐与 SLA 反推 GPU 卡数`): Calculates minimum GPU replicas required for a target tokens/second SLA with N+1 redundancy headroom.

## CLI Usage / 命令行用法

```bash
python -m src.gpu_batch_econ --list-tools
python -m src.gpu_batch_econ --tool sweep_batch_economics --args '{"gpu_hourly_usd":2.5,"gpu_count":1,"base_tps_batch1":48,"vram_gb":80,"model_vram_gb":18}'
```

## Testing / 测试

```bash
python -m pytest -q
```
