# mobile-push-dedup

**Cross-Device Push Collapse & Dedup Sim** / **多设备推送折叠键与重复提醒抑制模拟器**

Pure Python 3.12 stdlib plugin (`superai-mobile-push-dedup`, category `远程与移动端`, mode `cloud_mcp`) for simulating cross-device push fan-out, collapse-key replacement, already-read suppression, and active-device priority targeting.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `simulate_push_fanout` | Simulate notification delivery across user devices with collapse, read, and DND rules. | 仿真多设备推送投递并统计折叠替换、已读抑制与免打扰延迟。 |
| `audit_collapse_keys` | Audit notification templates for missing, generic, or unbounded collapse keys. | 审计通知模板的折叠键缺失、过宽合并与 TTL 超限问题。 |
| `rank_active_devices` | Rank a user's devices by foreground state, recency, and DND status. | 按前台状态、最近活跃时间与免打扰状态排序目标设备。 |
| `compute_fanout_savings` | Quantify push call savings comparing naive broadcast vs deduped active-device routing. | 对比全端广播与去重路由策略的推送量节省比例。 |

## CLI Usage / 命令行用法

```bash
python -m src.mobile_push_dedup --list-tools
python -m src.mobile_push_dedup --tool rank_active_devices --args '{"devices": [{"device_id": "phone", "foreground": true, "last_seen_min_ago": 1}, {"device_id": "tablet", "last_seen_min_ago": 90}]}'
```

## Testing / 测试

```bash
python -m pytest -q
```
