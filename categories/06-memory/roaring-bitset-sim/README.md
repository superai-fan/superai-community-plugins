# Roaring Compressed Bitmap Engine / Roaring压缩位图引擎

Pure-Python (stdlib only, zero network) Roaring-inspired compressed bitmap filter engine modeling `array`, `bitmap`, and `run` containers, set algebra, `rank`/`select` queries, `runOptimize()`, and memory-ratio benchmarks.

纯 Python（仅标准库、零网络）仿 Roaring 压缩位图过滤引擎，支持 `array`/`bitmap`/`run` 容器、集合代数运算、`rank`/`select` 查询、`runOptimize()` 与内存占用对比基准。

## Features / 核心特性

- **Adaptive Hybrid Containers**: Splits 32-bit doc IDs into 16-bit high-key chunks, choosing the smallest among `array` (`2*n` B), `bitmap` (`8192` B), and `run` (`4*r` B).
- **Exact Set Algebra**: Executes `AND`, `OR`, `XOR`, and `ANDNOT` across multiple named bitmaps and reports cardinality + container layouts.
- **Rank, Select & Membership**: Evaluates `contains(x)`, `rank(x)`, and `select(k)` directly on compressed containers.
- **runOptimize Analysis**: Measures bytes saved when converting contiguous array/bitmap chunks into run containers.
- **Memory Benchmarking**: Compares Roaring footprint against sorted `uint32` arrays, dense bitsets, and estimated Python sets.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
|------|------------------|-----------|
| `build_roaring` | Build Roaring bitmap and inspect container stats | 构建 Roaring 位图并输出容器统计 |
| `set_algebra` | Execute `AND`/`OR`/`XOR`/`ANDNOT` across bitmaps | 执行多集合布尔代数运算 |
| `rank_select` | Run membership, `rank(x)`, and `select(k)` queries | 执行成员检测、`rank` 与 `select` 查询 |
| `run_optimize` | Measure savings from run-length container conversion | 评估 `runOptimize` 游程压缩收益 |
| `benchmark_memory` | Compare Roaring vs uint32/dense/hash memory | 对比多种表示法的内存开销 |

## CLI Usage / 命令行用法

```bash
python -m src.roaring_bitset_sim --list-tools
python -m src.roaring_bitset_sim --tool build_roaring --args '{"values":[1,2,3,4,5,65536,65537]}'
```

## Python API / Python 调用示例

```python
from src import handle_tool

res = handle_tool("set_algebra", {
    "bitmaps": {"a": [1, 2, 3, 100], "b": [2, 3, 50, 100]},
    "op": "and",
    "names": ["a", "b"],
})
print(res["result"]["cardinality"], res["result"]["values"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
