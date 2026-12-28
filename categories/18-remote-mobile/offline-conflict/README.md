# offline-conflict

**Structured JSON Three-Way Merge & CRDT QA / 结构化 JSON 三路合并与冲突消解器**

Pure Python 3.12 stdlib plugin that executes deterministic recursive key-path three-way JSON merges (`base`, `local`, `remote`) with pluggable conflict resolution strategies (`local_wins`, `remote_wins`, `mark`), and verifies convergence axioms (commutativity, associativity, idempotence) for **G-Counter**, **OR-Set**, and **LWW-Register** CRDT states.

纯 Python 3.12 标准库插件：执行确定性递归 JSON 三路合并并精确报告冲突键路径，支持 `local_wins`/`remote_wins`/`mark` 策略，并验证 G-Counter、OR-Set 与 LWW-Register CRDT 的交换律、结合律与幂等律收敛性质。

## Tools / 工具清单

| Tool | Description (EN / ZH) |
| --- | --- |
| `three_way_json_merge` | Recursively merge `base`, `local`, and `remote` JSON objects classifying additions, updates, deletes, and conflicts. / 递归三路合并 JSON 对象并分类统计新增、更新、删除与冲突项。 |
| `merge_g_counter` | Merge two or more G-Counter actor maps via component-wise max and compute total count. / 按节点分量取最大值合并多个 G-Counter 状态并输出总计数。 |
| `merge_or_set` | Merge Observed-Remove Set (OR-Set) states tracking unique add tags and remove tombstones. / 合并带唯一添加标签与删除墓碑的 OR-Set 状态并计算存活集合。 |
| `verify_crdt_convergence` | Verify commutativity, associativity, and idempotence across replica states for G-Counter, OR-Set, or LWW-Register. / 验证多副本 CRDT 状态在任意合并次序下的交换律、结合律与幂等律收敛。 |

## CLI Usage / 命令行用法

```bash
python -m src.offline_conflict --list-tools

python -m src.offline_conflict --tool merge_g_counter --args '{"replicas":[{"a":2,"b":1},{"a":1,"b":4,"c":3}]}'
```

## Testing / 测试

```bash
python -m pytest -q
```
