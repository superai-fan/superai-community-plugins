# Cron Job Orchestrator (`cron-job-orchestr`)

[SuperAI Plugin Directory](https://superai.fan) · [GitHub](https://github.com/superai-fan)

## Overview / 简介

**EN:** Pure Python 3.12 standard-library declarative job scheduler featuring 5-field cron matching, dependency-tag topological ordering, cycle detection, deterministic exponential backoff with jitter, and an auditable run ledger. Zero external dependencies and zero network calls.

**中文：** 纯 Python 3.12 标准库声明式定时任务编排器，支持五字段 Cron 表达式匹配、基于依赖标签的拓扑排序、环检测、确定性指数退避与抖动计算，以及可审计运行台账。零外部依赖、零网络调用。

## Features / 核心特性

- 5-field cron parser & matcher (`*`, exact values, ranges `a-b`, steps `*/n`, lists `a,b,c`)
- Dependency-tag resolution (`tags` + `depends_on`) with cycle detection
- Deterministic exponential backoff & jitter calculation (`seed` supported)
- Run ledger tracking job status, attempts, durations, and retry recommendations
- 五字段 Cron 表达式解析与下次触发时间推算
- 基于标签的依赖解析与循环依赖检测
- 指数退避与随机抖动计算（支持种子复现）
- 任务运行台账记录与重试建议输出

## MCP / DSH / SuperAI Tools

| Tool | Description |
|------|-------------|
| `schedule_plan` | Validate jobs, match cron schedule, resolve dependency tags, and return ordered plan. |
| `compute_backoff` | Calculate exponential backoff delays and jitter ranges across attempts. |
| `record_run` | Append a job run event to the ledger and compute retry timing on failure. |
| `match_cron` | Check whether a cron expression matches a timestamp and list next run times. |

## CLI Usage / 命令行使用

```bash
python src/cron_job_orchestr.py --list-tools
python src/cron_job_orchestr.py --tool compute_backoff --args '{"attempts": 4, "base_seconds": 2.0, "cap_seconds": 30.0}'
```

## Python API Example

```python
from cron_job_orchestr import handle_tool

res = handle_tool("match_cron", {"expr": "*/15 * * * *", "timestamp": "2026-06-01T12:00:00+00:00", "count": 3})
print(res)
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
