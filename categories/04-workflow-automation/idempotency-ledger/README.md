# Idempotency Key Ledger / 幂等键账本与重放模拟器

Pure-Python 3.12 stdlib workflow idempotency-key ledger, payload-hash conflict detector, and concurrent replay simulator.
纯 Python 3.12 标准库工作流幂等键账本、载荷哈希冲突检测与并发重放模拟器。

- Homepage: <https://superai.fan/plugins/idempotency-ledger>
- License: MIT

## Features / 核心功能

- **Lifecycle State Tracking**: Tracks `in_flight`, `succeeded`, `failed`, and `expired` states with configurable TTL and stale-lease recovery.
  **全生命周期状态追踪**：追踪执行中、成功、失败与过期状态，支持租约超时回收。
- **Payload Hash Conflict Detection**: Computes canonical SHA-256 payload fingerprints to reject reused keys with mismatched payloads.
  **载荷指纹冲突检测**：基于规范化 SHA-256 哈希拦截同键不同参的重放冲突。
- **Replay Safety Metrics**: Reports duplicate suppression rate, cached replay count, peak concurrency, and avoided side effects.
  **重放安全指标**：统计重复抑制率、缓存重放次数、峰值并发与避免的重复执行数。
- **Ledger Pruning & Policy Audit**: Evicts expired records and audits TTL, lease, key-scope, and failure-retry settings.
  **过期清理与策略体检**：清理过期账本记录并审计 TTL、租约与重试配置风险。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `simulate_ledger` | Replay idempotency-key events with TTL, lease recovery, and conflict detection. |
| `detect_conflicts` | Inspect submissions for payload mismatches, missing keys, and burst duplicates. |
| `compute_replay_metrics` | Calculate duplicate suppression rate, cache hits, and saved executions. |
| `prune_expired` | Evict expired keys from a ledger snapshot at `now_sec`. |
| `audit_idempotency_policy` | Audit an idempotency configuration for safety anti-patterns. |

## CLI Usage / 命令行用法

```bash
python -m src.idempotency_ledger --list-tools
python -m src.idempotency_ledger --tool compute_replay_metrics --args '{"events": [{"key": "k1", "payload": {"amt": 10}, "t_sec": 0, "op": "submit", "result": "ok"}, {"key": "k1", "payload": {"amt": 10}, "t_sec": 1, "op": "submit"}]}'
```

## Python API Example / Python 调用示例

```python
from src.idempotency_ledger import handle_tool

out = handle_tool(
    "simulate_ledger",
    {
        "events": [
            {"op": "begin", "key": "pay-1", "payload": {"amt": 100}, "t_sec": 0},
            {"op": "complete", "key": "pay-1", "response": {"tx": "t1"}, "t_sec": 1},
            {"op": "submit", "key": "pay-1", "payload": {"amt": 100}, "t_sec": 2},
        ]
    },
)
print(out["ok"], out["result"]["trace"][-1]["outcome"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
