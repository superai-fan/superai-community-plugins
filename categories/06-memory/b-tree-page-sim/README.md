# B+-Tree vs LSM Storage Simulator / B+树与LSM存储模拟器

Pure-Python (stdlib only, zero network) B+-tree vs LSM-tree storage-engine simulator modeling page splits, leveled/tiered compaction, write/read/space amplification (WA/RA/SA), tuning sweeps, and workload-driven engine recommendations.

纯 Python（仅标准库、零网络）B+ 树与 LSM 树存储引擎模拟器，用于模拟页分裂、Leveled/Tiered Compaction、写/读/空间放大指标（WA/RA/SA）、参数扫描和选型调优建议。

## Features / 核心特性

- **B+-Tree Page-Split Simulator**: Simulates leaf and internal node splits across sequential, random, or custom keys; computes height, fill factor, and WA/RA/SA.
- **LSM-Tree Compaction Simulator**: Models memtable flushes, SSTable levels, bloom-filter false-positive rates, and `leveled` vs `tiered` compaction amplification.
- **Side-by-Side Comparison**: Evaluates both engines under identical workload profiles with blended I/O cost and clear winner selection.
- **Parameter Tuning Sweep**: Sweeps B+-tree page sizes or LSM fanout ratios to surface balanced configurations.
- **Workload Engine Advisor**: Recommends `btree`, `lsm_leveled`, or `lsm_tiered` based on write, point-lookup, range-scan, overwrite, and space ratios.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
|------|------------------|-----------|
| `simulate_btree` | Simulate B+-tree inserts, page splits, and WA/RA/SA | 模拟 B+ 树插入、页分裂与放大指标 |
| `simulate_lsm` | Simulate LSM flushes and leveled/tiered compaction | 模拟 LSM 刷盘与分层/分级合并 |
| `compare_engines` | Compare B+-tree and LSM under a shared workload | 对比 B+ 树与 LSM 的综合 I/O 代价 |
| `sweep_tuning` | Sweep page sizes or LSM size ratios | 扫描页大小或合并放大比寻找优解 |
| `recommend_engine` | Recommend engine & tuning for a workload profile | 根据读写特征推荐存储引擎与参数 |

## CLI Usage / 命令行用法

```bash
python -m src.b_tree_page_sim --list-tools
python -m src.b_tree_page_sim --tool compare_engines --args '{"num_keys":1500,"pattern":"random","write_ratio":0.7}'
```

## Python API / Python 调用示例

```python
from src import handle_tool

res = handle_tool("simulate_lsm", {"num_keys": 2000, "strategy": "leveled", "size_ratio": 10})
print(res["result"]["amplification"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
