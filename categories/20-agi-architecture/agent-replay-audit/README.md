# Agent Trajectory Trace & Loop Auditor / 智能体轨迹回放与死循环审计器

`superai-agent-replay-audit` is a pure-stdlib MCP plugin for auditing multi-step agent JSONL traces, catching tool-call loops and redundant retries, profiling latency bottlenecks, and quantifying wasted tokens.

本插件为纯 Python 3.12 标准库实现的智能体轨迹审计工具，用于解析 JSONL 运行日志，检测死循环与重复重试、定位时延瓶颈、统计浪费 Token 并输出轨迹对比摘要。

## Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `audit_trace` | Accepts trace step list or JSONL text and detects repeated identical calls, periodic A-B-A-B loops, error streaks, and wasted tokens. | 接收步骤列表或 JSONL 轨迹文本，检测连续重复调用、周期性震荡环路、连续报错与浪费 Token。 |
| `profile_latency` | Computes per-tool call count, total/mean/p95 latency, error rate, and identifies top bottleneck tools. | 按工具统计调用次数、总/均/P95 时延与错误率，定位主要耗时瓶颈。 |
| `build_replay_summary` | Produces a compact step-by-step replay timeline with anomaly annotations and actionable remediation tips. | 生成带异常标注与优化建议的紧凑逐步回放时间线。 |
| `diff_traces` | Compares baseline and candidate agent run traces on step count, token spend, latency, loops, and final outcome. | 对比基线与候选轨迹在步数、Token 消耗、时延、死循环数及最终状态上的差异。 |

## CLI Usage / 命令行用法

```bash
python -m src.agent_replay_audit --list-tools
python -m src.agent_replay_audit --tool audit_trace --args '{"steps":[{"step":1,"tool":"search","args":{"q":"hi"},"latency_ms":120,"tokens":80,"status":"ok"}]}'
```

## License / 许可证

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
