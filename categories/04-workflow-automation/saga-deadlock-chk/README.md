# Wait-For Deadlock Detector / 分布式等待图死锁检测器

Pure-Python 3.12 stdlib distributed wait-for graph deadlock detector, minimum-cost victim selector, and canonical lock-ordering recommender.
纯 Python 3.12 标准库分布式等待图死锁检测器、最小代价牺牲者选择与全局锁序推荐工具。

- Homepage: <https://superai.fan/plugins/saga-deadlock-chk>
- License: MIT

## Features / 核心功能

- **Wait-For Cycle Detection**: Constructs transaction wait-for graphs and finds exact deadlock cycles across concurrent workflows.
  **等待图环检测**：构建事务等待有向图并定位全部死锁循环。
- **Lowest-Cost Victim Selection**: Breaks every detected cycle by aborting the lowest-cost (or least-progressed) transactions.
  **最小代价牺牲者选择**：按中止成本与进度贪心选出打断全部死锁环的最小牺牲集。
- **Lock-Ordering Conflict Analysis**: Detects inverted acquisition pairs across workflow sequences and suggests canonical global order.
  **锁序冲突分析**：识别逆序加锁组合并推荐全局一致锁序。
- **Timeline Simulation & Hygiene Audit**: Replays lock/unlock events and audits deadlock resilience controls.
  **加锁时间线模拟与审计**：重放加锁事件流并评估防死锁规范性。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `detect_deadlocks` | Detect deadlock cycles from active transaction lock/wait snapshots. |
| `select_abort_victims` | Compute lowest-cost transactions to abort to break all cycles. |
| `check_lock_ordering` | Find inverted lock orders across workflows and propose global order. |
| `simulate_lock_timeline` | Replay timestamped lock/unlock events and flag deadlocks. |
| `audit_locking_hygiene` | Score a locking plan for cycles, ordering, and timeouts. |

## CLI Usage / 命令行用法

```bash
python -m src.saga_deadlock_chk --list-tools
python -m src.saga_deadlock_chk --tool detect_deadlocks --args '{"transactions": [{"id": "t1", "holds": ["r1"], "waits_for": ["r2"]}, {"id": "t2", "holds": ["r2"], "waits_for": ["r1"]}]}'
```

## Python API Example / Python 调用示例

```python
from src.saga_deadlock_chk import handle_tool

txs = [
    {"id": "tx1", "holds": ["res_a"], "waits_for": ["res_b"], "abort_cost": 10},
    {"id": "tx2", "holds": ["res_b"], "waits_for": ["res_a"], "abort_cost": 50},
]
out = handle_tool("select_abort_victims", {"transactions": txs})
print(out["ok"], out["result"]["victims"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
