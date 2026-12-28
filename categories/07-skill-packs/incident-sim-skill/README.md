# Tabletop Incident Drill Skill / 桌面事故演练技能包

Pure-Python 3.12 stdlib tabletop incident game-day and war-room drill facilitator with timed twists, decision-log tracking, speed scoring, and debrief scorecards.
纯 Python 3.12 标准库实现的桌面事故推演与作战室演练技能包。

- Homepage: <https://superai.fan/plugins/incident-sim-skill>
- License: MIT

## Features / 核心功能

- **Timed Scenario Builder**: Five realistic archetypes (`db_failover`, `traffic_surge`, `auth_outage`, `bad_config_rollout`, `third_party_timeout`) with escalating twists.
  **定时剧本生成**：内置五类常见故障推演剧本与阶梯式突发情节。
- **Dynamic Twist Injection**: Inserts mid-drill surprises while preserving chronological order.
  **动态情节注入**：支持演练中灵活追加突发升级事件。
- **Decision-Log Auditor**: Verifies timestamped decisions carry named owners and clear rationales.
  **决策日志审计**：检查关键决策是否记录责任人与依据。
- **War-Room Speed Scoring**: Grades comms, escalation, triage latency, role clarity, and decision quality (`A`-`D`).
  **响应速度评分**：量化沟通、升级、分诊与角色协作表现。
- **Debrief Scorecard Export**: Generates a shareable Markdown tabletop debrief report.
  **复盘评分卡导出**：输出规范 Markdown 演练总结。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `build_tabletop_scenario` | Generate a timed tabletop scenario script with escalating twists. |
| `inject_twist` | Insert a dynamic twist into an existing drill scenario timeline. |
| `track_decision_log` | Validate and summarize war-room decision log entries. |
| `score_warroom_drill` | Score team response speed, role coverage, and decision hygiene. |
| `render_debrief_scorecard` | Render a Markdown tabletop debrief scorecard. |

## CLI Usage / 命令行用法

```bash
python -m src.incident_sim_skill --list-tools
python -m src.incident_sim_skill --tool build_tabletop_scenario --args '{"archetype": "auth_outage", "severity": "SEV0"}'
```

## Python API Example / Python 调用示例

```python
from src.incident_sim_skill import handle_tool

out = handle_tool("score_warroom_drill", {"triage_minutes": 4, "escalation_minutes": 6, "first_comms_minutes": 10, "roles_filled": ["ic", "comms", "scribe"]})
print(out["ok"], out["result"]["verdict"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
