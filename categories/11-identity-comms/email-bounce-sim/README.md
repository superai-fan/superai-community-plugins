# Email Bounce Lifecycle Simulator / 邮件退信抑制生命周期模拟器

Offline email suppression-list lifecycle simulator implemented in pure Python 3.12 stdlib (zero network calls).

纯 Python 3.12 标准库实现的离线邮件退信抑制名单生命周期模拟器，零网络调用。

## Features / 核心特性

- **Deterministic state machine / 确定性状态机**: Models transitions across `active`, `retry_wait`, `soft_suppressed`, `hard_suppressed`, `complaint_blocked`, and `purged` states.
- **Retry and cooldown policy / 重试与冷却策略**: Evaluates configurable soft-bounce thresholds, exponential backoff intervals, and retention TTL purges.
- **Complaint spike auditing / 投诉尖峰审计**: Computes rolling complaint and hard-bounce rates by domain and flags circuit-breaker breaches.
- **Safe reactivation gates / 安全重激活门禁**: Enforces eligibility rules before releasing previously suppressed addresses.
- **Markdown health report / 健康报告导出**: Summarizes suppression cohorts and risk alerts in Markdown.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `simulate_bounce_lifecycle` | Replay bounce, complaint, and delivery events through the suppression state machine. | 回放退信、投诉与送达事件并输出抑制状态转换。 |
| `evaluate_reactivation_gate` | Gate suppressed addresses for safe reactivation based on reason, cooldown, and evidence. | 依据原因、冷却期与验证证据评估是否可重新激活。 |
| `audit_complaint_spike` | Detect complaint-rate and hard-bounce spikes across sender domains or campaigns. | 检测各域名或活动的投诉率与硬退信尖峰。 |
| `classify_suppression_cohorts` | Group suppression records by state, age bucket, reason, and domain. | 按状态、账龄分桶、原因与域名聚合抑制分群。 |
| `render_suppression_report_markdown` | Render a concise Markdown suppression-list lifecycle report. | 生成简洁的 Markdown 抑制名单生命周期报告。 |

## CLI Usage / 命令行用法

```text
python src/email_bounce_sim.py --list-tools
python src/email_bounce_sim.py --tool simulate_bounce_lifecycle --args '{"events":[{"address":"user1@example.com","type":"soft_bounce","day":1}]}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

result = handle_tool(
    "simulate_bounce_lifecycle",
    {
        "events": [
            {"address": "user1@example.com", "type": "soft_bounce", "day": 1},
            {"address": "user1@example.com", "type": "delivered", "day": 3},
        ]
    },
)
print(result["ok"], result["result"]["state_counts"])
```

## License / 开源协议

MIT License - Copyright (c) 2026 SuperAI Open-Source Community.
