# Adaptive AIMD Rate Controller (`superai-rate-adaptive-aimd`)

Pure-stdlib AIMD and Vegas-lite adaptive concurrency-limit controller simulator for workflow and service backpressure engineering.

纯标准库 AIMD 与 Vegas-lite 自适应并发限流控制器仿真器，用于工作流与服务的背压工程与容量调优。

## Features / 功能特性

- **AIMD Simulation / AIMD 仿真**: Additive increase on healthy windows, multiplicative decrease on latency breaches or error bursts, optional slow-start phase and cooldown ticks.
- **Vegas-lite RTT Gradient / Vegas-lite 延迟梯度**: Tracks observed `min_rtt`, estimates in-flight queue depth from RTT inflation, and adjusts limits against `alpha` / `beta` / `gamma` thresholds.
- **Side-by-Side Comparison / 控制器对比**: Evaluates AIMD, Vegas-lite, and a fixed concurrency limit on the same trace (throughput, dropped requests, p95 latency, oscillation CV, stability score).
- **Parameter Sweep / 参数网格调优**: Searches combinations of `add_step` and `backoff_factor` to balance throughput and stability under a target drop ceiling.
- **Config Audit / 配置审计**: Scores controller policies for common misconfigurations (inverted bounds, aggressive backoff, missing cooldown, excessive step size).

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `simulate_aimd` | Replay a trace through an AIMD concurrency controller | 使用 AIMD 并发控制器回放轨迹 |
| `simulate_vegas` | Replay a trace through a Vegas-lite RTT gradient controller | 使用 Vegas-lite RTT 梯度控制器回放轨迹 |
| `compare_controllers` | Compare AIMD, Vegas-lite, and fixed limit side by side | 并排对比 AIMD、Vegas-lite 与固定限流 |
| `tune_aimd_params` | Sweep AIMD step and backoff grids for optimal trade-off | 网格搜索 AIMD 步长与退避参数组合 |
| `audit_controller_config` | Validate and score adaptive limiter policy settings | 检查并评估自适应限流配置健康度 |

## CLI Usage / 命令行用法

```text
python -m src.rate_adaptive_aimd --list-tools
python -m src.rate_adaptive_aimd --tool simulate_aimd --args '{"trace":[{"rtt_ms":40,"offered":12,"error_rate":0.0}],"initial_limit":10}'
```

## Python API Example / Python 调用示例

```python
from rate_adaptive_aimd import handle_tool

trace = [
    {"rtt_ms": 40, "offered": 8, "error_rate": 0.0},
    {"rtt_ms": 45, "offered": 12, "error_rate": 0.0},
    {"rtt_ms": 180, "offered": 16, "error_rate": 0.12},
    {"rtt_ms": 60, "offered": 10, "error_rate": 0.0},
]
res = handle_tool("compare_controllers", {"trace": trace, "fixed_limit": 10})
print(res["result"]["recommended"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
