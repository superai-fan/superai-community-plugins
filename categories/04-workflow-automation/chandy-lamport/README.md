# Chandy-Lamport Snapshot Simulator (`superai-chandy-lamport`)

Pure-stdlib simulator for Chandy-Lamport distributed global snapshots, FIFO channel marker propagation, in-transit state capture, and consistent-cut verification.

纯标准库分布式 Chandy-Lamport 全局快照仿真器，覆盖 FIFO 通道 marker 传播、在途消息捕获与一致性割集验证。

## Features / 功能特性

- **Global Snapshot Execution / 全局快照执行**: Replays local transfers, sends, receives, and marker floods across nodes to capture both node state and in-transit channel buffers.
- **Token/Value Conservation Check / 守恒量校验**: Confirms total value across snapped node balances plus in-transit messages matches the expected global invariant.
- **Consistent-Cut Verifier / 一致性割集验证**: Verifies that no captured receive event corresponds to an unrecorded send event across the cut boundary.
- **Channel Graph Readiness / 通道图就绪校验**: Checks strong connectivity and FIFO channel assumptions required for snapshot termination.
- **Recovery State Reconstruction / 恢复状态重建**: Rebuilds post-recovery node balances by draining captured in-transit messages.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `sim_global_snapshot` | Replay events and markers to capture global state | 回放事件与 marker 捕获全局快照 |
| `verify_consistent_cut` | Check whether a cut respects causal consistency | 校验割集是否满足因果一致性 |
| `check_token_conservation` | Verify node + in-transit sum equals invariant | 校验节点余额与在途消息守恒 |
| `check_snapshot_topology` | Verify strong connectivity for marker termination | 校验强连通性以保障快照收敛 |
| `reconstruct_recovery_state` | Drain captured channel messages into node states | 将在途消息回放重建恢复后状态 |

## CLI Usage / 命令行用法

```text
python -m src.chandy_lamport --list-tools
python -m src.chandy_lamport --tool check_token_conservation --args '{"node_states":{"n1":40,"n2":50},"in_transit":[{"amount":10}],"expected_total":100}'
```

## Python API Example / Python 调用示例

```python
from chandy_lamport import handle_tool

res = handle_tool(
    "sim_global_snapshot",
    {
        "nodes": ["n1", "n2"],
        "initial_balances": {"n1": 100, "n2": 100},
        "initiator": "n1",
        "events": [
            {"op": "send", "from": "n1", "to": "n2", "amount": 25, "id": "m1"},
            {"op": "marker", "from": "n1", "to": "n2"},
            {"op": "recv", "from": "n1", "to": "n2", "id": "m1"},
        ],
    },
)
print(res["result"]["conservation_ok"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
