# State-Based CRDT Simulator (`superai-crdt-pn-counter`)

Pure-stdlib simulator for state-based Conflict-Free Replicated Data Types (CvRDTs): `G-Counter`, `PN-Counter`, `G-Set`, `OR-Set`, and `LWW-Register`.

纯标准库状态型无冲突复制数据类型（CRDT）仿真器，覆盖 `G-Counter`、`PN-Counter`、`G-Set`、`OR-Set` 与 `LWW-Register`。

## Features / 功能特性

- **Counter CRDTs / 计数器 CRDT**: Applies `G-Counter` increments and `PN-Counter` increments/decrements across replicas with element-wise max state merges.
- **Set CRDTs / 集合 CRDT**: Models grow-only `G-Set` union and observed-remove `OR-Set` add-wins semantics using unique dot tags.
- **LWW-Register / 最后写入胜出寄存器**: Resolves concurrent writes deterministically via `(timestamp, replica_id)` total ordering.
- **Algebraic Law Verifier / 代数性质验证**: Checks commutativity (`merge(first, second) == merge(second, first)`), idempotence, and associativity across replica samples.
- **Convergence Replay / 分区收敛回放**: Replays partitioned ops and confirms full strong eventual consistency after gossip sync.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `sim_pn_counter` | Replay G-Counter or PN-Counter ops and merges | 回放 G/PN-Counter 操作与副本合并 |
| `sim_or_set` | Replay G-Set or OR-Set add/remove operations | 回放 G-Set/OR-Set 增删与并发合并 |
| `sim_lww_register` | Merge concurrent LWW-Register writes cleanly | 合并并发 LWW-Register 写入 |
| `verify_merge_laws` | Verify commutativity, idempotence, associativity | 验证合并函数的交换、幂等与结合律 |
| `simulate_partition_sync` | Simulate split replicas healing into convergence | 模拟分区副本在同步后的最终收敛 |

## CLI Usage / 命令行用法

```text
python -m src.crdt_pn_counter --list-tools
python -m src.crdt_pn_counter --tool sim_pn_counter --args '{"replicas":["r1","r2"],"ops":[{"replica":"r1","delta":5},{"replica":"r2","delta":-2}]}'
```

## Python API Example / Python 调用示例

```python
from crdt_pn_counter import handle_tool

res = handle_tool(
    "sim_or_set",
    {
        "replicas": ["r1", "r2"],
        "ops": [
            {"replica": "r1", "op": "add", "item": "apple", "tag": "r1-1"},
            {"replica": "r2", "op": "add", "item": "apple", "tag": "r2-1"},
            {"replica": "r1", "op": "remove", "item": "apple", "observed_tags": ["r1-1"]},
        ],
    },
)
print(res["result"]["converged_elements"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
