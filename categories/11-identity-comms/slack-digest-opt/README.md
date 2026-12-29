# Chat Digest Noise Optimizer / 团队频道通知降噪与摘要优化器

Offline team chat-channel notification digest and noise-budget optimizer built with pure Python 3.12 stdlib (zero network calls).

纯 Python 3.12 标准库实现的离线团队聊天频道通知降噪与摘要优化工具，零网络调用。

## Features / 核心特性

- **Channel noise profiling / 频道噪声画像**: Breaks down message volume by bot/source, severity, quiet-hour arrivals, and burst concentration.
- **Digest batching optimizer / 摘要分批优化**: Recommends per-source policy (`realtime`, `thread_rollup`, `hourly_digest`, `daily_digest`) under a strict daily interruption budget.
- **Thread-rollup savings / 折叠节省测算**: Quantifies ping reduction from grouping repeated event keys into threaded updates.
- **Alert fatigue scoring / 疲劳度评分**: Scores channel interruption fatigue (0-100) based on ping rate, night alerts, and low-signal ratio.
- **Markdown optimization report / 报告导出**: Exports clean per-channel noise reduction plans in Markdown.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `analyze_channel_noise` | Profile bot share, severity mix, quiet-hour pings, and noisy sources. | 分析机器人占比、级别分布、静默时段打扰与高噪源。 |
| `optimize_digest_batching` | Assign delivery modes per source to fit a daily ping budget. | 在每日打扰预算内为各通知源分配最佳投递模式。 |
| `estimate_rollup_savings` | Quantify interruption savings from grouping events into threads. | 计算按主题线程折叠后可减少的通知次数。 |
| `score_alert_fatigue` | Compute a 0-100 channel alert fatigue score and risk band. | 计算频道告警疲劳指数（0-100）与风险等级。 |
| `render_noise_markdown` | Export a Markdown noise-budget and digest optimization report. | 导出 Markdown 格式降噪预算与摘要优化报告。 |

## CLI Usage / 命令行用法

```text
python src/slack_digest_opt.py --list-tools
python src/slack_digest_opt.py --tool analyze_channel_noise --args '{"events":[{"source":"ci-bot","severity":"info","hour_local":10,"group_key":"build"}]}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

res = handle_tool(
    "analyze_channel_noise",
    {"events": [{"source": "ci-bot", "severity": "info", "hour_local": 2, "group_key": "build"}]},
)
print(res["ok"], res["result"]["quiet_hour_pings"])
```

## License / 开源协议

MIT License - Copyright (c) 2026 SuperAI Open-Source Community.
