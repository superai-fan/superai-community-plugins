---
name: incident-sim-skill
description: Tabletop incident game-day and war-room drill skill: build timed scenario scripts with escalating twists, evaluate comms/escalation/triage speed, track decision logs, and emit debrief scorecards. / 桌面事故推演与作战室演练技能包。
---

# Tabletop Incident Drill Skill / 桌面事故演练技能包

Use this skill to facilitate safe, high-signal **tabletop war-room drills** that train Incident Commanders (ICs), comms leads, and responders without injecting real production risk.
在组织无风险的**桌面事故推演与作战室演练（Tabletop Exercise）**时使用本技能。

## War-Room Roles / 作战室关键角色

- **Incident Commander (IC)**: Coordinates decisions, tracks timeboxes, and keeps hypotheses crisp.
- **Communications Lead**: Owns internal/executive/external status updates on cadence.
- **Scribe**: Captures every timestamped decision, owner, and rationale in the decision log.

## Recommended Workflow / 推荐工作流

1. **Build Scenario (`build_tabletop_scenario`)**: Select an archetype (`db_failover`, `traffic_surge`, `auth_outage`, `bad_config_rollout`, `third_party_timeout`) with timed twists.
2. **Inject Twists (`inject_twist`)**: Insert dynamic escalations mid-drill to test adaptability and composure.
3. **Track Decision Log (`track_decision_log`)**: Audit decisions for owners, timestamps, and rationales so post-drill reviews are evidence-based.
4. **Score Drill (`score_warroom_drill`)**: Evaluate comms, escalation, triage speed, role coverage, and decision-log hygiene (0-100, Grade `A`-`D`).
5. **Render Debrief Scorecard (`render_debrief_scorecard`)**: Export a clean Markdown debrief report with timeline, decisions, scores, and action items.

## Example / 示例

```python
from src.incident_sim_skill import handle_tool

sc = handle_tool("build_tabletop_scenario", {"archetype": "db_failover", "severity": "SEV1"})
print(sc["result"]["twist_count"], sc["result"]["twists"][0]["minute"])
```
