# Clock Skew, Timezone & DST Sync Auditor (`win-cron-drift`)

跨系统时钟漂移与时区一致审计器 — pure Python 3.12 stdlib MCP plugin for diagnosing host/WSL clock skew, timezone drift, and DST transitions.

## Overview / 简介

`win-cron-drift` compares host and WSL timestamp snapshots offline with zero system clock calls. It detects UTC skew after sleep/hibernate, timezone offset mismatches, DST boundary discrepancies, and risks to JWT/TLS/HMAC validity windows, and estimates linear drift rates across paired samples.

本插件纯离线运行（零系统时钟修改、零网络请求），对比宿主机与 WSL 的时间快照，检测休眠唤醒后的 UTC 时钟漂移、时区偏移不一致、夏令时边界差异以及 JWT/TLS/HMAC 有效期风险，并计算多点采样下的线性漂移速率。

## MCP Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `compare_clock_snapshots` | Compare host and WSL UTC timestamps and timezone offsets to report skew and auth/cert risks. | 对比宿主机与 WSL 的 UTC 时间戳与时区偏移，报告漂移量与认证/证书风险。 |
| `estimate_drift_rate` | Estimate seconds-per-hour clock drift rate across a series of paired host/WSL snapshots. | 基于成对时间快照序列估算每小时时钟漂移速率（秒/小时）。 |
| `audit_validity_window` | Check whether observed clock skew jeopardizes JWT `nbf`/`exp`, HMAC replay windows, or TLS cert checks. | 评估当前时钟漂移是否会影响 JWT、HMAC 防重放窗口或 TLS 证书校验。 |
| `check_dst_consistency` | Compare local-time wall-clock offsets against expected standard/DST offsets across environments. | 对比各环境的本地挂钟偏移与预期标准/夏令时偏移是否一致。 |

## CLI Usage / 命令行用法

```bash
python -m src.win_cron_drift --list-tools

python -m src.win_cron_drift --tool compare_clock_snapshots --args '{"host_iso": "2026-12-26T10:00:00+00:00", "wsl_iso": "2026-12-26T10:00:45+00:00"}'

python -m src.win_cron_drift --tool estimate_drift_rate --args '{"samples": [{"host_epoch": 1000, "wsl_epoch": 1000}, {"host_epoch": 4600, "wsl_epoch": 4612}]}'

python -m src.win_cron_drift --tool audit_validity_window --args '{"skew_seconds": 35, "hmac_window_sec": 300, "jwt_leeway_sec": 10}'

python -m src.win_cron_drift --tool check_dst_consistency --args '{"snapshots": [{"env": "host", "local_iso": "2026-07-01T12:00:00+08:00", "expected_offset_min": 480}]}'
```
