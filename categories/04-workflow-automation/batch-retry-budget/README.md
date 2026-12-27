# EDF & Laxity Batch Scheduler (`superai-batch-retry-budget`)

Pure-stdlib deadline-driven batch scheduler simulator supporting Earliest Deadline First (EDF), Least-Laxity First (LLF), and FIFO baselines.

纯标准库截止时间驱动批处理调度仿真器，支持最早截止时间优先（EDF）、最小松弛度优先（LLF）与 FIFO 基准对比。

## Features / 功能特性

- **EDF Scheduling / EDF 调度**: Non-preemptive Earliest Deadline First dispatch with miss counts, tardiness stats, and utilization metrics.
- **Least-Laxity Scheduling / 最小松弛度调度**: Dispatches the job with the smallest remaining slack (`deadline - now - duration`) to protect urgent tasks.
- **Policy Comparison / 策略对比**: Benchmarks EDF, LLF, and FIFO side by side on identical job arrivals.
- **Schedulability & Headroom / 可调度性与余量**: Checks aggregate processor utilization against worker capacity and computes spare headroom.
- **Queue Policy Audit / 调度策略审计**: Flags overloaded utilization, jobs with impossible deadlines (`duration > deadline - release`), and missing priorities.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `schedule_edf` | Run Earliest Deadline First batch simulation | 运行最早截止时间优先批处理仿真 |
| `schedule_llf` | Run Least-Laxity First batch simulation | 运行最小松弛度优先批处理仿真 |
| `compare_schedulers` | Compare EDF, LLF, and FIFO miss rates and tardiness | 对比 EDF、LLF 与 FIFO 的逾期率与延迟 |
| `check_schedulability` | Check utilization bound and worker headroom | 检验利用率界限与工人容量余量 |
| `audit_batch_jobs` | Flag infeasible deadlines and overloaded windows | 标记不可行截止时间与过载窗口 |

## CLI Usage / 命令行用法

```text
python -m src.batch_retry_budget --list-tools
python -m src.batch_retry_budget --tool schedule_edf --args '{"jobs":[{"id":"j1","release":0,"duration":3,"deadline":5}]}'
```

## Python API Example / Python 调用示例

```python
from batch_retry_budget import handle_tool

jobs = [
    {"id": "slow_loose", "release": 0, "duration": 4, "deadline": 20},
    {"id": "fast_urgent", "release": 0, "duration": 2, "deadline": 4},
]
print(handle_tool("compare_schedulers", {"jobs": jobs, "workers": 1})["result"]["recommended"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
