# Memory Shard Router / 多租户记忆分片路由器

Pure-Python 3.12 stdlib consistent-hashing memory shard router and rebalance planner.
纯 Python 3.12 标准库离线多租户记忆分片路由与重平衡规划插件。

- Homepage: <https://superai.fan/plugins/memory-shard-router>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **Consistent Hashing Ring**: Deterministically maps `namespace:key` pairs to primary and replica shards using SHA-256 ring positions and configurable virtual nodes.
  **一致性哈希环**：基于 SHA-256 哈希环与虚拟节点确定性路由主分片与副本分片。
- **Balance & Skew Metrics**: Measures per-shard counts, min/max/std, max-to-mean skew ratio, and coefficient of variation.
  **均衡与偏斜指标**：统计各分片分布、最大/平均偏斜比及变异系数。
- **Virtual-Node Tuning**: Sweeps candidate `vnodes` counts to recommend the lowest overhead meeting a target skew budget.
  **虚拟节点调优**：扫描候选虚拟节点数并推荐满足偏斜阈值的高效配置。
- **Rebalance Migration Plan**: Compares current vs target shard topologies and computes exact moved keys and migration percentage.
  **重平衡迁移计划**：对比新旧分片拓扑并计算精确迁移键列表与迁移比例。
- **Namespace Isolation Checks**: Verifies tenant allow/deny rules, pinned dedicated shards, and cross-tenant collision hygiene.
  **命名空间隔离检查**：校验租户专属分片绑定与跨租户键冲突风险。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `route_keys` | Route `namespace:key` memory keys to primary and replica shards on a consistent hash ring. |
| `measure_balance` | Compute shard load distribution, skew ratio, and coefficient of variation. |
| `tune_vnodes` | Evaluate candidate virtual-node counts against a target skew threshold. |
| `plan_rebalance` | Compute minimal key movement when adding, removing, or resizing shards. |
| `check_isolation` | Audit multi-tenant namespace isolation, pinned shards, and key collisions. |

## CLI Usage / 命令行用法

```bash
python -m src.memory_shard_router --list-tools
python -m src.memory_shard_router --tool route_keys --args '{"shards": ["s1", "s2", "s3"], "keys": [{"namespace": "t1", "key": "k1"}], "replicas": 2}'
```

## Python API Example / Python 调用示例

```python
from src.memory_shard_router import handle_tool

out = handle_tool("route_keys", {"shards": ["s1", "s2", "s3"], "keys": [{"namespace": "alpha", "key": "pref:theme"}], "replicas": 2})
print(out["ok"], out["result"]["routes"][0]["primary"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
