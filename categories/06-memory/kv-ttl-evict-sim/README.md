# KV TTL Evict Sim / 记忆缓存淘汰策略模拟器

Pure-Python 3.12 stdlib memory/cache eviction policy simulator covering LRU, LFU, FIFO, TTL, and ARC-lite.
纯 Python 3.12 标准库离线记忆缓存淘汰策略模拟器，支持 LRU、LFU、FIFO、TTL 与 ARC-lite。

- Homepage: <https://superai.fan/plugins/kv-ttl-evict-sim>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Five Eviction Policies**: Simulates `lru`, `lfu`, `fifo`, `ttl`, and `arc_lite` (adaptive T1/T2 + ghost lists) over timestamped access traces.
  **五种淘汰策略**：支持 LRU、LFU、FIFO、TTL 与自适应 ARC-lite 轨迹回放。
- **Rich Telemetry**: Reports hit ratio, byte hit ratio, cold misses, conflict/capacity misses, TTL expirations, and eviction churn.
  **完整指标体系**：输出命中率、字节命中率、冷未命中、容量未命中、TTL 过期数与驱逐抖动。
- **Policy Comparison & Capacity Sizing**: Compares all policies side-by-side and sweeps candidate capacities to find the smallest cache hitting a target ratio.
  **策略对比与容量寻优**：横向比较各策略并扫描容量曲线以确定最小达标容量。
- **Trace Profiling**: Summarizes unique keys, repeat-access ratio, hot keys, and reuse-distance distribution before tuning.
  **轨迹画像分析**：分析独立键数、重访率、热点键与复用距离分布。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `simulate_policy` | Replay an access trace under one policy (`lru`, `lfu`, `fifo`, `ttl`, `arc_lite`). |
| `compare_policies` | Compare multiple eviction policies on the same trace and rank by hit ratio. |
| `size_sweep` | Sweep cache capacities to recommend the smallest size meeting a target hit ratio. |
| `profile_trace` | Summarize unique keys, hot keys, reuse ratio, and total trace bytes. |
| `explain_evictions` | Return a concise trace of evictions and TTL expirations for debugging. |

## CLI Usage / 命令行用法

```bash
python -m src.kv_ttl_evict_sim --list-tools
python -m src.kv_ttl_evict_sim --tool compare_policies --args '{"trace": ["a", "b", "a", "c", "a"], "capacity": 2}'
```

## Python API Example / Python 调用示例

```python
from src.kv_ttl_evict_sim import handle_tool

out = handle_tool("compare_policies", {"trace": ["a", "b", "c", "a", "b", "a", "d", "a"], "capacity": 3})
print(out["ok"], out["result"]["recommended_policy"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
