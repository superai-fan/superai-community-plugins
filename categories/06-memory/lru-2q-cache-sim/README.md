# LRU/2Q/TinyLFU Cache Simulator / 多策略缓存淘汰模拟器

Pure-Python (stdlib only, zero network) admission-aware cache simulator comparing `LRU`, `FIFO`, `2Q`, and `TinyLFU-lite` scan-resistance on real or synthetic mixed Zipf + sequential workloads.

纯 Python（仅标准库、零网络）感知准入的缓存淘汰模拟器，在真实轨迹或合成 Zipf + 顺序扫描混合负载上对比 `LRU`、`FIFO`、`2Q` 与 `TinyLFU-lite` 的命中率与抗扫描污染能力。

## Features / 核心特性

- **Four Real Policies**: Implements `lru`, `fifo`, `two_q` (probation `A1in`, ghost `A1out`, protected `Am`), and `tinylfu_lite` (window + Count-Min Sketch admission filter + main LRU).
- **Mixed Trace Generator**: Synthesizes deterministic Zipf hot-set workloads interleaved with sequential scan bursts.
- **Miss/Hit-Ratio Curves**: Tracks windowed hit rates across time and sweeps cache capacities.
- **Scan-Pollution Audit**: Quantifies hot-set hit rate before, during, and after a sequential scan burst.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
|------|------------------|-----------|
| `simulate_cache` | Replay a trace under one eviction/admission policy | 在单策略下重放访问轨迹并统计指标 |
| `compare_policies` | Compare LRU, FIFO, 2Q, and TinyLFU-lite side by side | 并排对比四种缓存策略的命中率 |
| `generate_mixed_trace` | Generate Zipf + sequential-scan synthetic trace | 生成混合 Zipf 与顺序扫描测试轨迹 |
| `sweep_capacity` | Sweep capacities to emit hit-ratio curves | 扫描缓存容量输出命中率曲线 |
| `analyze_scan_resistance` | Measure hot-set retention across a scan burst | 量化顺序扫描冲击下的热点保留率 |

## CLI Usage / 命令行用法

```bash
python -m src.lru_2q_cache_sim --list-tools
python -m src.lru_2q_cache_sim --tool compare_policies --args '{"capacity":8,"num_requests":400}'
```

## Python API / Python 调用示例

```python
from src import handle_tool

res = handle_tool("analyze_scan_resistance", {"capacity": 12, "hot_keys": 10, "scan_len": 40})
print(res["result"]["ranking"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
