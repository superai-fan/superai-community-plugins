---
name: oncall-handoff-kit
description: SRE shift-handoff and incident-readiness skill for structuring active alerts, degraded components, pending rollouts, noisy monitors, and follow-ups; validating ownership completeness; and computing shift risk levels. / SRE 值班交接与应急就绪技能包，支持活跃告警、降级组件、发布窗口、噪声监控与交接检查单生成。
---

# On-Call Handoff Skill Kit / 值班交接技能包

Use this skill at every SRE rotation change to hand off operational context cleanly without losing active incidents, risky rollouts, or follow-up ownership.
在每次 SRE 轮值交接时使用本技能，确保活跃事故、降级组件、进行中发布与跟进项清晰交接、无遗漏。

## Handoff Principles / 交接原则

1. **Zero Unowned Work / 事项必有归属**: Every active alert, degraded component, pending rollout, and follow-up must carry a named owner and clear next step.
2. **Explicit Risk Posture / 显式风险分级**: Compute a shift risk posture (`green`, `yellow`, `orange`, `red`) so the incoming engineer immediately knows whether live triage or quiet monitoring is expected.
3. **Fight Alert Fatigue / 持续治理噪声**: Log noisy/flapping monitors with page counts and actionability so teams tune thresholds instead of normalizing ignored pages.
4. **Two-Way Confirmation / 双向确认**: Record both outgoing and incoming on-call handles plus shift timestamps in UTC.

## Recommended Workflow / 推荐工作流

1. **Validate Ownership (`validate_handoff`)**: Confirm outgoing/incoming handles, shift window, owners on every alert/rollout/follow-up, and next-step descriptions.
2. **Compute Shift Risk (`compute_shift_risk`)**: Score shift risk (0-100, `green`/`yellow`/`orange`/`red`) from active alerts, degraded services, pending rollouts, noise load, and unowned items.
3. **Triage Noisy Monitors (`triage_noisy_monitors`)**: Rank high-volume or unactionable monitors into `tune_or_remove`, `add_runbook`, or `monitor` actions.
4. **Build Readiness Checklist (`build_readiness_checklist`)**: Generate transition checks scaled to the shift risk posture and active conditions.
5. **Render Brief (`render_handoff_brief`)**: Emit a crisp Markdown SRE shift-handoff report ready for rotation channels.

## Risk Posture Levels / 值班风险等级

| Level | Score | Meaning |
| --- | --- | --- |
| `green` | 0-24 | Steady state; routine monitoring and noise hygiene. |
| `yellow` | 25-49 | Elevated watch; pending rollouts or minor alerts need tracking. |
| `orange` | 50-74 | Active degradation or risky rollout window; live bridge recommended. |
| `red` | 75-100 | Active major incident posture; synchronous voice handoff required. |

## Example / 示例

```python
from src.oncall_handoff_kit import handle_tool

brief = handle_tool(
    "render_handoff_brief",
    {
        "shift": {
            "team": "payments-sre",
            "outgoing": "@alice",
            "incoming": "@bob",
            "window": "2026-12-20T00:00Z..2026-12-20T12:00Z",
            "active_alerts": [{"name": "Checkout 5xx elevated", "severity": "SEV2", "owner": "@alice", "next_step": "Watch canary rollback"}],
            "pending_rollouts": [],
            "noisy_monitors": [{"name": "DiskWarn-Batch", "fires_count": 14, "actionable": False, "owner": "@infra"}],
        }
    },
)
print(brief["result"]["risk"]["risk_level"])
```

## Anti-Patterns to Avoid / 应避免的反模式

- Handing off active `SEV0`/`SEV1` incidents asynchronously with no live briefing.
- Listing alerts without stating what has already been tried and the next trigger.
- Letting flapping unactionable monitors persist across multiple rotations without tickets.
