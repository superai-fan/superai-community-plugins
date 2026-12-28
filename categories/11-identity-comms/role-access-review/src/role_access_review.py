"""Pure-stdlib SOC2/ISO27001 periodic access-recertification campaign planner."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-role-access-review"

PRIVILEGED_ROLES = {"admin", "owner", "superuser", "root_admin", "security_admin", "billing_admin", "prod_write"}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "flag_risky_grants",
        "description": "Flag privileged, stale, orphaned, and undocumented user access grants.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "grants": {"type": "array", "items": {"type": "object"}},
                "stale_days": {"type": "integer", "minimum": 1},
                "sod_pairs": {"type": "array", "items": {"type": "array"}},
            },
            "required": ["grants"],
        },
    },
    {
        "name": "assign_reviewers",
        "description": "Assign independent reviewers to grants avoiding self-review and balancing workload.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "grants": {"type": "array", "items": {"type": "object"}},
                "reviewers": {"type": "array", "items": {"type": "object"}},
                "fallback_reviewer": {"type": "string"},
            },
            "required": ["grants", "reviewers"],
        },
    },
    {
        "name": "track_campaign_sla",
        "description": "Track completed, due-soon, and overdue access attestations against a campaign deadline.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "attestations": {"type": "array", "items": {"type": "object"}},
                "current_day": {"type": "integer"},
                "due_day": {"type": "integer"},
                "warn_days": {"type": "integer", "minimum": 0},
            },
            "required": ["attestations", "current_day", "due_day"],
        },
    },
    {
        "name": "compute_completion_dashboard",
        "description": "Summarize campaign completion %, revoke rate, and per-app/reviewer metrics.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "attestations": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["attestations"],
        },
    },
    {
        "name": "render_review_markdown",
        "description": "Render a compliance-ready Markdown summary of risks and attestation completion.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "grants": {"type": "array", "items": {"type": "object"}},
                "attestations": {"type": "array", "items": {"type": "object"}},
                "current_day": {"type": "integer"},
                "due_day": {"type": "integer"},
                "title": {"type": "string"},
            },
            "required": ["grants"],
        },
    },
]


def _validate_list(items: Any, field_name: str) -> None:
    if not isinstance(items, list) or not items:
        raise ValueError(f"{field_name} must be a non-empty list")


def flag_risky_grants(
    grants: list[dict[str, Any]],
    stale_days: int = 90,
    sod_pairs: list[list[str]] | None = None,
) -> dict[str, Any]:
    """Classify risky access grants including privileged, stale, orphaned, and SoD conflicts."""
    _validate_list(grants, "grants")
    if stale_days <= 0:
        raise ValueError("stale_days must be positive")

    user_roles: dict[str, set[str]] = {}
    for g in grants:
        u = str(g.get("user", "")).strip().lower()
        r = str(g.get("role", "")).strip().lower()
        if u and r:
            user_roles.setdefault(u, set()).add(r)

    sod_conflicts_by_user: dict[str, list[str]] = {}
    for pair in sod_pairs or []:
        if len(pair) == 2:
            ra, rb = str(pair[0]).strip().lower(), str(pair[1]).strip().lower()
            for u, roles in user_roles.items():
                if ra in roles and rb in roles:
                    sod_conflicts_by_user.setdefault(u, []).append(f"{ra}+{rb}")

    findings: list[dict[str, Any]] = []
    high_risk = 0
    medium_risk = 0
    for idx, g in enumerate(grants):
        gid = str(g.get("grant_id", f"G{idx + 1}")).strip()
        user = str(g.get("user", "")).strip().lower()
        app = str(g.get("app", "")).strip()
        role = str(g.get("role", "")).strip().lower()
        last_used = int(g.get("last_used_days", 0))
        active_emp = bool(g.get("active_employee", True))
        justification = str(g.get("justification", "")).strip()

        flags: list[str] = []
        if not active_emp:
            flags.append("orphaned_account")
        if role in PRIVILEGED_ROLES or bool(g.get("privileged", False)):
            flags.append("privileged_role")
        if last_used >= stale_days:
            flags.append(f"stale_{last_used}d")
        if not justification:
            flags.append("missing_justification")
        if user in sod_conflicts_by_user:
            flags.append("sod_conflict:" + ",".join(sorted(set(sod_conflicts_by_user[user]))))

        if "orphaned_account" in flags or any(f.startswith("sod_conflict") for f in flags) or ("privileged_role" in flags and any(f.startswith("stale_") for f in flags)):
            risk = "high"
            high_risk += 1
        elif flags:
            risk = "medium"
            medium_risk += 1
        else:
            risk = "low"

        findings.append({
            "grant_id": gid,
            "user": user,
            "app": app,
            "role": role,
            "risk_level": risk,
            "flags": flags,
        })

    return {
        "grant_count": len(grants),
        "high_risk_count": high_risk,
        "medium_risk_count": medium_risk,
        "low_risk_count": len(grants) - high_risk - medium_risk,
        "grants": findings,
    }


def assign_reviewers(
    grants: list[dict[str, Any]],
    reviewers: list[dict[str, Any]],
    fallback_reviewer: str = "security-committee",
) -> dict[str, Any]:
    """Assign independent reviewers preventing self-attestation and balancing load."""
    _validate_list(grants, "grants")
    _validate_list(reviewers, "reviewers")

    loads: dict[str, int] = {str(r["name"]).strip().lower(): 0 for r in reviewers if str(r.get("name", "")).strip()}
    rev_apps: dict[str, set[str]] = {}
    for r in reviewers:
        name = str(r.get("name", "")).strip().lower()
        if not name:
            continue
        rev_apps[name] = {str(a).strip().lower() for a in r.get("apps", []) if str(a).strip()}

    assignments: list[dict[str, Any]] = []
    escalated = 0
    for idx, g in enumerate(grants):
        gid = str(g.get("grant_id", f"G{idx + 1}")).strip()
        user = str(g.get("user", "")).strip().lower()
        app = str(g.get("app", "")).strip().lower()
        manager = str(g.get("manager", "")).strip().lower()

        eligible = [name for name in loads if name != user]
        app_owners = [name for name in eligible if app in rev_apps.get(name, set())]
        if manager and manager in eligible:
            chosen = manager
            rule = "direct_manager"
        elif app_owners:
            chosen = min(app_owners, key=lambda n: (loads[n], n))
            rule = "app_owner"
        elif eligible:
            chosen = min(eligible, key=lambda n: (loads[n], n))
            rule = "load_balanced"
        else:
            chosen = fallback_reviewer
            rule = "fallback_escalation"
            escalated += 1

        if chosen in loads:
            loads[chosen] += 1
        assignments.append({
            "grant_id": gid,
            "user": user,
            "app": app,
            "reviewer": chosen,
            "assignment_rule": rule,
        })

    return {
        "assigned_count": len(assignments),
        "escalated_count": escalated,
        "reviewer_loads": dict(sorted(loads.items())),
        "assignments": assignments,
    }


def track_campaign_sla(
    attestations: list[dict[str, Any]],
    current_day: int,
    due_day: int,
    warn_days: int = 3,
) -> dict[str, Any]:
    """Classify attestation items as completed, on_track, due_soon, or overdue."""
    _validate_list(attestations, "attestations")
    now = int(current_day)
    due = int(due_day)
    days_left = due - now

    rows: list[dict[str, Any]] = []
    counts = {"completed": 0, "on_track": 0, "due_soon": 0, "overdue": 0}
    overdue_reviewers: set[str] = set()

    for idx, att in enumerate(attestations):
        gid = str(att.get("grant_id", f"G{idx + 1}")).strip()
        reviewer = str(att.get("reviewer", "unassigned")).strip().lower()
        decision = str(att.get("decision", "pending")).strip().lower()
        if decision in {"approved", "revoked"}:
            status = "completed"
        elif days_left < 0:
            status = "overdue"
            overdue_reviewers.add(reviewer)
        elif days_left <= int(warn_days):
            status = "due_soon"
        else:
            status = "on_track"
        counts[status] += 1
        rows.append({"grant_id": gid, "reviewer": reviewer, "decision": decision, "sla_status": status})

    return {
        "current_day": now,
        "due_day": due,
        "days_remaining": days_left,
        "counts": counts,
        "overdue_reviewers": sorted(overdue_reviewers),
        "items": rows,
    }


def compute_completion_dashboard(attestations: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute campaign completion percentage, revoke rate, and reviewer/app breakdowns."""
    _validate_list(attestations, "attestations")
    total = len(attestations)
    approved = 0
    revoked = 0
    pending = 0
    by_reviewer: dict[str, dict[str, int]] = {}
    by_app: dict[str, dict[str, int]] = {}

    for att in attestations:
        dec = str(att.get("decision", "pending")).strip().lower()
        rev = str(att.get("reviewer", "unassigned")).strip().lower()
        app = str(att.get("app", "unknown")).strip().lower()
        rm = by_reviewer.setdefault(rev, {"total": 0, "done": 0, "revoked": 0})
        am = by_app.setdefault(app, {"total": 0, "done": 0, "revoked": 0})
        rm["total"] += 1
        am["total"] += 1
        if dec == "approved":
            approved += 1
            rm["done"] += 1
            am["done"] += 1
        elif dec == "revoked":
            revoked += 1
            rm["done"] += 1
            rm["revoked"] += 1
            am["done"] += 1
            am["revoked"] += 1
        else:
            pending += 1

    done = approved + revoked
    return {
        "total_items": total,
        "completed_items": done,
        "approved_count": approved,
        "revoked_count": revoked,
        "pending_count": pending,
        "completion_pct": round((done / total) * 100.0, 2),
        "revoke_rate_pct": round((revoked / done) * 100.0, 2) if done > 0 else 0.0,
        "by_reviewer": dict(sorted(by_reviewer.items())),
        "by_app": dict(sorted(by_app.items())),
    }


def render_review_markdown(
    grants: list[dict[str, Any]],
    attestations: list[dict[str, Any]] | None = None,
    current_day: int = 1,
    due_day: int = 14,
    title: str = "Access Recertification Campaign",
) -> dict[str, Any]:
    """Export a compliance-ready Markdown access-review summary."""
    risk = flag_risky_grants(grants)
    lines = [
        f"# {title}",
        "",
        f"- Grants: {risk['grant_count']} | High Risk: {risk['high_risk_count']} | Medium Risk: {risk['medium_risk_count']}",
    ]
    if attestations:
        dash = compute_completion_dashboard(attestations)
        sla = track_campaign_sla(attestations, current_day=current_day, due_day=due_day)
        lines.append(
            f"- Completion: {dash['completion_pct']}% | Revoked: {dash['revoked_count']} | Overdue: {sla['counts']['overdue']}"
        )
    lines.extend([
        "",
        "| Grant | User | App | Role | Risk | Flags |",
        "| --- | --- | --- | --- | --- | --- |",
    ])
    for g in risk["grants"]:
        flags_txt = ", ".join(g["flags"]) or "-"
        lines.append(f"| {g['grant_id']} | {g['user']} | {g['app']} | {g['role']} | {g['risk_level']} | {flags_txt} |")
    return {"format": "markdown", "content": "\n".join(lines), "grant_count": risk["grant_count"]}


_HANDLERS = {
    "flag_risky_grants": flag_risky_grants,
    "assign_reviewers": assign_reviewers,
    "track_campaign_sla": track_campaign_sla,
    "compute_completion_dashboard": compute_completion_dashboard,
    "render_review_markdown": render_review_markdown,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a plugin tool call with structured ok/error envelopes."""
    if name not in _HANDLERS:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
    try:
        payload = args if args is not None else {}
        if not isinstance(payload, dict):
            raise ValueError("Tool args must be a JSON object")
        result = _HANDLERS[name](**payload)
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (TypeError, ValueError, KeyError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SOC2/ISO27001 access recertification campaign planner")
    parser.add_argument("--list-tools", action="store_true", help="Print available tool specs as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object arguments for the tool")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.print_help(sys.stderr)
        return 2
    try:
        parsed = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "plugin_id": PLUGIN_ID, "tool": ns.tool, "error": f"Invalid JSON args: {exc}"}))
        return 2
    response = handle_tool(ns.tool, parsed)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
