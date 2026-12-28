"""Incident Command Role Matrix & Handoff Kit (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
from collections import Counter
import json
import sys
from typing import Any

PLUGIN_ID = "superai-incident-role-kit"

REQUIRED_ROLES_BY_SEV = {
    "sev1": ("ic", "ops", "comms", "scribe"),
    "sev2": ("ic", "ops", "comms"),
    "sev3": ("ic", "ops"),
    "sev4": ("ops",),
}

UPDATE_CADENCE_MIN = {
    "sev1": 15,
    "sev2": 30,
    "sev3": 60,
    "sev4": 240,
}

ROLE_DESCRIPTIONS = {
    "ic": "Incident Commander — coordinates response, decisions, and escalations.",
    "ops": "Operations Lead — drives diagnosis, mitigation, and rollback.",
    "comms": "Communications Lead — publishes stakeholder and status-page updates.",
    "scribe": "Scribe — maintains timeline, decisions, and action items.",
}


def _norm_sev(severity: str) -> str:
    val = str(severity or "sev2").strip().lower()
    if val in ("p0", "sev0", "critical"):
        return "sev1"
    if val in ("p1", "high"):
        return "sev2"
    if val in ("p2", "medium"):
        return "sev3"
    if val in ("p3", "low"):
        return "sev4"
    if val in REQUIRED_ROLES_BY_SEV:
        return val
    raise ValueError(f"Unsupported severity '{severity}'.")


def _normalize_assignments(assignments: list[dict[str, Any]]) -> list[dict[str, str]]:
    if not isinstance(assignments, list):
        raise ValueError("assignments must be a list.")
    normalized: list[dict[str, str]] = []
    for idx, entry in enumerate(assignments):
        if not isinstance(entry, dict):
            raise ValueError(f"Assignment entry {idx} must be an object.")
        role = str(entry.get("role", "")).strip().lower()
        owner = str(entry.get("owner", "")).strip()
        backup = str(entry.get("backup", "")).strip()
        if not role:
            raise ValueError(f"Assignment entry {idx} missing role.")
        normalized.append({"role": role, "owner": owner, "backup": backup})
    return normalized


def audit_role_roster(
    severity: str,
    assignments: list[dict[str, Any]],
) -> dict[str, Any]:
    """Audit an incident command roster for missing roles, backups, and dual-hatting."""
    sev = _norm_sev(severity)
    required = REQUIRED_ROLES_BY_SEV[sev]
    roster = _normalize_assignments(assignments)

    by_role: dict[str, dict[str, str]] = {}
    duplicate_roles: list[str] = []
    for item in roster:
        if item["role"] in by_role:
            duplicate_roles.append(item["role"])
        by_role[item["role"]] = item

    missing_roles = [r for r in required if r not in by_role or not by_role[r]["owner"]]
    missing_backups = [
        r for r in required if r in by_role and by_role[r]["owner"] and not by_role[r]["backup"]
    ]
    self_backups = [
        r
        for r, info in sorted(by_role.items())
        if info["owner"] and info["backup"] and info["owner"].lower() == info["backup"].lower()
    ]

    owner_counts = Counter(info["owner"] for info in by_role.values() if info["owner"])
    overloaded_owners = sorted(owner for owner, cnt in owner_counts.items() if cnt > 1)

    issues: list[dict[str, str]] = []
    for r in missing_roles:
        issues.append(
            {"severity": "critical", "code": "missing_role", "detail": f"Required role '{r}' is unassigned for {sev.upper()}."}
        )
    for r in duplicate_roles:
        issues.append(
            {"severity": "medium", "code": "duplicate_role_entry", "detail": f"Role '{r}' appears multiple times."}
        )
    for r in missing_backups:
        issues.append(
            {"severity": "high" if sev == "sev1" else "medium", "code": "missing_backup", "detail": f"Role '{r}' has no backup responder."}
        )
    for r in self_backups:
        issues.append(
            {"severity": "high", "code": "self_backup", "detail": f"Role '{r}' lists the same person as owner and backup."}
        )
    for owner in overloaded_owners:
        roles_held = sorted(r for r, info in by_role.items() if info["owner"] == owner)
        issues.append(
            {
                "severity": "high" if sev in ("sev1", "sev2") else "medium",
                "code": "dual_hat_overload",
                "detail": f"Responder '{owner}' holds multiple active roles: {', '.join(roles_held)}.",
            }
        )

    penalties = {"critical": 35, "high": 20, "medium": 10}
    score = max(0, 100 - sum(penalties.get(i["severity"], 5) for i in issues))
    ready = len(missing_roles) == 0 and not (sev == "sev1" and overloaded_owners)
    return {
        "severity": sev,
        "required_roles": list(required),
        "update_cadence_minutes": UPDATE_CADENCE_MIN[sev],
        "ready": ready,
        "readiness_score": score,
        "missing_roles": missing_roles,
        "missing_backups": missing_backups,
        "overloaded_owners": overloaded_owners,
        "issues": issues,
    }


def assign_roles_from_pool(
    severity: str,
    pool: list[dict[str, Any]],
) -> dict[str, Any]:
    """Assign required incident roles and backups from a pool of responders."""
    sev = _norm_sev(severity)
    required = list(REQUIRED_ROLES_BY_SEV[sev])
    if not isinstance(pool, list) or not pool:
        raise ValueError("pool must be a non-empty list of responders.")

    responders: list[dict[str, Any]] = []
    for idx, entry in enumerate(pool):
        name = str(entry.get("name", f"eng-{idx + 1}")).strip()
        raw_roles = entry.get("roles", [])
        roles = {str(r).strip().lower() for r in raw_roles} if isinstance(raw_roles, list) else set()
        available = bool(entry.get("available", True))
        if available and name:
            responders.append({"name": name, "roles": roles})

    if not responders:
        raise ValueError("No available responders found in pool.")

    used_owners: set[str] = set()
    assignments: list[dict[str, str]] = []
    unfilled: list[str] = []

    for role in required:
        qualified = [r for r in responders if role in r["roles"] and r["name"] not in used_owners]
        fallback = [r for r in responders if r["name"] not in used_owners]
        chosen = qualified[0] if qualified else (fallback[0] if fallback else None)
        if chosen is None:
            unfilled.append(role)
            assignments.append({"role": role, "owner": "", "backup": ""})
            continue
        used_owners.add(chosen["name"])
        backup_candidates = [
            r for r in responders if r["name"] != chosen["name"] and (role in r["roles"])
        ] or [r for r in responders if r["name"] != chosen["name"]]
        backup_name = backup_candidates[0]["name"] if backup_candidates else ""
        assignments.append({"role": role, "owner": chosen["name"], "backup": backup_name})

    audit = audit_role_roster(sev, assignments)
    return {
        "severity": sev,
        "assignments": assignments,
        "unfilled_roles": unfilled,
        "readiness_score": audit["readiness_score"],
        "ready": audit["ready"],
    }


def plan_role_handoff(
    incident_id: str,
    severity: str,
    outgoing: list[dict[str, Any]],
    incoming: list[dict[str, Any]],
    open_summary: str = "",
) -> dict[str, Any]:
    """Generate a role-by-role handoff transition plan for an ongoing incident."""
    if not str(incident_id).strip():
        raise ValueError("incident_id cannot be empty.")
    sev = _norm_sev(severity)
    out_map = {a["role"]: a["owner"] for a in _normalize_assignments(outgoing)}
    in_map = {a["role"]: a["owner"] for a in _normalize_assignments(incoming)}
    required = REQUIRED_ROLES_BY_SEV[sev]

    transitions: list[dict[str, Any]] = []
    unassigned_incoming: list[str] = []
    for role in required:
        prev_owner = out_map.get(role, "")
        next_owner = in_map.get(role, "")
        if not next_owner:
            unassigned_incoming.append(role)
        transitions.append(
            {
                "role": role,
                "from_owner": prev_owner or "UNASSIGNED",
                "to_owner": next_owner or "UNASSIGNED",
                "changed": prev_owner != next_owner,
                "checklist": f"Transfer {role.upper()} context, active hypotheses, and pending comms.",
            }
        )

    lines = [
        f"# Incident Role Handoff: {incident_id} ({sev.upper()})",
        "",
    ]
    if open_summary.strip():
        lines.append(f"- **Current State**: {open_summary.strip()}")
    lines.extend(
        [
            f"- **Update Cadence**: Every {UPDATE_CADENCE_MIN[sev]} minutes",
            "",
            "| Role | Outgoing | Incoming | Handed Off |",
            "| --- | --- | --- | --- |",
        ]
    )
    for t in transitions:
        flag = "yes" if t["changed"] else "staying"
        lines.append(f"| {t['role'].upper()} | {t['from_owner']} | {t['to_owner']} | {flag} |")

    return {
        "incident_id": incident_id,
        "severity": sev,
        "complete": len(unassigned_incoming) == 0,
        "unassigned_incoming": unassigned_incoming,
        "transitions": transitions,
        "markdown": "\n".join(lines),
    }


def render_war_room_md(
    incident_id: str,
    severity: str,
    assignments: list[dict[str, Any]],
    bridge_url: str = "https://status.example.test/bridge",
) -> dict[str, Any]:
    """Render a Markdown war-room role board and communication cadence guide."""
    sev = _norm_sev(severity)
    roster = _normalize_assignments(assignments)
    audit = audit_role_roster(sev, roster)

    lines = [
        f"# War Room: {incident_id} ({sev.upper()})",
        "",
        f"- **Bridge**: `{bridge_url}`",
        f"- **Readiness**: {audit['readiness_score']}/100 ({'READY' if audit['ready'] else 'GAPS DETECTED'})",
        f"- **Status Update Cadence**: Every {UPDATE_CADENCE_MIN[sev]} minutes",
        "",
        "## Assigned Roles",
        "",
        "| Role | Primary | Backup | Responsibility |",
        "| --- | --- | --- | --- |",
    ]
    for item in roster:
        desc = ROLE_DESCRIPTIONS.get(item["role"], "Support responder.")
        lines.append(
            f"| {item['role'].upper()} | {item['owner'] or 'MISSING'} | {item['backup'] or 'MISSING'} | {desc} |"
        )

    return {
        "incident_id": incident_id,
        "severity": sev,
        "ready": audit["ready"],
        "markdown": "\n".join(lines),
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_role_roster",
        "description": "Audit incident command assignments for missing roles, backups, and dual-hat overload.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "severity": {"type": "string"},
                "assignments": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["severity", "assignments"],
        },
    },
    {
        "name": "assign_roles_from_pool",
        "description": "Assign required incident roles and backups from an available responder pool.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "severity": {"type": "string"},
                "pool": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["severity", "pool"],
        },
    },
    {
        "name": "plan_role_handoff",
        "description": "Generate a structured role-by-role handoff packet for an ongoing incident.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "incident_id": {"type": "string"},
                "severity": {"type": "string"},
                "outgoing": {"type": "array", "items": {"type": "object"}},
                "incoming": {"type": "array", "items": {"type": "object"}},
                "open_summary": {"type": "string", "default": ""},
            },
            "required": ["incident_id", "severity", "outgoing", "incoming"],
        },
    },
    {
        "name": "render_war_room_md",
        "description": "Render a Markdown war-room role board and communication cadence guide.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "incident_id": {"type": "string"},
                "severity": {"type": "string"},
                "assignments": {"type": "array", "items": {"type": "object"}},
                "bridge_url": {"type": "string", "default": "https://status.example.test/bridge"},
            },
            "required": ["incident_id", "severity", "assignments"],
        },
    },
]

TOOL_HANDLERS = {
    "audit_role_roster": audit_role_roster,
    "assign_roles_from_pool": assign_roles_from_pool,
    "plan_role_handoff": plan_role_handoff,
    "render_war_room_md": render_war_room_md,
}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    if name not in TOOL_HANDLERS:
        return {"ok": False, "plugin_id": PLUGIN_ID, "error": f"Unknown tool: {name}"}
    try:
        result = TOOL_HANDLERS[name](**(arguments or {}))
    except (TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "error": str(exc)}
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Incident Command Role Matrix & Handoff Kit CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP TOOL_SPEC JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
    args = parser.parse_args(argv)

    if args.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not args.tool:
        parser.print_help()
        return 1
    try:
        parsed_args = json.loads(args.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    output = handle_tool_call(args.tool, parsed_args)
    print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0 if output.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
