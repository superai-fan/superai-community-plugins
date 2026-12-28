# Notification Fanout Estimator / 大规模通知扇出容量估算器

Offline high-volume notification fanout capacity estimator built with pure Python 3.12 stdlib (zero network calls).

纯 Python 3.12 标准库实现的离线大规模通知扇出容量估算与工作池规划工具，零网络调用。

## Features / 核心特性

- **Tiered fanout capacity / 分层扇出估算**: Combines subscriber tiers, retry overhead, worker throughput, and provider rate limits to predict exact drain time and SLA pass/fail.
- **Batch chunk planning / 批处理分块规划**: Splits large fanout jobs into ordered priority waves honoring payload byte caps and chunk sizes.
- **Retry overhead modeling / 重试开销建模**: Calculates expected extra attempts and peak queue depth across geometric retry rounds.
- **Worker config comparison / 配置横向对比**: Compares candidate worker counts and rate limits against target delivery SLA windows.
- **Markdown capacity report / 容量报告导出**: Renders executive-ready fanout sizing summaries in Markdown.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `estimate_fanout_capacity` | Estimate total deliveries, drain duration, bottleneck, and worker count. | 估算总投递量、排空耗时、瓶颈与所需并发数。 |
| `plan_batch_chunks` | Partition subscriber tiers into priority-ordered chunks within byte caps. | 按优先级与字节上限将订阅分层拆分为批次。 |
| `model_retry_overhead` | Compute extra retry traffic and peak amplification across rounds. | 计算多轮重试的额外流量与峰值放大倍数。 |
| `compare_worker_configs` | Compare candidate worker counts and provider rate limits against SLA. | 对比不同并发数与供应商限速方案的 SLA 达标率。 |
| `render_fanout_markdown` | Export a concise Markdown fanout capacity and batching plan. | 输出简洁的 Markdown 扇出容量与分批计划。 |

## CLI Usage / 命令行用法

```text
python src/notify_fanout_est.py --list-tools
python src/notify_fanout_est.py --tool estimate_fanout_capacity --args '{"tiers":[{"name":"vip","subscribers":5000},{"name":"std","subscribers":45000}],"workers":8,"msgs_per_worker_sec":50}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

res = handle_tool(
    "estimate_fanout_capacity",
    {"tiers": [{"name": "vip", "subscribers": 5000}, {"name": "std", "subscribers": 45000}], "workers": 8},
)
print(res["ok"], res["result"]["drain_seconds"])
```

## License / 开源协议

MIT License - Copyright (c) 2026 SuperAI Open-Source Community.
