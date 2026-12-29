# remote-heartbeat

**Distributed Worker Lease & Liveness Sim** / **分布式节点心跳租约与假死检测模拟器**

Pure Python 3.12 stdlib plugin (`superai-remote-heartbeat`, category `远程与移动端`, mode `local_bridge`) for simulating fixed-timeout and Phi-Accrual failure detectors over worker heartbeat traces.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `simulate_failure_detector` | Simulate fixed-timeout or phi-accrual liveness detection over a heartbeat trace. | 在心跳时间戳序列上仿真固定超时或 Phi-Accrual 检测器。 |
| `compare_heartbeat_detectors` | Compare fixed-timeout and phi-accrual configurations for false positives vs detection lag. | 对比不同检测策略与阈值下的误判次数与检测延迟。 |
| `compute_phi_score` | Compute the Phi-Accrual suspicion score for an elapsed gap given sample intervals. | 根据历史间隔分布计算指定静默时长的 Phi 可疑度分值。 |
| `tune_heartbeat_lease` | Recommend heartbeat interval, timeout, and lease TTL from RTT/jitter quantiles. | 基于 RTT 与抖动分位推荐心跳间隔、超时阈值与租约 TTL。 |

## CLI Usage / 命令行用法

```bash
python -m src.remote_heartbeat --list-tools
python -m src.remote_heartbeat --tool tune_heartbeat_lease --args '{"expected_interval_ms": 1000, "p99_jitter_ms": 350}'
```

## Testing / 测试

```bash
python -m pytest -q
```
