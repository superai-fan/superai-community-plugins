# Multi-Channel Delivery SLA & Fallback Map / 多渠道通知送达 SLA 与降级链路规划器

`superai-notif-channel-sla` is a pure Python 3.12 stdlib MCP plugin that analyzes multi-channel notification fallback chains (email, chat, push, SMS-abstract) for composite delivery probability, worst-case tail latency, unit cost, and failover loop bugs.

`superai-notif-channel-sla` 是一个纯 Python 3.12 标准库、零外部依赖的 MCP 插件，用于评估多渠道通知降级链路的组合送达率、尾部延迟、成本与循环故障转移风险。

## MCP Tools / 工具列表

| Tool | Description |
| --- | --- |
| `evaluate_fallback_chain` | Computes composite delivery probability, expected latency, worst-case latency, and expected cost. |
| `detect_failover_loops` | Validates a routing table of channels for circular fallback chains and dead-end references. |
| `recommend_channel_order` | Scores permutations of available channels to meet target SLA reliability within latency/cost bounds. |
| `render_fallback_map_md` | Renders a Markdown summary diagram and SLA table for notification failover chains. |

## CLI Usage / 命令行用法

```bash
python -m src.notif_channel_sla --list-tools
python -m src.notif_channel_sla --tool evaluate_fallback_chain --args '{"chain":[{"name":"push","success_rate":0.95,"p95_seconds":5,"cost_usd":0.001},{"name":"email","success_rate":0.99,"p95_seconds":20,"cost_usd":0.002}]}'
```

## Zero-Trust Guarantee / 零信任声明

- 100% Python 3.12 standard library (`itertools`, `json`, `argparse`, `sys`, `typing`).
- Zero network calls, zero file writes, zero external dependencies.
