# Consistent Hash Ring Comparator (`superai-token-ring-sched`)

Pure-stdlib comparator for Ketama virtual-node consistent hashing, Jump Consistent Hash, and Rendezvous (HRW) hashing on load skew and churn movement.

纯标准库一致性哈希对比器，对比 Ketama 虚拟节点环、Jump Consistent Hash 与 Rendezvous HRW 的负载倾斜与扩缩容迁移率。

## Features / 功能特性

- **Ketama Ring / Ketama 虚拟节点环**: Maps weighted nodes onto a sorted BLAKE2b hash ring with configurable virtual nodes per unit weight.
- **Jump Consistent Hash / 跳跃一致性哈希**: Zero-memory O(ln N) consistent bucket mapping with minimal key movement on tail scaling.
- **Rendezvous HRW / 最高随机权重哈希**: Stateless deterministic scoring allowing arbitrary node additions/removals without ring rebuilds.
- **Churn Movement Analyzer / 扩缩容迁移分析**: Measures exact key remapping fraction after node add/remove events vs theoretical optimum `1 / N`.
- **Algorithm Benchmark / 算法横向对比**: Ranks all three algorithms by load CV, max-to-mean ratio, and churn remapping percentage.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `assign_ketama_ring` | Map keys using a Ketama virtual-node hash ring | 使用 Ketama 虚拟节点环分配键 |
| `assign_jump_hash` | Map keys using Jump Consistent Hash buckets | 使用 Jump Consistent Hash 分配键 |
| `assign_rendezvous_hrw` | Map keys using Rendezvous Highest Random Weight | 使用 Rendezvous HRW 算法分配键 |
| `measure_churn_movement` | Compute key-movement % across node churn | 计算节点扩缩容时的键迁移比例 |
| `compare_hash_algorithms` | Compare Ketama, Jump, and HRW skew and churn | 横向对比三种算法的倾斜度与迁移率 |

## CLI Usage / 命令行用法

```text
python -m src.token_ring_sched --list-tools
python -m src.token_ring_sched --tool assign_jump_hash --args '{"keys":["k1","k2","k3"],"bucket_count":4}'
```

## Python API Example / Python 调用示例

```python
from token_ring_sched import handle_tool

keys = [f"item-{i}" for i in range(200)]
res = handle_tool("compare_hash_algorithms", {"keys": keys, "nodes": ["n1", "n2", "n3", "n4"]})
print(res["result"]["best_balance"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
