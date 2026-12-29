# Two-Phase Commit Simulator (`superai-two-phase-commit`)

Pure-stdlib simulator for distributed Two-Phase Commit (2PC) and Presumed-Abort transaction protocols, including coordinator crash recovery and blocking-window metrics.

纯标准库分布式两阶段提交（2PC）与推定中止（Presumed-Abort）仿真器，覆盖协调者崩溃恢复与阻塞窗口分析。

## Features / 功能特性

- **2PC Protocol Execution / 两阶段提交执行**: Walks prepare, participant voting (`yes`/`no`/`timeout`), decision logging, and commit/abort acknowledgments.
- **Presumed-Abort Log Analysis / 推定中止日志分析**: Compares forced-log flush counts between classic 2PC and Presumed-Abort optimization.
- **Coordinator Crash Recovery / 协调者崩溃恢复**: Determines whether in-doubt participants must block or can safely resolve from durable decision logs.
- **Blocking Window Metrics / 阻塞窗口度量**: Quantifies lock-hold duration across prepared participants under participant or coordinator delays.
- **Policy Audit / 协议策略审计**: Flags missing prepare timeouts, missing durable write-ahead logs, and cross-region synchronous 2PC latency hazards.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `simulate_2pc_tx` | Simulate 2PC prepare, voting, decision, and finish | 模拟 2PC 准备、投票、决策与提交/中止 |
| `simulate_coordinator_crash` | Model coordinator crash and in-doubt recovery | 模拟协调者崩溃与待决参与者恢复 |
| `compare_presumed_abort` | Compare classic 2PC vs Presumed-Abort log flushes | 对比经典 2PC 与推定中止的落盘次数 |
| `measure_blocking_window` | Compute participant lock-hold blocking window | 计算参与者持锁阻塞窗口时长 |
| `audit_2pc_config` | Audit 2PC timeout, WAL, and latency parameters | 审计 2PC 超时、日志与延迟风险 |

## CLI Usage / 命令行用法

```text
python -m src.two_phase_commit --list-tools
python -m src.two_phase_commit --tool simulate_2pc_tx --args '{"tx_id":"tx-1","votes":{"db1":"yes","db2":"yes"}}'
```

## Python API Example / Python 调用示例

```python
from two_phase_commit import handle_tool

res = handle_tool(
    "simulate_2pc_tx",
    {"tx_id": "order-42", "votes": {"orders": "yes", "inventory": "no"}, "presumed_abort": True},
)
print(res["result"]["decision"], res["result"]["wal_flushes"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
