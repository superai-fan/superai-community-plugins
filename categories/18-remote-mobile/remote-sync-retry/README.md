# remote-sync-retry

**Idempotent Client Sync Journal Verifier** / **客户端离线同步日志幂等性与重放审计器**

Pure Python 3.12 stdlib plugin (`superai-remote-sync-retry`, category `远程与移动端`, mode `hybrid`) for auditing client-side offline sync journals, computing safe replay checkpoints, deduplicating retried ops, and verifying idempotent replay convergence.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `audit_sync_journal` | Detect non-monotonic sequence numbers, duplicate op UUIDs, gaps, and partial-batch failures. | 检测序号乱序、重复操作 UUID、序号缺口与批次部分失败风险。 |
| `plan_replay_checkpoint` | Compute contiguous acked checkpoint, pending retryable ops, and quarantined poison ops. | 计算连续确认位点、待重放操作及超限隔离操作清单。 |
| `deduplicate_journal_ops` | Collapse duplicate operation IDs keeping canonical status and attempt metadata. | 按操作 ID 去重并保留权威确认状态与重试统计。 |
| `simulate_retry_replay` | Replay operations through an idempotency store verifying zero duplicate applies. | 通过幂等存储模拟重放并校验零重复写入。 |

## CLI Usage / 命令行用法

```bash
python -m src.remote_sync_retry --list-tools
python -m src.remote_sync_retry --tool plan_replay_checkpoint --args '{"ops": [{"seq": 1, "op_id": "a", "acked": true}, {"seq": 2, "op_id": "b", "acked": false, "attempts": 1}]}'
```

## Testing / 测试

```bash
python -m pytest -q
```
