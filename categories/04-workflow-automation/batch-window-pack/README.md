# Batch Windowing & Rate Planner / 流式微批窗口与削峰规划器

Pure-Python 3.12 stdlib streaming micro-batch windowing, flush-trigger packing, latency percentile analytics, and rate-smoothing planner.
纯 Python 3.12 标准库流式微批窗口分配、多阈值打包、刷写延迟分位数分析与削峰规划器。

- Homepage: <https://superai.fan/plugins/batch-window-pack>
- License: MIT

## Features / 核心功能

- **Tumbling, Sliding & Session Windows**: Assigns timestamped events into deterministic tumbling, sliding, or session-gap windows.
  **三大窗口模式**：支持滚动窗口、滑动窗口与会话间隙窗口分配。
- **Multi-Trigger Micro-Batch Packing**: Flushes batches on `max_count`, `max_bytes`, `max_wait_ms`, or end-of-stream and records exact trigger reasons.
  **多阈值微批打包**：支持条数、字节数、最大等待时间及流结束刷写并记录触发原因。
- **Flush Latency & Overhead Analytics**: Computes `p50`/`p95`/`p99`/`max` wait latencies, fill ratios, and RPC overhead reduction.
  **延迟分位与开销分析**：计算等待延迟分位数、填充率与请求开销降幅。
- **Rate Smoothing & Config Advisor**: Quantifies peak-rate reduction and recommends batch limits for target latency SLAs.
  **削峰评估与参数推荐**：衡量突发流量削峰比例并给出最优微批阈值建议。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `assign_windows` | Group timestamped events into tumbling, sliding, or session-gap windows. |
| `pack_micro_batches` | Pack events by `max_count`, `max_bytes`, and `max_wait_ms` triggers. |
| `compute_flush_stats` | Compute latency percentiles, fill ratio, and RPC savings from packed batches. |
| `simulate_rate_smoothing` | Measure peak-rate reduction and buffer high-water mark for bursty traffic. |
| `recommend_batch_config` | Recommend optimal batch size, byte cap, and wait timeout. |

## CLI Usage / 命令行用法

```bash
python -m src.batch_window_pack --list-tools
python -m src.batch_window_pack --tool recommend_batch_config --args '{"arrival_rps": 100, "avg_bytes": 512, "max_latency_ms": 200}'
```

## Python API Example / Python 调用示例

```python
from src.batch_window_pack import handle_tool

events = [{"t_ms": 0, "bytes": 100}, {"t_ms": 50, "bytes": 120}, {"t_ms": 300, "bytes": 90}]
out = handle_tool("pack_micro_batches", {"events": events, "max_count": 5, "max_bytes": 1024, "max_wait_ms": 200})
print(out["ok"], out["result"]["batch_count"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
