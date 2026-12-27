# Bully & Ring Election Simulator (`superai-bully-elect-sim`)

Pure-stdlib simulator comparing the Bully and Chang-Roberts Ring distributed leader-election algorithms on message count, rounds, and crash recovery.

纯标准库 Bully 与 Chang-Roberts 环形领导者选举算法仿真器，用于对比消息数、轮次与节点崩溃恢复开销。

## Features / 功能特性

- **Bully Election / Bully 选举**: Replays `ELECTION`, `OK`, and `COORDINATOR` broadcasts from an initiator over alive node IDs.
- **Chang-Roberts Ring / 环形选举**: Passes election tokens clockwise around the logical ring, pruning weaker candidate tokens until the highest alive ID completes a lap.
- **Algorithm Comparison / 算法对比**: Benchmarks message overhead and election rounds between Bully (`O(N^2)` worst case) and Ring (`O(N)`–`O(N^2)`).
- **Crash & Rejoin Simulation / 崩溃与重入**: Models leader failure triggering re-election and a higher-ID node rejoining to reclaim leadership.
- **Config Audit / 配置审计**: Flags large Bully clusters (`N > 20`), missing election jitter, and single-coordinator SPOF risks.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `sim_bully_election` | Simulate Bully election messages and winner | 模拟 Bully 选举消息流与胜选者 |
| `sim_ring_election` | Simulate Chang-Roberts ring token election | 模拟 Chang-Roberts 环形令牌选举 |
| `compare_election_algos` | Compare Bully vs Ring messages and rounds | 对比 Bully 与环形算法的消息与轮次 |
| `sim_crash_recovery` | Model leader crash and higher-ID rejoin | 模拟主节点崩溃重选与高 ID 节点重入 |
| `audit_election_config` | Audit cluster sizing and election hygiene | 审计集群规模与选举策略风险 |

## CLI Usage / 命令行用法

```text
python -m src.bully_elect_sim --list-tools
python -m src.bully_elect_sim --tool compare_election_algos --args '{"node_ids":[1,2,3,4,5],"initiator":1}'
```

## Python API Example / Python 调用示例

```python
from bully_elect_sim import handle_tool

res = handle_tool("compare_election_algos", {"node_ids": [1, 2, 3, 4, 5, 6], "initiator": 1})
print(res["result"]["lower_message_algo"], res["result"]["comparison"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
