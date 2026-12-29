# Skip List Ordered Memory Store / 跳表有序记忆存储

Pure-Python (stdlib only, zero network) probabilistic Skip List ordered key-value memory store supporting deterministic seeded RNG, insert/search/delete, range scans, predecessor/successor queries, and level-distribution telemetry.

纯 Python（仅标准库、零网络）概率跳表有序键值记忆存储，支持固定种子可复现构建、增删查、区间扫描、前驱后继查找、层级分布统计以及比较次数基准。

## Features / 核心特性

- **Seeded Multi-Level Skip List**: Supports string or numeric ordered keys with configurable promotion probability `p` and `max_level`.
- **Range Scans**: Efficient `[low, high]` ordered scans with inclusive/exclusive bounds and cap limits.
- **Predecessor & Successor Queries**: Computes `floor` (`<=`), strict `predecessor` (`<`), `ceiling` (`>=`), and strict `successor` (`>`).
- **Level Distribution Telemetry**: Compares empirical node counts per level against expected geometric decay `N * p^(L-1)`.
- **Search Comparison Benchmark**: Measures Skip List hop counts against linear scan `N/2`.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
|------|------------------|-----------|
| `skip_ops` | Run insert, delete, and search ops with comparisons | 执行跳表增删查与比较统计 |
| `range_scan` | Scan ordered key-value pairs within `[low, high]` | 执行区间有序键值扫描 |
| `neighbors` | Find predecessor/floor and successor/ceiling keys | 查询前驱、地板、后继与天花板键 |
| `level_stats` | Inspect empirical vs theoretical level distribution | 输出层级分布与理论几何对比 |
| `benchmark_search` | Benchmark skip-list hops vs linear scan | 对比跳表查找与线性扫描开销 |

## CLI Usage / 命令行用法

```bash
python -m src.skip_list_mem --list-tools
python -m src.skip_list_mem --tool range_scan --args '{"items":[[10,"a"],[20,"b"],[30,"c"]],"low":15,"high":30}'
```

## Python API / Python 调用示例

```python
from src import handle_tool

res = handle_tool("neighbors", {
    "items": [[10, "t1"], [25, "t2"], [50, "t3"]],
    "queries": [20, 25],
})
print(res["result"]["results"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
