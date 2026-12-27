# DLQ Failure Triage & Replay Planner / 死信队列归类与安全重放规划器

Pure-Python 3.12 stdlib dead-letter queue error clusterer, poison-pill classifier, age-distribution analyzer, and selective replay batch planner.
纯 Python 3.12 标准库死信队列错误聚类、毒丸消息分类、滞留分布分析与安全重放批次规划插件。

- Homepage: <https://superai.fan/plugins/deadletter-triage>
- License: MIT

## Features / 核心功能

- **Signature-Based Failure Clustering**: Normalizes UUIDs, timestamps, hex strings, and numeric IDs to group noisy DLQ errors into crisp root-cause clusters.
  **指纹聚类分析**：归一化 UUID、时间戳、十六进制 ID 与数字以归拢同类故障。
- **Transient vs Poison-Pill Classification**: Separates retryable transient errors (timeouts, 429/5xx) from deterministic poison-pill payloads (schema/parse/4xx).
  **瞬态与毒丸区分**：自动区分可重放瞬态故障与需人工修复的毒丸消息。
- **Age & Queue Distribution**: Computes lag buckets (`<15m`, `15m-1h`, `1h-24h`, `>24h`), median/p95 age, and queue volumes.
  **滞留分布统计**：输出年龄分桶、中位与 P95 滞留时长及源队列计数。
- **Selective Replay Batches**: Packs only safe transient messages into ordered replay batches while quarantining poison pills.
  **选择性安全重放**：仅将瞬态消息打包为有序重放批次并隔离毒丸载荷。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `cluster_failures` | Normalize error text and group DLQ messages by failure signature. |
| `classify_messages` | Classify messages as `transient`, `poison_pill`, or `unknown`. |
| `compute_age_distribution` | Compute age buckets, median/p95 age, and per-queue counts. |
| `plan_replay_batches` | Emit ordered replay batches for transient items and quarantine poison pills. |
| `emit_triage_report` | Generate a complete DLQ triage report with remediation guidance. |

## CLI Usage / 命令行用法

```bash
python -m src.deadletter_triage --list-tools
python -m src.deadletter_triage --tool cluster_failures --args '{"messages": [{"id": "m1", "error": "timeout after 30s on order 123"}, {"id": "m2", "error": "timeout after 30s on order 456"}]}'
```

## Python API Example / Python 调用示例

```python
from src.deadletter_triage import handle_tool

msgs = [
    {"id": "m1", "error": "HTTP 503 upstream timeout", "status_code": 503, "age_min": 20},
    {"id": "m2", "error": "JSONDecodeError: invalid payload", "status_code": 400, "age_min": 90},
]
out = handle_tool("plan_replay_batches", {"messages": msgs, "batch_size": 10})
print(out["ok"], out["result"]["replayable_count"], out["result"]["quarantined_count"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
