# Quotient Filter Memory Set / 商过滤器概率集合

Pure-Python (stdlib only, zero network) Quotient-Filter-lite probabilistic set supporting canonical `is_occupied`/`is_continuation`/`is_shifted` metadata slots, cluster telemetry, zero-rehash merging, deletion, and FP benchmarking.

纯 Python（仅标准库、零网络）轻量商过滤器（Quotient Filter）概率集合，支持标准三位元数据槽、簇长度统计、免重哈希线性合并、删除与误判率基准测试。

## Features / 核心特性

- **Quotient/Remainder Metadata Table**: Splits SHA-256 fingerprints into `q` quotient bits and `r` remainder bits with linear-probed sorted runs and 3 metadata flags.
- **Zero-Rehash Merging**: Reconstructs canonical `(quotient, remainder)` fingerprints directly from table metadata and merges two filters without needing original keys.
- **Cluster Fragmentation Telemetry**: Tracks cluster counts, average/max cluster length, run counts, and load-factor warnings.
- **Deletion & Empirical FP Rate**: Supports fingerprint deletion and tests empirical FP against theoretical `1 - exp(-alpha / 2^r)`.
- **Filter Sizing Math**: Computes optimal `(q_bits, r_bits)` and bits-per-element (including 3 metadata bits per slot) vs Bloom filters.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
|------|------------------|-----------|
| `simulate_ops` | Run insert, lookup, and delete ops on a Quotient Filter | 执行插入、查询、删除并输出统计 |
| `cluster_stats` | Inspect cluster/run fragmentation at target load factor | 审计簇与运行段碎片分布 |
| `merge_filters` | Merge two Quotient Filters without rehashing keys | 免重哈希合并两个商过滤器 |
| `measure_fp_rate` | Measure empirical vs theoretical FP and FN rates | 实测误判率与零漏报校验 |
| `size_quotient` | Calculate `q_bits`, `r_bits`, and bits/item vs Bloom | 计算商过滤器容量参数与内存对比 |

## CLI Usage / 命令行用法

```bash
python -m src.bloom_quotient --list-tools
python -m src.bloom_quotient --tool size_quotient --args '{"expected_items":1000,"target_fp_rate":0.01}'
```

## Python API / Python 调用示例

```python
from src import handle_tool

res = handle_tool("merge_filters", {
    "items_left": ["alpha", "beta", "gamma"],
    "items_right": ["delta", "epsilon"],
    "queries": ["alpha", "epsilon", "zeta"],
    "q_bits": 5,
    "r_bits": 8,
})
print(res["result"]["lookup_results"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
