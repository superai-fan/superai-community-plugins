# Raft Consensus Term Simulator (`superai-raft-term-sim`)

Pure-stdlib deterministic simulator for Raft-style leader elections, term increments, majority quorums, log replication, and network partition healing.

纯标准库确定性 Raft 风格共识仿真器，覆盖领导者选举、任期递增、多数派法定人数、日志复制及网络分区愈合分析。

## Features / 功能特性

- **Quorum Calculator / 法定人数计算**: Computes majority quorum, fault-tolerance budget, and split-brain risk for cluster sizes (odd vs even).
- **Leader Election Simulator / 选举仿真**: Steps through candidate timeouts, term bumps, log up-to-date vote rules, and split-vote retries.
- **Log Replication & Commit / 日志复制与提交**: Tracks leader append, follower ack lags, commit-index advancement, and unacknowledged entries.
- **Partition & Heal Timeline / 分区与愈合时间线**: Verifies that minority partitions stall writes while majority partitions elect a higher-term leader and reconcile on heal.
- **Cluster Policy Audit / 集群策略审计**: Flags even node counts, oversized election timeouts relative to heartbeats, and missing pre-vote guards.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `calc_quorum_safety` | Compute quorum size and fault tolerance for N nodes | 计算 N 节点集群法定人数与容错能力 |
| `simulate_election` | Simulate a Raft election round with vote rules | 模拟 Raft 投票与任期递增选举轮次 |
| `simulate_replication` | Simulate log replication and commit advancement | 模拟日志复制与提交索引推进 |
| `simulate_partition_heal` | Model split partition isolation and heal sync | 模拟网络分区隔离与愈合同步过程 |
| `audit_raft_config` | Audit cluster sizing, timeouts, and pre-vote flags | 审计集群节点数、超时与 pre-vote 配置 |

## CLI Usage / 命令行用法

```text
python -m src.raft_term_sim --list-tools
python -m src.raft_term_sim --tool calc_quorum_safety --args '{"node_count":5}'
```

## Python API Example / Python 调用示例

```python
from raft_term_sim import handle_tool

res = handle_tool(
    "simulate_partition_heal",
    {"nodes": ["n1", "n2", "n3", "n4", "n5"], "leader": "n1", "minority": ["n1", "n2"], "base_term": 3},
)
print(res["result"]["new_leader"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
