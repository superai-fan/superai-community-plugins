# offline-sync-plan

**Delta-Watermark & Batch Pagination Planner / 移动离线增量水位与分批同步规划器**

Pure Python 3.12 stdlib plugin that designs reliable watermark-based delta sync plans for mobile offline-first apps: validates tombstone retention TTL against client staleness (triggering full-resync fallback when needed), slices pending records into cellular-safe byte-capped batches, and builds deterministic resume checkpoint plans.

纯 Python 3.12 标准库插件：面向移动端离线优先应用设计增量水位同步计划，校验客户端离线时长与墓碑保留周期（防止漏删并提示全量重同步），按蜂窝单包字节上限切分批次，并生成可中断恢复的检查点规划。

## Tools / 工具清单

| Tool | Description (EN / ZH) |
| --- | --- |
| `evaluate_sync_window` | Decide `delta_sync` vs `full_resync` from client watermark age and server tombstone retention TTL. / 根据客户端水位落后时长与服务端墓碑保留期判定增量同步或全量重同步。 |
| `plan_delta_batches` | Pack pending record descriptors into byte-capped batches for constrained cellular links. / 按单包字节上限将待同步变更记录切分为适合弱网传输的批次。 |
| `build_resume_checkpoint` | Compute exact resume state and remaining work after an interrupted multi-batch sync. / 根据已提交批次与失败点计算精确断点恢复水位与剩余工作量。 |
| `audit_tombstone_coverage` | Check deletion tombstone records for missing IDs, expired retention, and duplicate versions. / 审计删除墓碑记录的 ID 完整性、过期保留状态与重复版本。 |

## CLI Usage / 命令行用法

```bash
python -m src.offline_sync_plan --list-tools

python -m src.offline_sync_plan --tool evaluate_sync_window --args '{"client_watermark_ts":1700000000,"server_watermark_ts":1700086400,"tombstone_ttl_days":30}'
```

## Testing / 测试

```bash
python -m pytest -q
```
