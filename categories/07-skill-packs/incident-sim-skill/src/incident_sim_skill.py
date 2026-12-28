"""Pure-stdlib tabletop incident game-day and war-room drill toolkit."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-incident-sim-skill"

_ARCHETYPES: dict[str, dict[str, Any]] = {
    "db_failover": {
        "title": "Primary Database Failover Stall",
        "twists": [
            {"minute": 0, "event": "Write latency spikes and health probe alerts page primary on-call.", "expected": "Acknowledge alert, open incident channel, assign IC."},
            {"minute": 10, "event": "Replica promotion stalls due to replication lag.", "expected": "Decide between waiting vs degraded read-only mode; send stakeholder update."},
            {"minute": 20, "event": "Stale DNS cache routes 15% writes to old primary.", "expected": "Flush/verify connection pools and confirm fencing."},
            {"minute": 30, "event": "Executive asks for customer ETA and data-loss posture.", "expected": "Deliver concise business impact + next checkpoint ETA."},
        ],
    },
    "traffic_surge": {
        "title": "Sudden 5x Traffic Surge",
        "twists": [
            {"minute": 0, "event": "Edge 5xx alerts fire as inbound volume jumps 5x.", "expected": "Declare severity, establish IC/comms/scribe roles."},
            {"minute": 10, "event": "Autoscaling lags due to slow container image pulls.", "expected": "Enable load shedding or tighten rate limits."},
            {"minute": 20, "event": "Upstream partner retry storm amplifies load.", "expected": "Protect core paths with circuit breakers and inform partner."},
            {"minute": 30, "event": "Queue backlog remains elevated after peak subsides.", "expected": "Scale consumers safely and monitor recovery slope."},
        ],
    },
    "auth_outage": {
        "title": "Identity Provider Token Outage",
        "twists": [
            {"minute": 0, "event": "Users report login failures across web and mobile apps.", "expected": "Open SEV1/SEV0 bridge and verify scope of impact."},
            {"minute": 10, "event": "Token validation fails due to rotated signing key mismatch.", "expected": "Confirm key cache refresh without disabling auth checks."},
            {"minute": 20, "event": "Support ticket volume triples; exec requests status page post.", "expected": "Publish jargon-free external status update with workaround."},
            {"minute": 30, "event": "Session storm occurs once logins resume.", "expected": "Throttle login burst and verify error rate settles."},
        ],
    },
    "bad_config_rollout": {
        "title": "Faulty Global Config Rollout",
        "twists": [
            {"minute": 0, "event": "Checkout errors spike 3 minutes after config push.", "expected": "Correlate recent change timeline and freeze deployments."},
            {"minute": 10, "event": "Rollback pipeline fails on schema check mismatch.", "expected": "Execute manual pin-back or disable feature flag."},
            {"minute": 20, "event": "Secondary region still serves cached bad config.", "expected": "Purge config cache and confirm version parity."},
            {"minute": 30, "event": "Residual corrupted tasks sit in retry queue.", "expected": "Pause poison-pill retries and plan cleanup."},
        ],
    },
    "third_party_timeout": {
        "title": "Downstream Payment Vendor Slowdown",
        "twists": [
            {"minute": 0, "event": "p99 checkout latency jumps to 15 seconds.", "expected": "Isolate vendor dependency and assign IC."},
            {"minute": 10, "event": "Worker pool saturates waiting on hung sockets.", "expected": "Lower timeouts and trip circuit breaker."},
            {"minute": 20, "event": "Vendor status page lags behind real customer impact.", "expected": "Communicate transparently and offer fallback payment path."},
            {"minute": 30, "event": "Vendor recovers abruptly causing delayed duplicate callbacks.", "expected": "Verify idempotency guards before full traffic restore."},
        ],
    },
}

_REQUIRED_ROLES = ("ic", "comms", "scribe")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "build_tabletop_scenario",
        "description": "Generate a timed tabletop war-room drill script with escalating twists.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "archetype": {"type": "string", "enum": list(_ARCHETYPES.keys())},
                "severity": {"type": "string", "enum": ["SEV0", "SEV1", "SEV2"]},
                "facilitator": {"type": "string"},
            },
            "required": ["archetype"],
        },
    },
    {
        "name": "inject_twist",
        "description": "Insert a dynamic scenario twist into an existing drill timeline.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "scenario": {"type": "object"},
                "minute": {"type": "integer"},
                "event": {"type": "string"},
                "expected": {"type": "string"},
            },
            "required": ["scenario", "minute", "event"],
        },
    },
    {
        "name": "track_decision_log",
        "description": "Validate and summarize war-room decision log entries.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "decisions": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["decisions"],
        },
    },
    {
        "name": "score_warroom_drill",
        "description": "Score war-room triage, escalation, comms speed, roles, and decision quality.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "triage_minutes": {"type": "number"},
                "escalation_minutes": {"type": "number"},
                "first_comms_minutes": {"type": "number"},
                "roles_filled": {"type": "array", "items": {"type": "string"}},
                "decisions": {"type": "array", "items": {"type": "object"}},
            },
        },
    },
    {
        "name": "render_debrief_scorecard",
        "description": "Render a clean Markdown tabletop drill debrief scorecard.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "scenario": {"type": "object"},
                "performance": {"type": "object"},
                "follow_ups": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["scenario", "performance"],
        },
    },
]


def build_tabletop_scenario(
    archetype: str,
    severity: str = "SEV1",
    facilitator: str = "@sre-facilitator",
) -> dict[str, Any]:
    """Generate a timed tabletop scenario script with twists."""
    key = archetype.strip().lower()
    if key not in _ARCHETYPES:
        raise ValueError(f"archetype must be one of {list(_ARCHETYPES.keys())}")
    sev = severity.upper().strip()
    if sev not in ("SEV0", "SEV1", "SEV2"):
        raise ValueError("severity must be SEV0, SEV1, or SEV2")
    spec = _ARCHETYPES[key]
    twists = [dict(t) for t in spec["twists"]]
    return {
        "archetype": key,
        "title": spec["title"],
        "severity": sev,
        "facilitator": facilitator,
        "twist_count": len(twists),
        "duration_minutes": max(t["minute"] for t in twists) + 15,
        "twists": twists,
    }


def inject_twist(
    scenario: dict[str, Any],
    minute: int,
    event: str,
    expected: str = "Adapt plan, assign owner, and update stakeholders.",
) -> dict[str, Any]:
    """Insert a dynamic scenario twist and keep timeline ordered."""
    if not isinstance(scenario, dict):
        raise ValueError("scenario must be an object")
    if not event.strip():
        raise ValueError("event must be non-empty")
    twists = list(scenario.get("twists", []))
    twists.append({"minute": max(0, int(minute)), "event": event.strip(), "expected": expected.strip(), "injected": True})
    twists.sort(key=lambda t: int(t.get("minute", 0)))
    updated = dict(scenario)
    updated["twists"] = twists
    updated["twist_count"] = len(twists)
    updated["duration_minutes"] = max(t["minute"] for t in twists) + 15
    return updated


def track_decision_log(decisions: list[dict[str, Any]]) -> dict[str, Any]:
    """Validate and summarize war-room decision log entries."""
    if not isinstance(decisions, list):
        raise ValueError("decisions must be a list")
    issues: list[str] = []
    valid_count = 0
    ordered: list[dict[str, Any]] = []
    for idx, raw in enumerate(decisions, start=1):
        if not isinstance(raw, dict):
            continue
        dec = str(raw.get("decision", "")).strip()
        owner = str(raw.get("owner", "")).strip()
        rationale = str(raw.get("rationale", "")).strip()
        t_min = int(raw.get("minute", 0))
        entry_issues: list[str] = []
        if not dec:
            entry_issues.append("missing_decision")
        if not owner:
            entry_issues.append("missing_owner")
        if not rationale:
            entry_issues.append("missing_rationale")
        if entry_issues:
            issues.extend(f"#{idx}:{i}" for i in entry_issues)
        else:
            valid_count += 1
        ordered.append({"minute": t_min, "decision": dec, "owner": owner, "rationale": rationale, "valid": len(entry_issues) == 0})
    ordered.sort(key=lambda x: x["minute"])
    hygiene = round((valid_count / len(ordered)) * 100) if ordered else 0
    return {
        "total_decisions": len(ordered),
        "valid_decisions": valid_count,
        "hygiene_score": hygiene,
        "issues": issues,
        "decisions": ordered,
    }


def score_warroom_drill(
    triage_minutes: float = 5.0,
    escalation_minutes: float = 8.0,
    first_comms_minutes: float = 12.0,
    roles_filled: list[str] | None = None,
    decisions: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Score war-room drill performance across speed, roles, and decisions."""
    roles = {str(r).strip().lower() for r in (roles_filled or [])}
    missing_roles = [r for r in _REQUIRED_ROLES if r not in roles]
    dec_audit = track_decision_log(decisions or [])

    score = 0
    score += 20 if triage_minutes <= 5 else (12 if triage_minutes <= 10 else 4)
    score += 20 if escalation_minutes <= 10 else (12 if escalation_minutes <= 20 else 4)
    score += 20 if first_comms_minutes <= 15 else (12 if first_comms_minutes <= 30 else 4)
    score += round(((len(_REQUIRED_ROLES) - len(missing_roles)) / len(_REQUIRED_ROLES)) * 20)
    score += round((dec_audit["hygiene_score"] / 100.0) * 20) if decisions else 10

    grade = "A" if score >= 90 else ("B" if score >= 75 else ("C" if score >= 60 else "D"))
    verdict = "drill_ready" if score >= 80 and not missing_roles else ("needs_practice" if score >= 60 else "gap_detected")
    return {
        "score": score,
        "grade": grade,
        "verdict": verdict,
        "missing_roles": missing_roles,
        "decision_audit": dec_audit,
    }


def render_debrief_scorecard(
    scenario: dict[str, Any],
    performance: dict[str, Any],
    follow_ups: list[str] | None = None,
) -> dict[str, Any]:
    """Render a crisp Markdown tabletop drill debrief scorecard."""
    score = score_warroom_drill(
        triage_minutes=float(performance.get("triage_minutes", 5.0)),
        escalation_minutes=float(performance.get("escalation_minutes", 8.0)),
        first_comms_minutes=float(performance.get("first_comms_minutes", 12.0)),
        roles_filled=performance.get("roles_filled"),
        decisions=performance.get("decisions"),
    )
    lines = [
        f"# Tabletop Drill Debrief: {scenario.get('title', 'Drill')}",
        "",
        "| Field | Value |",
        "| --- | --- |",
        f"| Severity | `{scenario.get('severity', 'SEV1')}` |",
        f"| Facilitator | {scenario.get('facilitator', 'TBD')} |",
        f"| Score / Grade | **{score['score']}/100 (Grade {score['grade']})** |",
        f"| Verdict | **`{score['verdict']}`** |",
        "",
        "## Scenario Timeline",
        "| Minute | Event | Expected Response |",
        "| --- | --- | --- |",
    ]
    for tw in scenario.get("twists", []):
        lines.append(f"| `T+{tw.get('minute', 0)}` | {tw.get('event', '')} | {tw.get('expected', '')} |")

    if score["decision_audit"]["decisions"]:
        lines.extend(["", "## Decision Log"])
        for d in score["decision_audit"]["decisions"]:
            lines.append(f"- `T+{d['minute']}` **{d['decision']}** ({d['owner'] or 'unowned'}) — {d['rationale'] or 'missing rationale'}")

    if follow_ups:
        lines.extend(["", "## Follow-Up Actions"])
        lines.extend(f"- [ ] {item}" for item in follow_ups)

    return {"markdown": "\n".join(lines) + "\n", "score": score}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool invocation and return the standard SuperAI envelope."""
    payload = args or {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "build_tabletop_scenario":
            result = build_tabletop_scenario(
                payload["archetype"],
                str(payload.get("severity", "SEV1")),
                str(payload.get("facilitator", "@sre-facilitator")),
            )
        elif name == "inject_twist":
            result = inject_twist(
                payload["scenario"],
                int(payload["minute"]),
                payload["event"],
                str(payload.get("expected", "Adapt plan, assign owner, and update stakeholders.")),
            )
        elif name == "track_decision_log":
            result = track_decision_log(payload["decisions"])
        elif name == "score_warroom_drill":
            result = score_warroom_drill(
                triage_minutes=float(payload.get("triage_minutes", 5.0)),
                escalation_minutes=float(payload.get("escalation_minutes", 8.0)),
                first_comms_minutes=float(payload.get("first_comms_minutes", 12.0)),
                roles_filled=payload.get("roles_filled"),
                decisions=payload.get("decisions"),
            )
        elif name == "render_debrief_scorecard":
            result = render_debrief_scorecard(payload["scenario"], payload["performance"], payload.get("follow_ups"))
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Tabletop incident game-day and war-room drill skill")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, payload)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
