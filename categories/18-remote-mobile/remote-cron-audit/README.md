# remote-cron-audit

**Distributed Cron Lock & Overlap Auditor** / **分布式定时任务锁租约与重叠执行审计器**

Pure Python 3.12 stdlib plugin (`superai-remote-cron-audit`, category `远程与移动端`, mode `local_bridge`) for auditing distributed cron lock TTLs, runtime overlaps, clock skew safety, and retry storms.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `audit_cron_locks` | Audit jobs for lock expiry before p99 completion, overlaps, missing idempotency, and SPOFs. | 审计任务锁在 P99 耗时前过期、周期重叠、非幂等及单节点风险。 |
| `simulate_lock_contention` | Simulate scheduled ticks to estimate overlap and lock-lost events. | 仿真多周期调度以估算重叠触发与丢锁事件次数。 |
| `recommend_lease_settings` | Compute recommended lock TTL, heartbeat interval, and grace window. | 根据耗时分位与时钟偏移推荐锁 TTL、心跳与宽限窗口。 |
| `render_cron_audit_report` | Output a Markdown audit and lease-tuning summary report. | 输出汇总审计结果与租约调优建议的 Markdown 报告。 |

## CLI Usage / 命令行用法

```bash
python -m src.remote_cron_audit --list-tools
python -m src.remote_cron_audit --tool recommend_lease_settings --args '{"p99_duration_s": 45, "clock_skew_s": 3}'
```

## Testing / 测试

```bash
python -m pytest -q
```
