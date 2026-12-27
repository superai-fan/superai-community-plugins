# Bloom Filter Lab / 布隆与计数布隆过滤器实验器

Pure-Python 3.12 stdlib Bloom and Counting-Bloom filter sizing, querying, and FP-rate lab.
纯 Python 3.12 标准库离线布隆与计数布隆过滤器实验工具包。

- Homepage: <https://superai.fan/plugins/bloom-filter-lab>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Optimal Sizing Calculator**: Computes exact optimal bit count `m`, hash functions `k`, byte size, and bits-per-item for `(expected_items, target_fp_rate)`.
  **最优容量规划**：根据预期元素数与目标误判率计算最优位长度 `m` 与哈希函数数量 `k`。
- **Classic Bloom Filter**: Uses double hashing (`h1 + i * h2`) to insert and test items with zero false negatives and exact fill-ratio estimates.
  **标准布隆过滤器**：采用双哈希策略实现零漏报插入与成员测试。
- **Counting Bloom Filter**: Supports safe insert and delete operations via integer counter buckets, reporting remaining headroom and counter peaks.
  **计数布隆过滤器**：支持安全删除操作并监控计数器峰值与容量余量。
- **Empirical FP Benchmark**: Measures actual false-positive rate against theoretical expectation on unseen negative probes.
  **实测误判率基准**：在负样本探测集上对比理论与实测误判率。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `size_filter` | Compute optimal `(m, k)`, bytes, and bits-per-item for target FP rate. |
| `bloom_query` | Insert items into a Bloom filter and test candidate membership queries. |
| `counting_bloom_ops` | Execute `insert`, `delete`, and `query` operations on a Counting-Bloom filter. |
| `measure_fp_rate` | Measure empirical vs theoretical false-positive rate on negative probe items. |
| `capacity_headroom` | Estimate inserted cardinality, current FP rate, and remaining headroom from fill ratio. |

## CLI Usage / 命令行用法

```bash
python -m src.bloom_filter_lab --list-tools
python -m src.bloom_filter_lab --tool size_filter --args '{"expected_items": 10000, "target_fp_rate": 0.01}'
```

## Python API Example / Python 调用示例

```python
from src.bloom_filter_lab import handle_tool

out = handle_tool("bloom_query", {"insert": ["alpha", "beta"], "queries": ["alpha", "gamma"], "bits": 128, "hashes": 4})
print(out["ok"], out["result"]["results"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
