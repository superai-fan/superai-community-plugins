# Splay Tree Self-Adjusting Index / 伸展树自适应记忆索引

Pure-Python (stdlib only, zero network) self-adjusting Splay Tree memory index implementing `zig`, `zig-zig`, and `zig-zag` rotations, `split`/`join`, range queries, and temporal-locality benchmarks.

纯 Python（仅标准库、零网络）自适应伸展树（Splay Tree）记忆索引，实现 `zig`/`zig-zig`/`zig-zag` 旋转、分裂与连接、区间查询以及热点局部性访问加速对比。

## Features / 核心特性

- **True Bottom-Up Splaying**: Tracks exact `zig`, `zig_zig`, and `zig_zag` rotation counts and promotes hot keys to the root.
- **Split & Join Primitives**: Partitions trees at any pivot key and joins disjoint ordered trees while maintaining BST invariants.
- **Range Queries**: Returns sorted entries, counts, and numeric sums across inclusive `[low, high]`.
- **Locality Benchmark**: Compares average lookup depth of the self-adjusting Splay Tree against a static BST on skewed workloads.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
|------|------------------|-----------|
| `splay_ops` | Run insert, search, delete & track rotations | 执行增删查并统计旋转次数 |
| `split_join` | Split at pivot or join two disjoint trees | 执行树分裂或有序连接操作 |
| `range_query` | Return sorted entries and sum in `[low, high]` | 查询闭区间条目与数值总和 |
| `benchmark_locality` | Benchmark Splay vs static BST on hot traces | 对比热点局部性访问深度收益 |
| `inspect_tree` | Report root, height, rotations & inorder keys | 输出根节点、高度、旋转统计与中序序列 |

## CLI Usage / 命令行用法

```bash
python -m src.splay_tree_mem --list-tools
python -m src.splay_tree_mem --tool splay_ops --args '{"items":[[10,1],[20,2],[30,3]],"searches":[10]}'
```

## Python API / Python 调用示例

```python
from src import handle_tool

res = handle_tool("benchmark_locality", {"num_keys": 50, "hot_keys": 3, "num_queries": 200})
print(res["result"]["speedup_ratio"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
