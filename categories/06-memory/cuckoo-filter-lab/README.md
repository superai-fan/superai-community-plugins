# Cuckoo Filter Simulator Lab / 布谷鸟过滤器实验室

Pure-Python (stdlib only, zero network) Cuckoo-filter-lite probabilistic set supporting fingerprint insert/lookup/delete, kick-out telemetry, false-positive benchmarking, load-factor stress testing, sizing, and Bloom comparison.

纯 Python（仅标准库、零网络）布谷鸟过滤器概率集合工具，支持指纹插入/查询/删除、踢出重定位遥测、误判率测量、负载因子压测、容量计算与布隆过滤器对比。

## Features / 核心特性

- **Partial-Key Cuckoo Filter**: Supports exact `i2 = i1 ^ hash(fp)` alternate-bucket addressing using SHA-256 derived hashes (zero external deps) and native item deletion.
- **Kick-Out Telemetry**: Reports total relocations, max kick depth, load factor, and failed insertions.
- **False-Positive Benchmarking**: Measures empirical FP rate on disjoint negative probes alongside theoretical upper bounds.
- **Equal-Memory Bloom Comparison**: Compares Cuckoo vs Bloom filter bits-per-item, deletion capability, and FP trade-offs.
- **Load-Factor Stress & Sizing**: Finds empirical peak occupancy and sizes power-of-two bucket tables for target FP rates.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
|------|------------------|-----------|
| `simulate_ops` | Run insert, lookup, and delete ops on a Cuckoo filter | 执行插入、查询、删除操作与统计 |
| `measure_false_positives` | Measure empirical vs theoretical FP and FN rates | 实测误判率与零漏报校验 |
| `compare_with_bloom` | Compare Cuckoo and Bloom at equal bit budgets | 等内存预算对比布隆过滤器 |
| `stress_load_factor` | Measure peak load factor and kick-out distribution | 压测最大负载因子与踢出分布 |
| `size_filter` | Compute bucket count, fingerprint bits & memory | 计算满足目标误判率的过滤器参数 |

## CLI Usage / 命令行用法

```bash
python -m src.cuckoo_filter_lab --list-tools
python -m src.cuckoo_filter_lab --tool size_filter --args '{"expected_items":10000,"target_fp_rate":0.01}'
```

## Python API / Python 调用示例

```python
from src import handle_tool

res = handle_tool("simulate_ops", {
    "inserts": ["alpha", "beta", "gamma"],
    "lookups": ["alpha", "delta"],
    "deletes": ["beta"],
    "num_buckets": 16,
})
print(res["result"]["load_factor"], res["result"]["lookup_results"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
