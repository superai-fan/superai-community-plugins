# LSM Bloom & Cache Tuner / LSM布隆与缓存调优器

Pure-Python (stdlib only, zero network) analytical LSM-tree optimizer for Monkey non-uniform Bloom-filter bit allocation, block-cache sizing, compaction-ratio Pareto sweeps, and storage strategy comparisons.

纯 Python（仅标准库、零网络）LSM 树解析调优工具，支持 Monkey 非均匀布隆位数分配、块缓存内存拆分、合并放大比帕累托扫描与策略选型对比。

## Features / 核心特性

- **Monkey Optimal Bloom Allocation**: Redistributes a fixed Bloom memory budget exponentially across levels to minimize worst-case zero-result lookup I/O.
- **Read/Write/Memory Pareto Frontier**: Grid-sweeps `(size_ratio, bloom_bits)` and isolates non-dominated tuning points.
- **Block-Cache Partitioning**: Allocates RAM across pinned Bloom filters, index blocks, and hot data cache blocks.
- **Compaction Strategy Comparison**: Compares `leveled`, `tiered`, and `hybrid` analytical WA/RA/SA trade-offs.
- **Workload SLA Advisor**: Recommends concrete compaction and filter settings meeting target amplification ceilings.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
|------|------------------|-----------|
| `optimize_monkey_bits` | Compare uniform vs Monkey per-level Bloom bits | 对比均匀与 Monkey 分层布隆分配 |
| `pareto_sweep` | Find read-amp vs write-amp vs memory Pareto points | 扫描读写放大与内存的帕累托前沿 |
| `size_block_cache` | Split RAM across filters, indexes, and hot blocks | 规划过滤器、索引与热数据缓存比例 |
| `compare_strategies` | Compare leveled, tiered, and hybrid LSM metrics | 对比三种 LSM 合并策略放大指标 |
| `recommend_lsm_config` | Emit starter LSM config under SLA budgets | 基于 SLA 预算推荐 LSM 参数组合 |

## CLI Usage / 命令行用法

```bash
python -m src.lsm_bloom_tuner --list-tools
python -m src.lsm_bloom_tuner --tool optimize_monkey_bits --args '{"num_levels":4,"size_ratio":10,"avg_bits_per_key":10}'
```

## Python API / Python 调用示例

```python
from src import handle_tool

res = handle_tool("optimize_monkey_bits", {"num_levels": 5, "size_ratio": 8, "avg_bits_per_key": 10})
print(res["result"]["improvement_pct"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
