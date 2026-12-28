# On-Call Handoff Skill Kit / 值班交接技能包

Pure-Python 3.12 stdlib SRE shift-handoff validator, risk-level scorer, noisy-monitor triager, and Markdown brief generator.
纯 Python 3.12 标准库实现的 SRE 值班交接校验、风险等级评估、噪声监控分诊与交接简报技能包。

- Homepage: <https://superai.fan/plugins/oncall-handoff-kit>
- License: MIT

## Features / 核心功能

- **Ownership Completeness Audit**: Verifies outgoing/incoming handles, shift window, owners, and next steps across active alerts, degraded components, rollouts, and follow-ups.
  **责任归属审计**：校验交接双方、班次窗口及全部活跃事项的责任人与下一步动作。
- **Shift Risk Scoring**: Calculates 0-100 risk score and posture (`green`/`yellow`/`orange`/`red`) with escalation guidance.
  **值班风险评分**：综合告警级别、降级组件与待推进发布输出四级风险态势。
- **Noisy Monitor Triage**: Identifies high-volume/low-actionability alerts and prioritizes tuning, runbook linkage, or silencing tickets.
  **噪声监控治理**：识别高频无效告警并给出调优或工单建议。
- **Readiness Checklists**: Tailors shift-transition checks to current risk level and active conditions.
  **交接就绪清单**：根据当前风险态势生成针对性确认清单。
- **Markdown Handoff Brief**: Produces a clean, rotation-ready Markdown summary document.
  **交接简报导出**：生成规范 Markdown 轮值交接报告。

## Tools (MCP / DSH / SuperAI)

| Tool | Description |
| --- | --- |
| `validate_handoff` | Validate shift metadata and ownership completeness across all items. |
| `compute_shift_risk` | Compute shift risk score and posture (`green`/`yellow`/`orange`/`red`). |
| `triage_noisy_monitors` | Prioritize noisy/flapping monitors for tuning or ticketing. |
| `build_readiness_checklist` | Generate a risk-appropriate shift-transition checklist. |
| `render_handoff_brief` | Render a complete Markdown SRE shift-handoff brief. |

## CLI Usage / 命令行用法

```bash
python -m src.oncall_handoff_kit --list-tools
python -m src.oncall_handoff_kit --tool compute_shift_risk --args '{"shift": {"active_alerts": [{"name": "API latency", "severity": "SEV1", "owner": "@sre"}]}}'
```

## Python API Example / Python 调用示例

```python
from src.oncall_handoff_kit import handle_tool

out = handle_tool(
    "triage_noisy_monitors",
    {"monitors": [{"name": "CPU-Spike-Dev", "fires_count": 22, "actionable": False}]},
)
print(out["ok"], out["result"]["candidates"][0]["recommendation"])
```

## License / 开源协议

MIT License — Copyright (c) 2026 SuperAI Open-Source Community.
