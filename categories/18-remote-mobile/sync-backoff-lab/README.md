# sync-backoff-lab

**Mobile Background-Sync Battery & Backoff** / **移动端后台同步电量与退避窗口模拟器**

Pure Python 3.12 stdlib plugin (`superai-sync-backoff-lab`, category `远程与移动端`, mode `hybrid`) for simulating mobile background sync wake-ups, batch coalescing, cellular radio-tail battery drain, and exponential backoff jitter envelopes.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `simulate_sync_battery` | Simulate sync wake-ups, coalescing, retries, radio-on seconds, and battery % drain. | 仿真同步唤醒、批量合并、重试退避、射频激活时长与电量消耗百分比。 |
| `compare_backoff_policies` | Compare jitter policies (none/full/equal/decorrelated) for peak spread and energy cost. | 对比四种退避抖动策略在惊群峰值分散度与能耗上的权衡。 |
| `compute_backoff_schedule` | Generate a deterministic per-attempt delay table and cumulative wait envelope. | 生成确定性的逐次重试延迟表与累计等待区间。 |
| `estimate_radio_tail_budget` | Estimate daily mAh and battery % saved by coalescing periodic sync timers. | 估算批量合并同步定时器所节省的每日 mAh 与电量占比。 |

## CLI Usage / 命令行用法

```bash
python -m src.sync_backoff_lab --list-tools
python -m src.sync_backoff_lab --tool compute_backoff_schedule --args '{"attempts": 5, "base_s": 2, "cap_s": 60, "jitter_mode": "full", "seed": 7}'
python -m src.sync_backoff_lab --tool estimate_radio_tail_budget --args '{"unbatched_wakes_per_day": 96, "coalesce_factor": 4}'
```

## Testing / 测试

```bash
python -m pytest -q
```
