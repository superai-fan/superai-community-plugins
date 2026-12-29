# sync-cursor-audit

**Pagination Cursor & Delta-Sync Token Auditor / 增量同步游标与分页一致性审计器**

Pure Python 3.12 stdlib plugin that audits opaque cursor pagination transcripts and delta-sync tokens. Detects duplicate record IDs, sequence gaps, sort-order inversions, repeating cursor loops, `has_more` invariant mismatches, expired cursor TTLs, and evaluates backfill restart safety.

纯 Python 3.12 标准库插件：审计不透明游标分页记录与增量同步令牌，检测跨页重复 ID、序号缺口、排序反转、游标循环、`has_more` 状态违约、游标 TTL 过期，并评估回溯续传安全性。

## Tools / 工具清单

| Tool | Description (EN / ZH) |
| --- | --- |
| `audit_pagination_pages` | Inspect page sequences for duplicates, cursor loops, ordering inversions, empty non-final pages, and `has_more` bugs. / 审计分页序列中的重复记录、游标循环、排序反转、非末页空页与 `has_more` 异常。 |
| `inspect_cursor_token` | Safely encode or decode URL-safe base64 JSON cursor tokens and check version/TTL/expiry fields. / 安全编码或解码 URL-safe Base64 JSON 游标令牌并校验版本与过期状态。 |
| `check_backfill_safety` | Compare expected sequence ranges or checkpoints against synced watermarks to flag gaps and restart safety. / 对照预期序列或检查点校验已同步水位线，识别缺口与断点续传风险。 |
| `compute_pagination_metrics` | Calculate page fill ratio, duplicate waste rate, total bytes overhead, and optimal page-size suggestion. / 计算分页填充率、重复浪费率、载荷开销占比与推荐页大小。 |

## CLI Usage / 命令行用法

```bash
python -m src.sync_cursor_audit --list-tools

python -m src.sync_cursor_audit --tool inspect_cursor_token --args '{"action":"encode","claims":{"v":1,"last_id":120,"ts":1700000000,"exp":1700003600}}'
```

## Testing / 测试

```bash
python -m pytest -q
```
