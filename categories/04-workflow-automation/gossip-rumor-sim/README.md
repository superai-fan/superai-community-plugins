# Epidemic Gossip Simulator (`superai-gossip-rumor-sim`)

Pure-stdlib deterministic seeded simulator for epidemic rumor-mongering (`push`, `pull`, `push_pull`) and SWIM failure-detection convergence.

纯标准库确定性 Epidemic Gossip（`push` / `pull` / `push_pull`）与 SWIM 集群探测收敛仿真器。

## Features / 功能特性

- **Deterministic Gossip Rounds / 确定性传播轮次**: Simulates `push`, `pull`, and `push_pull` dissemination with configurable fanout and random seed.
- **Mode Comparison / 模式对比**: Benchmarks infection rounds, total messages, and duplicate ratio across all three gossip modes.
- **Partition Heal Convergence / 分区愈合收敛**: Models two isolated clusters reconnecting and tracks rounds to full rumor convergence.
- **SWIM Probe Budget / SWIM 探测开销**: Estimates indirect ping-req false-suspicion risk and per-node message overhead.
- **Config Audit / 配置审计**: Flags undersized fanout, missing suspicion timeouts, and excessive gossip period settings.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `sim_gossip_spread` | Simulate push/pull/push_pull rumor convergence | 模拟 push/pull/push_pull 传播收敛 |
| `compare_gossip_modes` | Compare all 3 modes on rounds and message cost | 对比三种模式的轮次与消息开销 |
| `sim_partition_merge` | Simulate gossip convergence after partition heal | 模拟分区愈合后的 Gossip 同步收敛 |
| `estimate_swim_overhead` | Estimate SWIM probe bandwidth and suspicion rate | 估算 SWIM 探测开销与误判率 |
| `audit_gossip_config` | Audit fanout, period, and suspicion parameters | 审计扇出、周期与怀疑超时参数 |

## CLI Usage / 命令行用法

```text
python -m src.gossip_rumor_sim --list-tools
python -m src.gossip_rumor_sim --tool sim_gossip_spread --args '{"node_count":50,"fanout":3,"mode":"push_pull","seed":7}'
```

## Python API Example / Python 调用示例

```python
from gossip_rumor_sim import handle_tool

res = handle_tool("compare_gossip_modes", {"node_count": 64, "fanout": 3, "seed": 42})
print(res["result"]["fastest_mode"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
