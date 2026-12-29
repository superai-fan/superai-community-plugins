# Concurrency Primitive Simulator (`superai-workflow-mutex-sim`)

Pure-stdlib interleaving simulator for semaphores, barriers, and reader-writer locks across concurrent workflow tasks.

纯标准库并发工作流同步原语交错仿真器，覆盖信号量、屏障与读写锁的公平性、饥饿与锁顺序分析。

## Features / 功能特性

- **Semaphore Simulation / 信号量仿真**: Models permit capacity, FIFO wait queues, acquisition wait latency, and utilization timelines.
- **RWLock Fairness & Starvation / 读写锁公平与饥饿**: Compares `reader_priority`, `writer_priority`, and `fair_fifo` policies to expose reader or writer starvation.
- **Barrier Synchronization / 屏障同步**: Tracks arrival skew, straggler wait times, and release waves across parties.
- **Lock-Order Safety / 加锁顺序校验**: Detects lock-inversion pairs that could trigger deadlocks across multi-lock tasks.
- **Policy Audit / 并发策略审计**: Flags missing timeouts, unfair starvation-prone modes, and undersized semaphore permits.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `simulate_semaphore` | Simulate permit acquisition and queueing timeline | 仿真信号量许可获取与等待队列时间线 |
| `simulate_rwlock` | Simulate RWLock policies and detect starvation | 仿真读写锁策略并检测饥饿现象 |
| `simulate_barrier` | Simulate barrier arrivals, skew, and release waves | 仿真屏障到达偏斜与放行波次 |
| `verify_lock_order` | Verify deadlock-free global acquisition ordering | 校验多锁任务的无死锁全局顺序 |
| `audit_sync_policy` | Audit semaphore/RWLock/barrier configuration risks | 审计同步原语配置的风险项 |

## CLI Usage / 命令行用法

```text
python -m src.workflow_mutex_sim --list-tools
python -m src.workflow_mutex_sim --tool simulate_semaphore --args '{"permits":2,"requests":[{"id":"t1","arrival":0,"duration":5}]}'
```

## Python API Example / Python 调用示例

```python
from workflow_mutex_sim import handle_tool

reqs = [
    {"id": "w1", "mode": "write", "arrival": 0, "duration": 4},
    {"id": "r1", "mode": "read", "arrival": 1, "duration": 3},
    {"id": "r2", "mode": "read", "arrival": 1, "duration": 3},
]
print(handle_tool("simulate_rwlock", {"requests": reqs, "policy": "writer_priority"})["result"]["max_wait"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
