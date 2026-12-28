# KV-Cache Eviction Simulator / KV 缓存驱逐策略仿真器

Offline analytical KV-cache eviction policy simulator built with pure Python 3.12 stdlib and zero network calls.

基于纯 Python 3.12 标准库的离线 KV 缓存驱逐策略解析仿真插件，零网络依赖。

## Features / 核心功能

- Simulate `sliding_window`, `attention_sink`, and `heavy_hitter` (H2O-lite) retention policies under fixed cache budgets.
- Compare policies side by side on attention-mass recall, sink preservation, heavy-hitter recall, and eviction churn.
- Estimate maximum KV-cache token budget from GPU memory, layer count, KV heads, head dimension, and dtype width.
- Generate reproducible synthetic attention traces with sink tokens, hot entities, and recency decay.

- 在固定缓存 Token 预算下仿真滑动窗口、注意力汇聚与重命中保留（H2O-lite）驱逐策略。
- 横向对比各策略的注意力质量召回率、汇聚词保留率、重命中召回率与驱逐抖动次数。
- 依据显存容量、层数、KV 头数、头维度与精度字节数估算最大 KV 缓存 Token 预算。
- 生成可复现的合成注意力轨迹，包含汇聚 Token、热点实体与近因衰减模式。

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `simulate_eviction` | Run one KV-cache eviction policy on an attention trace and score retention metrics. | 在注意力轨迹上运行单种驱逐策略并计算保留指标。 |
| `compare_policies` | Benchmark sliding window, attention sink, and heavy-hitter policies on the same trace. | 在同一轨迹上横向对比多种驱逐策略的保留质量与驱逐率。 |
| `estimate_memory_budget` | Compute KV-cache bytes per token and maximum cacheable tokens for a model config. | 计算单 Token KV 显存占用及给定显存下的最大缓存容量。 |
| `generate_synthetic_trace` | Create a deterministic attention trace with configurable sinks and heavy hitters. | 生成可配置的确定性合成注意力轨迹。 |

## CLI Usage / 命令行用法

```bash
python -m src.kv_cache_evict --list-tools
python -m src.kv_cache_evict --tool estimate_memory_budget --args '{"memory_gb": 8, "num_layers": 32, "num_kv_heads": 8, "head_dim": 128, "dtype_bytes": 2}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

trace = handle_tool("generate_synthetic_trace", {"seq_len": 24, "seed": 7})["result"]["trace"]
res = handle_tool("compare_policies", {"trace": trace, "budget": 10, "sink_tokens": 2})
assert res["ok"] is True
print(res["result"]["best_policy"])
```

## License / 许可证

MIT License. Copyright (c) 2026 SuperAI Open-Source Community.
