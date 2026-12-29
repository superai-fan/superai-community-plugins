# Event Fan-Out & Backpressure Simulator (`superai-webhook-fanout-sim`)

Pure Python 3.12 standard-library simulator for 1-to-N event fan-out reliability. Compares shared-queue vs isolated-lane delivery, triggers circuit shedding for slow subscribers, and measures partition tail-latency amplification.

基于 Python 3.12 纯标准库的事件扇出分发与背压模拟器，支持对比共享队列与隔离泳道、慢消费者熔断卸荷以及主题分区尾延迟放大分析。

## MCP Tools / 工具清单

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `simulate_fanout_queues` | Simulate 1-to-N subscriber fan-out in shared vs isolated queue topology | 仿真共享队列与隔离泳道模式下的一对多扇出排队表现 |
| `detect_slow_consumers` | Rank subscribers causing backlog buildup and head-of-line blocking risk | 识别造成积压与队头阻塞风险的慢消费者订阅端 |
| `model_circuit_shedding` | Simulate priority-aware load shedding when subscriber queues exceed thresholds | 仿真订阅端队列超限时的优先级熔断卸荷策略 |
| `estimate_tail_amplification` | Compute p95/p99 fan-out completion latency across parallel subscribers | 估算并行扇出场景下完成全部订阅投递的尾延迟放大倍数 |

## CLI Usage / 命令行用法

```bash
python -m src.webhook_fanout_sim --list-tools

python -m src.webhook_fanout_sim --tool estimate_tail_amplification --args '{"subscriber_count":10,"single_p95_ms":120,"single_p99_ms":300}'
```

## License

MIT — Copyright (c) 2026 SuperAI Open-Source Community
