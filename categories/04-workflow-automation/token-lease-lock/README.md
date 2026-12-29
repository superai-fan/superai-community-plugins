# Lease Lock & Fencing Simulator / 分布式租约与围栏令牌模拟器

Pure-Python 3.12 stdlib distributed lease-lock, fencing-token, and clock-skew split-brain simulator.
纯 Python 3.12 标准库分布式租约锁、围栏令牌与时钟偏移脑裂模拟器。

- Homepage: <https://superai.fan/plugins/token-lease-lock>
- License: MIT

## Features / 核心功能

- **Lease Lifecycle & Skew Simulation**: Models `acquire`, `renew`, `release`, and `write` events with monotonic fencing tokens and per-event clock skew.
  **租约与偏移推演**：建模获取、续约、释放与写入事件，支持围栏令牌递增与时钟偏移。
- **Split-Brain & Fencing Verification**: Flags stale-writer corruption when fencing is disabled and verifies storage rejection when fencing is enforced.
  **脑裂与围栏校验**：识别无围栏陈旧写入风险并验证启用围栏后的拦截保护。
- **Clock-Skew Margin Calculator**: Computes safe lease TTL and renewal cadence from max drift, GC pause, and RTT.
  **偏移安全余量测算**：基于漂移、停顿与 RTT 推荐安全 TTL 与续约周期。
- **Contention & Policy Audit**: Tracks lock contention hotspots and scores lease configs for split-brain resilience.
  **竞争热点与策略体检**：统计锁竞争热点并评分租约配置安全性。

## Tools (MCP / SuperAI)

| Tool | Description |
| --- | --- |
| `simulate_leases` | Simulate acquire/renew/release/write events with optional fencing enforcement. |
| `check_fencing_invariants` | Verify storage write logs for strictly non-decreasing fencing tokens. |
| `compute_clock_skew_risk` | Calculate safe lease TTL and renewal interval margins. |
| `detect_contention_hotspots` | Summarize lock rejections, takeovers, and contention per resource. |
| `audit_lease_policy` | Audit lease config parameters for split-brain and expiry risks. |

## CLI Usage / 命令行用法

```bash
python -m src.token_lease_lock --list-tools
python -m src.token_lease_lock --tool compute_clock_skew_risk --args '{"lease_ttl_ms": 10000, "renew_interval_ms": 3000, "max_clock_skew_ms": 500, "max_pause_ms": 1500}'
```

## Python API Example / Python 调用示例

```python
from src.token_lease_lock import handle_tool

events = [
    {"op": "acquire", "holder": "w1", "t_ms": 0},
    {"op": "acquire", "holder": "w2", "t_ms": 5000},
    {"op": "write", "holder": "w1", "token": 1, "t_ms": 5100},
]
out = handle_tool("simulate_leases", {"events": events, "lease_ttl_ms": 4000, "enforce_fencing": True})
print(out["ok"], out["result"]["counts"]["fenced_stale_writes_blocked"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
