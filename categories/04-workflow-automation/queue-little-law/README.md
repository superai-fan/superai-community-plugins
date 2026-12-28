# Queueing & Little's Law Simulator / 排队论与利特尔法则容量模拟器

Pure-Python 3.12 stdlib Little's Law and exact M/M/c Erlang-C queueing capacity simulator for worker pools and workflow engines.
纯 Python 3.12 标准库利特尔法则与精确 M/M/c Erlang-C 排队论容量模拟器，面向工作池与自动化任务队列调优。

- Homepage: <https://superai.fan/plugins/queue-little-law>
- License: MIT

## Features / 核心功能

- **Little's Law Solver**: Solves `L = λ × W` from any two known parameters (arrival rate, concurrency, dwell time).
  **利特尔法则求解器**：给定任意两项参数即可求解并发数、到达率或平均停留时长。
- **Exact M/M/c Erlang-C Analysis**: Computes utilization, queue-wait probability, avg/p95 wait times, queue depth, and saturation warnings.
  **精确 M/M/c Erlang-C 分析**：计算利用率、排队概率、平均/P95 等待时长、队列深度及饱和告警。
- **SLA Worker-Pool Sizing**: Finds the smallest worker count satisfying target p95 wait, average wait, and utilization caps.
  **SLA 工作池定容**：自动求解满足延迟与利用率目标的最小 Worker 数量。
- **Cost-vs-Latency Curve & Burst Check**: Sweeps worker counts with hourly cost and tests peak-burst resilience.
  **成本-延迟曲线与突发校验**：扫描不同并发度下的成本与延迟权衡并检测突发饱和风险。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `compute_littles_law` | Solve `L = λ × W` given any two of `arrival_rps`, `concurrency`, `avg_time_sec`. |
| `analyze_mmc_queue` | Compute exact Erlang-C M/M/c queueing metrics and saturation status. |
| `size_worker_pool` | Find minimum workers satisfying latency and utilization SLA targets. |
| `sweep_latency_curve` | Emit worker-count vs wait-time and hourly-cost curve points. |
| `check_burst_saturation` | Check baseline and peak-burst traffic against current worker capacity. |

## CLI Usage / 命令行用法

```bash
python -m src.queue_little_law --list-tools
python -m src.queue_little_law --tool analyze_mmc_queue --args '{"arrival_rps": 8, "service_time_sec": 0.5, "workers": 6}'
```

## Python API Example / Python 调用示例

```python
from src.queue_little_law import handle_tool

out = handle_tool("size_worker_pool", {"arrival_rps": 20, "service_time_sec": 0.25, "max_p95_wait_sec": 0.1})
print(out["ok"], out["result"]["recommended_workers"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
