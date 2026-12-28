# offline-sync-diff

**Client-Server State Snapshot Reconciler** / **端云状态快照差异与补丁对账引擎**

Pure Python 3.12 stdlib plugin (`superai-offline-sync-diff`, category `远程与移动端`, mode `hybrid`) for computing, applying, hashing, and three-way reconciling RFC-6902-style JSON Patch deltas between client and server snapshots.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `compute_json_patch` | Compute minimal add/replace/remove JSON Patch operations and canonical SHA-256 hashes. | 计算端云快照间的最小 add/replace/remove 补丁及前后哈希。 |
| `apply_json_patch` | Apply a patch non-destructively and verify optional expected post-hash. | 非破坏性地应用补丁并校验可选的目标状态哈希。 |
| `reconcile_three_way` | Merge base, client, and server snapshots with explicit conflict reporting. | 执行 base/client/server 三方合并并输出冲突路径明细。 |
| `canonical_snapshot_hash` | Compute canonical SHA-256 hash and structural stats for a snapshot. | 计算状态快照的规范化 SHA-256 哈希与结构统计。 |

## CLI Usage / 命令行用法

```bash
python -m src.offline_sync_diff --list-tools
python -m src.offline_sync_diff --tool compute_json_patch --args '{"client_snapshot": {"a": 1}, "server_snapshot": {"a": 2, "b": 3}}'
python -m src.offline_sync_diff --tool canonical_snapshot_hash --args '{"snapshot": {"b": 2, "a": 1}}'
```

## Testing / 测试

```bash
python -m pytest -q
```
