"""Pure-stdlib SRE shift-handoff validator, risk scorer, and brief generator."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-oncall-handoff-kit"

_ALERT_WEIGHTS = {"SEV0": 45, "SEV1": 30, "SEV2": 15, "SEV3": 5}
_DEGRADED_WEIGHTS = {"outage": 30, "major": 20, "minor": 10}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_handoff",
        "description": "Validate shift handoff metadata and ownership completeness across alerts, rollouts, and follow-ups.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "shift": {"type": "object"},
            },
            "required": ["shift"],
        },
    },
    {
        "name": "compute_shift_risk",
        "description": "Compute shift risk score (0-100) and posture (green/yellow/orange/red).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "shift": {"type": "object"},
            },
            "required": ["shift"],
        },
    },
    {
        "name": "triage_noisy_monitors",
        "description": "Rank noisy/flapping monitors and recommend tuning, runbook, or ticketing actions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "monitors": {"type": "array", "items": {"type": "object"}},
                "noise_threshold": {"type": "integer"},
            },
            "required": ["monitors"],
        },
    },
    {
        "name": "build_readiness_checklist",
        "description": "Generate a shift-transition readiness checklist scaled to shift risk posture.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "shift": {"type": "object"},
            },
            "required": ["shift"],
        },
    },
    {
        "name": "render_handoff_brief",
        "description": "Render a complete Markdown SRE shift-handoff report.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "shift": {"type": "object"},
            },
            "required": ["shift"],
        },
    },
]


def _check_owned_list(
    entries: list[Any],
    section: str,
    require_next_step: bool = False,
) -> tuple[list[dict[str, str]], int]:
    issues: list[dict[str, str]] = []
    unowned = 0
    for idx, item in enumerate(entries, start=1):
        if not isinstance(item, dict):
            issues.append({"section": section, "index": str(idx), "rule": "invalid_entry", "detail": "Entry must be an object."})
            continue
        label = str(item.get("name") or item.get("title") or item.get("service") or f"#{idx}").strip()
        owner = str(item.get("owner", "")).strip()
        if not owner:
            unowned += 1
            issues.append({"section": section, "index": label, "rule": "missing_owner", "detail": f"{section} item '{label}' lacks an owner."})
        if require_next_step and not str(item.get("next_step", "")).strip():
            issues.append({"section": section, "index": label, "rule": "missing_next_step", "detail": f"{section} item '{label}' lacks a next_step."})
    return issues, unowned


def validate_handoff(shift: dict[str, Any]) -> dict[str, Any]:
    """Validate shift metadata and ownership completeness."""
    if not isinstance(shift, dict):
        raise ValueError("shift must be an object")
    issues: list[dict[str, str]] = []
    for req in ("team", "outgoing", "incoming", "window"):
        if not str(shift.get(req, "")).strip():
            issues.append({"section": "metadata", "index": req, "rule": f"missing_{req}", "detail": f"Field '{req}' is required."})

    if shift.get("outgoing") and shift.get("incoming") and str(shift["outgoing"]).strip().lower() == str(shift["incoming"]).strip().lower():
        issues.append({"section": "metadata", "index": "rotation", "rule": "same_outgoing_and_incoming", "detail": "Outgoing and incoming on-call handles should differ."})

    total_unowned = 0
    for section, req_next in (
        ("active_alerts", True),
        ("degraded_components", True),
        ("pending_rollouts", True),
        ("noisy_monitors", False),
        ("follow_ups", False),
    ):
        entries = shift.get(section, [])
        if not isinstance(entries, list):
            issues.append({"section": section, "index": "*", "rule": "invalid_section_type", "detail": f"'{section}' must be a list."})
            continue
        sec_issues, unowned = _check_owned_list(entries, section, require_next_step=req_next)
        issues.extend(sec_issues)
        total_unowned += unowned

    critical_issues = sum(1 for i in issues if i["rule"].startswith("missing_outgoing") or i["rule"].startswith("missing_incoming"))
    score = max(0, 100 - len(issues) * 10)
    return {
        "valid": len(issues) == 0,
        "completeness_score": score,
        "unowned_count": total_unowned,
        "critical_metadata_gaps": critical_issues,
        "issue_count": len(issues),
        "issues": issues,
    }


def triage_noisy_monitors(monitors: list[dict[str, Any]], noise_threshold: int = 5) -> dict[str, Any]:
    """Prioritize noisy/flapping monitors for tuning, runbooks, or silencing."""
    if not isinstance(monitors, list):
        raise ValueError("monitors must be a list")
    threshold = max(1, int(noise_threshold))
    candidates: list[dict[str, Any]] = []
    total_pages = 0

    for entry in monitors:
        if not isinstance(entry, dict):
            continue
        name = str(entry.get("name", "unnamed-monitor")).strip()
        fires = int(entry.get("fires_count", 0))
        total_pages += fires
        actionable = bool(entry.get("actionable", True))
        ack_rate = entry.get("ack_rate")
        has_ticket = bool(str(entry.get("ticket_id", "")).strip())
        owner = str(entry.get("owner", "")).strip()

        if fires >= threshold and not actionable:
            priority = "high"
            rec = "tune_or_remove"
        elif fires >= threshold and (ack_rate is not None and float(ack_rate) < 0.5):
            priority = "high"
            rec = "tune_threshold"
        elif not actionable:
            priority = "medium"
            rec = "add_runbook_or_downgrade"
        elif fires >= threshold:
            priority = "medium"
            rec = "investigate_root_cause"
        else:
            priority = "low"
            rec = "monitor"

        candidates.append({
            "name": name,
            "fires_count": fires,
            "actionable": actionable,
            "owner": owner or "unassigned",
            "ticket_id": str(entry.get("ticket_id", "")).strip(),
            "needs_ticket": priority in ("high", "medium") and not has_ticket,
            "priority": priority,
            "recommendation": rec,
        })

    rank = {"high": 0, "medium": 1, "low": 2}
    candidates.sort(key=lambda c: (rank[c["priority"]], -c["fires_count"], c["name"]))
    return {
        "total_monitors": len(candidates),
        "total_pages": total_pages,
        "high_priority_count": sum(1 for c in candidates if c["priority"] == "high"),
        "untracked_count": sum(1 for c in candidates if c["needs_ticket"]),
        "candidates": candidates,
    }


def compute_shift_risk(shift: dict[str, Any]) -> dict[str, Any]:
    """Compute shift risk score (0-100) and posture level."""
    val = validate_handoff(shift)
    score = 0
    drivers: list[str] = []

    for alert in shift.get("active_alerts", []):
        if not isinstance(alert, dict):
            continue
        sev = str(alert.get("severity", "SEV2")).upper().strip()
        pts = _ALERT_WEIGHTS.get(sev, 10)
        score += pts
        if sev in ("SEV0", "SEV1"):
            drivers.append(f"active_{sev}:{alert.get('name', 'alert')}")

    for comp in shift.get("degraded_components", []):
        if not isinstance(comp, dict):
            continue
        status = str(comp.get("status", "minor")).lower().strip()
        pts = _DEGRADED_WEIGHTS.get(status, 10)
        score += pts
        drivers.append(f"degraded_{status}:{comp.get('service', comp.get('name', 'component'))}")

    rollouts = shift.get("pending_rollouts", [])
    if rollouts:
        score += min(25, len(rollouts) * 10)
        drivers.append(f"pending_rollouts:{len(rollouts)}")

    noise = triage_noisy_monitors(shift.get("noisy_monitors", []))
    if noise["high_priority_count"] > 0:
        score += min(15, noise["high_priority_count"] * 5)
        drivers.append(f"noisy_monitors_high:{noise['high_priority_count']}")

    if val["unowned_count"] > 0:
        score += min(20, val["unowned_count"] * 7)
        drivers.append(f"unowned_items:{val['unowned_count']}")

    score = min(100, score)
    if score >= 75:
        level = "red"
        guidance = "Synchronous voice handoff required; keep incident bridge open."
    elif score >= 50:
        level = "orange"
        guidance = "Live walkthrough recommended for active degradation or risky rollouts."
    elif score >= 25:
        level = "yellow"
        guidance = "Track pending rollouts and monitor elevated alerts closely."
    else:
        level = "green"
        guidance = "Steady state; routine monitoring and alert hygiene."

    return {
        "risk_score": score,
        "risk_level": level,
        "guidance": guidance,
        "drivers": drivers,
        "unowned_count": val["unowned_count"],
    }


def build_readiness_checklist(shift: dict[str, Any]) -> dict[str, Any]:
    """Generate a tailored shift-transition readiness checklist."""
    risk = compute_shift_risk(shift)
    items: list[str] = [
        "Confirm paging device, escalation backup, and incident channel access.",
        "Review active dashboards and verify incoming handle received handoff link.",
    ]
    if risk["risk_level"] in ("red", "orange"):
        items.append("Hold synchronous live handoff covering current hypotheses and rollback options.")
        items.append("Verify incident commander and communications lead assignments.")
    if shift.get("active_alerts"):
        items.append("Confirm next triage step and escalation threshold for every active alert.")
    if shift.get("degraded_components"):
        items.append("Verify customer-facing status updates reflect current degraded components.")
    if shift.get("pending_rollouts"):
        items.append("Confirm canary abort criteria and rollback commands for pending rollouts.")
    if shift.get("noisy_monitors"):
        items.append("Ensure high-noise flapping monitors have tracking tickets for tuning.")
    if risk["unowned_count"] > 0:
        items.append(f"Assign explicit owners to {risk['unowned_count']} unowned item(s) before closing handoff.")

    return {
        "risk_level": risk["risk_level"],
        "checklist_count": len(items),
        "checklist": [{"item": text, "done": False} for text in items],
    }


def render_handoff_brief(shift: dict[str, Any]) -> dict[str, Any]:
    """Render a complete Markdown SRE shift-handoff report."""
    val = validate_handoff(shift)
    risk = compute_shift_risk(shift)
    noise = triage_noisy_monitors(shift.get("noisy_monitors", []))
    checklist = build_readiness_checklist(shift)

    lines: list[str] = [
        f"# SRE Shift Handoff: {shift.get('team', 'unknown-team')}",
        "",
        "| Field | Value |",
        "| --- | --- |",
        f"| Shift Window | {shift.get('window', 'TBD')} |",
        f"| Outgoing On-Call | {shift.get('outgoing', 'TBD')} |",
        f"| Incoming On-Call | {shift.get('incoming', 'TBD')} |",
        f"| Risk Posture | **`{risk['risk_level'].upper()}` ({risk['risk_score']}/100)** |",
        f"| Completeness Score | {val['completeness_score']}/100 |",
        "",
        f"> **Guidance:** {risk['guidance']}",
        "",
        "## Active Alerts",
    ]
    alerts = shift.get("active_alerts", [])
    if alerts:
        lines.extend(["| Severity | Alert | Owner | Next Step |", "| --- | --- | --- | --- |"])
        for a in alerts:
            lines.append(f"| `{a.get('severity', 'SEV2')}` | {a.get('name', 'unnamed')} | {a.get('owner', 'TBD')} | {a.get('next_step', 'TBD')} |")
    else:
        lines.append("- None active.")

    lines.extend(["", "## Degraded Components"])
    degraded = shift.get("degraded_components", [])
    if degraded:
        for comp in degraded:
            lines.append(f"- **{comp.get('service', comp.get('name', 'component'))}** (`{comp.get('status', 'minor')}`) — Owner: {comp.get('owner', 'TBD')} | Next: {comp.get('next_step', 'TBD')}")
    else:
        lines.append("- All monitored components healthy.")

    lines.extend(["", "## Pending Rollouts"])
    rollouts = shift.get("pending_rollouts", [])
    if rollouts:
        for r in rollouts:
            lines.append(f"- **{r.get('name', 'rollout')}** — Owner: {r.get('owner', 'TBD')} | Next: {r.get('next_step', 'TBD')}")
    else:
        lines.append("- No rollouts in flight.")

    lines.extend(["", "## Noisy Monitors Triage"])
    if noise["candidates"]:
        lines.extend(["| Monitor | Fires | Actionable | Priority | Recommendation |", "| --- | --- | --- | --- | --- |"])
        for c in noise["candidates"]:
            lines.append(f"| `{c['name']}` | {c['fires_count']} | {'yes' if c['actionable'] else 'no'} | `{c['priority']}` | `{c['recommendation']}` |")
    else:
        lines.append("- No noisy monitors reported.")

    lines.extend(["", "## Follow-Ups"])
    follow_ups = shift.get("follow_ups", [])
    if follow_ups:
        for f in follow_ups:
            lines.append(f"- [ ] {f.get('title', f.get('name', 'follow-up'))} ({f.get('owner', 'TBD')})")
    else:
        lines.append("- None.")

    lines.extend(["", "## Transition Readiness Checklist"])
    for chk in checklist["checklist"]:
        lines.append(f"- [ ] {chk['item']}")

    lines.append("")
    return {
        "markdown": "\n".join(lines),
        "validation": val,
        "risk": risk,
        "noise": noise,
        "checklist": checklist,
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool invocation and return the standard SuperAI envelope."""
    payload = args or {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "validate_handoff":
            result = validate_handoff(payload["shift"])
        elif name == "compute_shift_risk":
            result = compute_shift_risk(payload["shift"])
        elif name == "triage_noisy_monitors":
            result = triage_noisy_monitors(payload["monitors"], int(payload.get("noise_threshold", 5)))
        elif name == "build_readiness_checklist":
            result = build_readiness_checklist(payload["shift"])
        elif name == "render_handoff_brief":
            result = render_handoff_brief(payload["shift"])
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="SRE shift-handoff and incident-readiness skill")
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
