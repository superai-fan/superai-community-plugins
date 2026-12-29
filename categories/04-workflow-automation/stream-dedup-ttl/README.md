# Stream Deduplicator TTL Lab (`superai-stream-dedup-ttl`)

Pure-stdlib simulator for sliding-window event deduplication with TTL expiry, capacity eviction churn, late-duplicate escape rates, and RAM sizing.

纯标准库滑动窗口事件去重仿真器，覆盖 TTL 过期、容量淘汰抖动、迟到重复逃逸率与内存占用规划。

## Features / 功能特性

- **TTL Window Simulation / TTL 窗口仿真**: Replays `(id, ts)` events through a bounded TTL dedup map, reporting caught duplicates, expired-and-missed duplicates, and capacity evictions.
- **TTL Sweep Curve / TTL 扫描曲线**: Evaluates multiple candidate TTLs to balance duplicate catch rate against peak active keys and RAM footprint.
- **Memory Footprint Sizing / 内存容量估算**: Sizes exact or hashed key stores across ingestion EPS, TTL horizon, and per-entry overhead bytes.
- **Duplicate Lag Profile / 重复延迟画像**: Measures inter-duplicate lag quantiles to recommend a safe TTL window for target catch accuracy.
- **Dedup Policy Audit / 去重策略审计**: Flags missing capacity caps, overly short TTL windows, and unhashed high-cardinality key risks.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `simulate_dedup_window` | Replay events through bounded TTL dedup store | 回放事件至有界 TTL 去重存储 |
| `sweep_ttl_tradeoff` | Compare catch rate vs memory across TTL values | 对比不同 TTL 的去重率与内存开销 |
| `size_dedup_memory` | Size RAM footprint for EPS and TTL horizon | 按吞吐与 TTL 估算去重内存占用 |
| `profile_duplicate_lags` | Measure duplicate lag quantiles and ideal TTL | 分析重复间隔分位并推荐 TTL |
| `audit_dedup_policy` | Audit dedup config for leaks and escape risks | 审计去重配置的内存与漏检风险 |

## CLI Usage / 命令行用法

```text
python -m src.stream_dedup_ttl --list-tools
python -m src.stream_dedup_ttl --tool size_dedup_memory --args '{"events_per_sec":500,"ttl_sec":600,"entry_bytes":64}'
```

## Python API Example / Python 调用示例

```python
from stream_dedup_ttl import handle_tool

events = [
    {"id": "e1", "ts": 0},
    {"id": "e1", "ts": 10},
    {"id": "e1", "ts": 120},
]
print(handle_tool("simulate_dedup_window", {"events": events, "ttl_sec": 60})["result"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
