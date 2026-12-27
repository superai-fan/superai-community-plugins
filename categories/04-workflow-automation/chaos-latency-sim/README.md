# Chaos Tail-Latency Simulator (`superai-chaos-latency-sim`)

Pure-stdlib deterministic simulator for heavy-tailed network latency (`lognormal`/`pareto`), packet-loss retry inflation, fan-out amplification, and hedged-request speedups.

纯标准库确定性重尾网络延迟（对数正态/帕累托）、丢包重试放大、扇出尾延迟爆炸及对冲请求收益仿真器。

## Features / 功能特性

- **Heavy-Tail Sampling / 重尾分布采样**: Deterministic seeded generation of `lognormal` and `pareto` latency traces with packet-loss retry penalties.
- **Fan-Out Tail Amplification / 扇出尾延迟放大**: Models how parallel RPC fan-out turns modest per-call p99 spikes into dominant end-to-end delays.
- **Hedged-Request Simulator / 对冲请求仿真**: Compares baseline vs hedged-request p50/p95/p99 latencies and reports added backend traffic percentage.
- **Hedge Delay Sweep / 对冲阈值扫描**: Sweeps trigger delays to identify the lowest tail-latency operating point under a load cap.
- **Resilience Audit / 韧性审计**: Flags high tail-to-median ratios, elevated packet loss, and missing hedge/timeout guards.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `sim_latency_trace` | Sample lognormal/pareto latency with loss penalties | 生成重尾延迟与丢包重试轨迹 |
| `sim_fanout_tail` | Model parallel fan-out max-latency amplification | 模拟并行扇出的最大尾延迟放大 |
| `sim_hedged_requests` | Compare baseline vs hedged-request quantiles | 对比基准与对冲请求的延迟分位 |
| `sweep_hedge_delays` | Sweep hedge triggers under extra-load ceilings | 在额外负载上限下扫描对冲延迟 |
| `audit_chaos_profile` | Audit tail amplification and loss resilience | 审计尾延迟放大与丢包韧性 |

## CLI Usage / 命令行用法

```text
python -m src.chaos_latency_sim --list-tools
python -m src.chaos_latency_sim --tool sim_hedged_requests --args '{"samples":300,"hedge_delay_ms":40,"seed":7}'
```

## Python API Example / Python 调用示例

```python
from chaos_latency_sim import handle_tool

res = handle_tool("sim_hedged_requests", {"samples": 400, "distribution": "lognormal", "hedge_delay_ms": 50, "seed": 42})
print(res["result"]["p99_reduction_pct"], res["result"]["extra_load_pct"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
