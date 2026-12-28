# Paxos & Flexible Quorum Simulator (`superai-paxos-quorum-sim`)

Pure-stdlib simulator for single-decree Paxos (Prepare/Promise/Accept/Accepted), dueling proposers, and Flexible Quorum (`R + W > N`) availability modeling.

纯标准库单法令 Paxos 与灵活法定人数（`R + W > N`）共识仿真器，支持提议冲突演示与读写可用性计算。

## Features / 功能特性

- **Single-Decree Paxos / 单法令 Paxos**: Simulates ballot preparation, acceptor promises, prior-accepted value adoption, and commit quorum outcomes.
- **Dueling Proposers / 双提议者冲突**: Replays alternating ballot collisions demonstrating livelock steps and randomized-backoff resolution.
- **Flexible Quorum Validator / 灵活法定人数校验**: Verifies `R + W > N` read/write intersection and `W + W > N` write-write safety invariants.
- **Availability Math / 可用性计算**: Computes exact binomial read/write availability under independent node failure probability.
- **Quorum Policy Audit / 仲裁策略审计**: Flags unsafe quorum pairs, missing ballot backoff, and write-bottleneck configurations.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `simulate_paxos_round` | Run Prepare/Promise/Accept phases on acceptors | 运行 Paxos 准备、承诺与接受阶段仿真 |
| `simulate_dueling_proposers` | Replay alternating ballot conflicts and resolution | 模拟双提议者活锁冲突与退避收敛 |
| `check_flexible_quorum` | Validate R+W>N and W+W>N quorum safety rules | 校验读写与写写法定人数交集安全性 |
| `calc_quorum_availability` | Compute exact binomial R/W quorum availability | 计算精确二项分布读写仲裁可用性 |
| `audit_quorum_policy` | Audit Paxos/quorum parameters for safety risks | 审计 Paxos 与仲裁参数安全风险 |

## CLI Usage / 命令行用法

```text
python -m src.paxos_quorum_sim --list-tools
python -m src.paxos_quorum_sim --tool check_flexible_quorum --args '{"node_count":5,"read_quorum":2,"write_quorum":4}'
```

## Python API Example / Python 调用示例

```python
from paxos_quorum_sim import handle_tool

res = handle_tool("calc_quorum_availability", {"node_count": 5, "read_quorum": 2, "write_quorum": 4, "node_up_prob": 0.99})
print(res["result"]["read_availability"], res["result"]["write_availability"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
