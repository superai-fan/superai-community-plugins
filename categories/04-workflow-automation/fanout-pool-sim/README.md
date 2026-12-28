# Bounded Fanout Pool Simulator / 有界工作池与背压模拟器

Pure-Python 3.12 stdlib bounded worker-pool and backpressure queue simulator supporting four overflow strategies and tail-latency analytics.
纯 Python 3.12 标准库有界工作池与背压模拟器，支持四种队列溢出策略与尾延迟分析。

- Homepage: <https://superai.fan/plugins/fanout-pool-sim>
- License: MIT

## Features / 核心功能

- **4 Backpressure Policies**: Simulates `block`, `drop_oldest`, `drop_newest`, and `shed_load` over timestamped task workloads.
  **四种背压策略**：支持阻塞、丢弃最旧、丢弃最新与高水位主动卸载。
- **Policy Comparison Matrix**: Runs identical workloads across all strategies to compare drop rate, throughput, and p95/p99 latency.
  **策略横向对比**：对同一负载运行全部策略以对比丢弃率、吞吐量与尾延迟。
- **Saturation & Buffer Sizing**: Computes time-to-full-saturation and recommends bounded queue capacities for latency SLAs.
  **饱和测算与队列定容**：计算队列写满时间并推荐满足延迟目标的缓冲上限。
- **Pool Config Audit**: Flags unbounded queue OOM risks, missing timeouts, and unsafe worker counts.
  **工作池配置体检**：识别无界队列 OOM 风险、缺失超时与并发度隐患。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `simulate_pool` | Simulate a bounded worker pool with a selected backpressure policy. |
| `compare_policies` | Compare `block`, `drop_oldest`, `drop_newest`, and `shed_load` on one workload. |
| `compute_backpressure_stats` | Compute queue growth rate and time-to-saturation under burst load. |
| `size_queue_buffer` | Recommend bounded `queue_capacity` for target queue latency. |
| `audit_pool_config` | Audit a pool config for unbounded queues and missing guardrails. |

## CLI Usage / 命令行用法

```bash
python -m src.fanout_pool_sim --list-tools
python -m src.fanout_pool_sim --tool compare_policies --args '{"tasks": [{"t_ms": 0, "duration_ms": 100}, {"t_ms": 10, "duration_ms": 100}, {"t_ms": 20, "duration_ms": 100}], "workers": 1, "queue_capacity": 1}'
```

## Python API Example / Python 调用示例

```python
from src.fanout_pool_sim import handle_tool

tasks = [{"t_ms": i * 10, "duration_ms": 80} for i in range(10)]
out = handle_tool("simulate_pool", {"tasks": tasks, "workers": 2, "queue_capacity": 3, "policy": "drop_oldest"})
print(out["ok"], out["result"]["dropped_count"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
