# Email Cadence Cap Planner / 邮件发送频次与静默时段规划器

Offline notification and outreach frequency-cap planner written in pure Python 3.12 stdlib (zero network calls).

纯 Python 3.12 标准库实现的离线通知与外发邮件频次控制及免打扰时段规划工具，零网络调用。

## Features / 核心特性

- **Eligibility gating / 发送资格门禁**: Checks opt-out lists, suppression flags, daily/weekly caps, minimum cooldown spacing, and category exemptions.
- **Quiet-hour scheduling / 静默时段避让**: Shifts candidate send timestamps outside each recipient's local quiet hours into permitted delivery windows.
- **Fatigue scoring / 疲劳度审计**: Scores recipients by recent message density, burst count, and channel overlap to flag over-messaged accounts.
- **Optimal slot selection / 最佳窗口优选**: Evaluates candidate UTC hours against quiet-hour rules and historical open weights across cohorts.
- **Markdown report export / 报告导出**: Summarizes send decisions, deferrals, and fatigue risk tiers in Markdown.

## Tools / 工具列表

| Tool | Description (EN) | 说明 (ZH) |
| --- | --- | --- |
| `evaluate_send_eligibility` | Check a batch of candidate sends against caps, opt-outs, and quiet hours. | 批量校验候选发送是否满足上限、退订与静默规则。 |
| `plan_send_schedule` | Assign allowed UTC send slots while shifting deferred items past quiet hours. | 自动避开静默时段与冷却窗口规划发送时间。 |
| `audit_recipient_fatigue` | Compute fatigue scores and risk tiers from recent recipient send history. | 根据近期发送记录计算疲劳度评分与风险等级。 |
| `optimize_quiet_hours` | Score UTC send hours across a timezone-diverse recipient cohort. | 评估跨时区收件人群体的最优 UTC 发送小时。 |
| `render_cadence_markdown` | Export eligibility and fatigue audit summaries as Markdown. | 导出 Markdown 格式频次控制与疲劳审计报告。 |

## CLI Usage / 命令行用法

```text
python src/email_cadence_cap.py --list-tools
python src/email_cadence_cap.py --tool evaluate_send_eligibility --args '{"candidates":[{"recipient":"u1@example.com","hour_utc":10}],"history":[]}'
```

## Python API Example / Python 调用示例

```python
from src import handle_tool

result = handle_tool(
    "evaluate_send_eligibility",
    {
        "candidates": [{"recipient": "u1@example.com", "category": "digest", "hour_utc": 10}],
        "history": [],
    },
)
print(result["ok"], result["result"]["counts"])
```

## License / 开源协议

MIT License - Copyright (c) 2026 SuperAI Open-Source Community.
