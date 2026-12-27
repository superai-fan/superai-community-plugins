# Escalation Trigger Kit / 会话升级触发与分诊器

Pure-Python 3.12 stdlib escalation trigger scorer, P1-P4 priority router, and warm-handoff generator for support threads.
纯 Python 3.12 标准库客服与会话升级触发评估、P1-P4 优先级路由及热交接摘要插件。

- Homepage: <https://superai.fan/plugins/escalation-trig-kit>
- Community: <https://github.com/superai-fan>
- License: MIT

## Features / 核心功能

- **5-Category Trigger Scoring**: Evaluates urgency/outage, legal/regulatory, churn/refund, frustration, and repeat-issue signals across EN/ZH messages.
  **五类触发信号评分**：覆盖紧急故障、法务合规、流失退款、情绪挫败与重复报障。
- **P1–P4 Routing Engine**: Maps weighted trigger scores and account tier modifiers (`enterprise`, `pro`, `standard`) to target queues and response SLAs.
  **P1–P4 路由规则**：结合账号等级输出目标处理队列与响应时限。
- **Queue Batch Triage**: Scores and sorts multiple threads by escalation risk to prioritize limited specialist bandwidth.
  **队列批量分诊排序**：对多条会话按升级风险降序排列。
- **Warm-Handoff Notes**: Produces crisp Markdown or JSON handoff cards with matched triggers, customer ask, and suggested opening line.
  **热交接摘要生成**：输出含触发依据与安抚开场白的 Markdown 或 JSON 交接卡。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `score_escalation_triggers` | Score trigger categories and matched signals across a conversation thread. |
| `route_priority_tier` | Map escalation score and account tier to P1–P4 priority, queue, and SLA target. |
| `triage_thread_queue` | Score and rank a batch of support threads by escalation risk. |
| `build_warm_handoff_note` | Generate a structured warm-handoff note for a receiving specialist. |
| `render_escalation_digest` | Render a queue triage or handoff note as Markdown or JSON. |

## CLI Usage / 命令行用法

```bash
python -m src.escalation_trig_kit --list-tools
python -m src.escalation_trig_kit --tool route_priority_tier --args '{"messages": [{"role": "user", "content": "Production outage! We will escalate to legal if unresolved today."}], "account_tier": "enterprise"}'
```

## Python API Example / Python 调用示例

```python
from src.escalation_trig_kit import handle_tool

out = handle_tool(
    "build_warm_handoff_note",
    {
        "thread_id": "TKT-204",
        "messages": [{"role": "user", "content": "Third time asking! Please refund or connect a manager."}],
        "account_tier": "pro",
    },
)
print(out["ok"], out["result"]["priority_tier"], out["result"]["target_queue"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
