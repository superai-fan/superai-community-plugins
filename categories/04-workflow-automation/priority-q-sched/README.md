# WFQ & DRR Queue Scheduler / 加权公平队列与 DRR 调度模拟器

Pure-Python 3.12 stdlib Weighted Fair Queueing (WFQ) and Deficit Round-Robin (DRR) multi-tenant queue scheduler simulator with Jain's fairness index and starvation detection.
纯 Python 3.12 标准库加权公平队列（WFQ）与差额轮询（DRR）调度模拟器，支持 Jain 公平指数计算、饥饿检测与多调度器对比。

- Homepage: <https://superai.fan/plugins/priority-q-sched>
- License: MIT

## Features / 核心功能

- **DRR Simulator**: Models weighted deficit counters per tenant queue with variable job sizes and dispatch order traces.
  **DRR 模拟器**：基于每租户权重差额计数器调度变长任务并输出派发顺序。
- **WFQ Simulator**: Uses virtual finish-time tags (`size / weight`) for smooth proportional-share scheduling.
  **WFQ 模拟器**：基于虚拟完成时间戳实现平滑按比例公平调度。
- **Jain's Fairness Index**: Measures normalized allocation fairness across classes (`1.0` = perfectly fair).
  **Jain 公平指数**：量化多租户吞吐分配公平度。
- **Starvation Detection & Comparator**: Flags starving queues and compares strict priority vs DRR vs WFQ.
  **饥饿检测与算法对比**：识别长期饥饿队列并横向对比严格优先级、DRR 与 WFQ。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `simulate_drr` | Simulate Deficit Round-Robin scheduling across weighted tenant queues. |
| `simulate_wfq` | Simulate Weighted Fair Queueing using virtual finish-time tags. |
| `compute_jains_index` | Compute Jain's fairness index for allocations and optional weights. |
| `detect_starvation` | Detect starving or hoarding classes from a scheduled dispatch trace. |
| `compare_schedulers` | Compare strict priority, DRR, and WFQ on an identical workload. |

## CLI Usage / 命令行用法

```bash
python -m src.priority_q_sched --list-tools
python -m src.priority_q_sched --tool compute_jains_index --args '{"allocations": {"a": 10, "b": 10, "c": 10}}'
```

## Python API Example / Python 调用示例

```python
from src.priority_q_sched import handle_tool

jobs = [
    {"id": "j1", "tenant": "gold", "size": 10},
    {"id": "j2", "tenant": "free", "size": 10},
]
out = handle_tool("simulate_wfq", {"jobs": jobs, "weights": {"gold": 3, "free": 1}})
print(out["ok"], out["result"]["jains_index"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
