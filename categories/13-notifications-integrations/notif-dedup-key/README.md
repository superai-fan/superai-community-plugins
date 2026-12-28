# Alert Fingerprinting & Grouping Key Tuner / 告警指纹键与聚合分组规则调优器

`superai-notif-dedup-key` is a pure Python 3.12 stdlib MCP plugin that evaluates candidate `group_by` label combinations over historical alert streams. It optimizes incident compression ratio while penalizing over-merging of alerts with distinct ground-truth faults.

`superai-notif-dedup-key` 是一个纯 Python 3.12 标准库、零外部依赖的 MCP 插件，用于离线评估历史告警流的候选聚合标签组合，兼顾降噪压缩比与防止误合并不同故障。

## MCP Tools / 工具列表

| Tool | Description |
| --- | --- |
| `compute_alert_fingerprints` | Computes deterministic SHA-256 fingerprints for alerts given a `group_by` key list. |
| `evaluate_grouping_key` | Scores a single `group_by` key on compression ratio, cluster purity, and over-merge count. |
| `recommend_best_group_by` | Ranks candidate `group_by` combinations (explicit or auto-generated subsets) by composite F-score. |
| `simulate_time_bucket_grouping` | Evaluates grouping combined with fixed time buckets to prevent stale-incident chaining. |

## CLI Usage / 命令行用法

```bash
python -m src.notif_dedup_key --list-tools
python -m src.notif_dedup_key --tool evaluate_grouping_key --args '{"alerts":[{"labels":{"service":"api","region":"us","pod":"a"},"fault_id":"f1"},{"labels":{"service":"api","region":"us","pod":"b"},"fault_id":"f1"}],"group_by":["service","region"]}'
```

## Zero-Trust Guarantee / 零信任声明

- 100% Python 3.12 standard library (`hashlib`, `itertools`, `json`, `argparse`, `sys`, `typing`).
- Zero network calls, zero file writes, zero external dependencies.
