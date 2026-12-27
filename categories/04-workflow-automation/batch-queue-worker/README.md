# Batch Queue Worker (`batch-queue-worker`)

[SuperAI Plugin Directory](https://superai.fan) · [GitHub](https://github.com/superai-fan)

## Overview / 简介

**EN:** Pure Python 3.12 standard-library priority task queue with a token-bucket rate limiter, idempotency-key deduplication, resumable JSON checkpointing, and batch performance metrics.

**中文：** 纯 Python 3.12 标准库批量优先级任务队列，内置令牌桶限流器、幂等键去重、JSON 检查点续跑与批处理指标统计。

## Features / 核心特性

- Min-heap priority scheduling with stable FIFO tie-breaking
- Token-bucket rate limiter supporting virtual timestamps for deterministic replay
- Idempotency-key deduplication preventing duplicate processing across checkpoints
- Resumable checkpoint snapshot containing processed items, deferred tasks, and seen keys
- Batch metrics reporting processed, deduped, rate-limited, failed, and pending counts
- 稳定优先级调度、令牌桶限流、幂等去重与检查点恢复

## MCP / DSH / SuperAI Tools

| Tool | Description |
|------|-------------|
| `process_batch` | Enqueue tasks by priority, deduplicate, apply token-bucket limits, execute, and emit checkpoint + metrics. |
| `check_rate_limit` | Evaluate a token-bucket state against a requested token cost and return updated bucket state. |
| `resume_checkpoint` | Resume processing remaining pending tasks from a prior checkpoint snapshot. |

## CLI Usage / 命令行使用

```bash
python src/batch_queue_worker.py --list-tools
python src/batch_queue_worker.py --tool check_rate_limit --args '{"capacity": 5, "refill_per_sec": 2, "cost": 3}'
```

## Python API Example

```python
from batch_queue_worker import handle_tool

res = handle_tool("process_batch", {"tasks": [{"id": "t1", "priority": 1, "idempotency_key": "k1"}]})
print(res["result"]["metrics"])
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
