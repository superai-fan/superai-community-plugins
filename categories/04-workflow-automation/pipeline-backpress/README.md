# Reactive Backpressure Simulator (`superai-pipeline-backpress`)

Pure-stdlib simulator for reactive-streams `request(n)` credit flow, slow-consumer buffering, and overflow strategies (`block`, `drop_newest`, `drop_oldest`, `spill`).

纯标准库响应式流 `request(n)` 信用背压仿真器，对比阻塞、丢新、丢旧与溢出落盘策略下的吞吐、丢弃率与峰值内存。

## Features / 功能特性

- **Credit-Based Pull Flow / 信用拉取流**: Models producer bursts, consumer processing rates, bounded buffers, and `request(n)` refill replenishment.
- **Overflow Policy Comparison / 溢出策略对比**: Evaluates `block`, `drop_newest`, `drop_oldest`, and `spill` on identical arrival/service traces.
- **Buffer Footprint Sizing / 缓冲容量规划**: Computes peak queue depth, memory bytes, and minimum buffer size to avoid drops during burst windows.
- **Multi-Stage Propagation / 多级背压传播**: Simulates upstream pressure propagation across chained stages down to the source.
- **Policy Audit / 策略审计**: Flags unbounded buffers, silent drop strategies on durable streams, and missing high/low watermark hysteresis.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `simulate_credit_stream` | Simulate reactive credit flow with overflow policy | 模拟带溢出策略的响应式信用流 |
| `compare_overflow_policies` | Compare block, drop_newest, drop_oldest, spill | 对比阻塞、丢新、丢旧与落盘策略 |
| `size_buffer_capacity` | Size queue slots and memory for burst absorption | 按突发吸收目标规划缓冲槽与内存 |
| `simulate_multistage_pipe` | Trace backpressure across chained pipeline stages | 追踪多级流水线的背压传导过程 |
| `audit_backpressure_policy` | Audit buffering and drop-policy safety risks | 审计缓冲与丢弃策略配置风险 |

## CLI Usage / 命令行用法

```text
python -m src.pipeline_backpress --list-tools
python -m src.pipeline_backpress --tool size_buffer_capacity --args '{"produce_rate":120,"consume_rate":80,"burst_duration_sec":5,"item_bytes":512}'
```

## Python API Example / Python 调用示例

```python
from pipeline_backpress import handle_tool

trace = [{"produced": 20, "consumed": 10}, {"produced": 25, "consumed": 10}, {"produced": 5, "consumed": 15}]
print(handle_tool("compare_overflow_policies", {"trace": trace, "buffer_capacity": 15})["result"]["policies"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
