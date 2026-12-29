"""Pure-stdlib production release checklist and rollback runbook builder."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-release-runbook-kit"

_VALID_TIERS = ("tier0", "tier1", "tier2", "tier3")
_VALID_CHANGE_TYPES = ("app_deploy", "config_change", "schema_migration", "infra_change", "hotfix")
_VALID_APPROVAL_STATES = ("approved", "pending", "rejected")

_TIER_WEIGHT = {"tier0": 35, "tier1": 25, "tier2": 15, "tier3": 5}
_CHANGE_WEIGHT = {
    "schema_migration": 20,
    "infra_change": 18,
    "hotfix": 15,
    "app_deploy": 10,
    "config_change": 8,
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "build_checklists",
        "description": "Generate pre-flight, canary, promote, and rollback release checklists.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "service": {"type": "string"},
                "tier": {"type": "string", "enum": list(_VALID_TIERS)},
                "change_type": {"type": "string", "enum": list(_VALID_CHANGE_TYPES)},
                "has_db_migration": {"type": "boolean"},
                "feature_flag_enabled": {"type": "boolean"},
                "rollback_tested": {"type": "boolean"},
            },
            "required": ["service"],
        },
    },
    {
        "name": "verify_slo_gates",
        "description": "Evaluate canary/bake SLO metrics against thresholds and recommend promote/hold/rollback.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "metrics": {"type": "object"},
                "thresholds": {"type": "object"},
            },
            "required": ["metrics"],
        },
    },
    {
        "name": "audit_signoffs",
        "description": "Validate required role sign-offs and detect missing or self-approved entries.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "signoffs": {"type": "array", "items": {"type": "object"}},
                "tier": {"type": "string", "enum": list(_VALID_TIERS)},
                "requester": {"type": "string"},
                "has_db_migration": {"type": "boolean"},
            },
            "required": ["signoffs"],
        },
    },
    {
        "name": "compute_blast_radius",
        "description": "Score release blast radius and recommend a canary ramp schedule.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tier": {"type": "string", "enum": list(_VALID_TIERS)},
                "change_type": {"type": "string", "enum": list(_VALID_CHANGE_TYPES)},
                "traffic_pct": {"type": "number"},
                "regions": {"type": "integer"},
                "dependents": {"type": "integer"},
                "has_db_migration": {"type": "boolean"},
                "feature_flag_enabled": {"type": "boolean"},
                "rollback_minutes": {"type": "number"},
            },
        },
    },
    {
        "name": "render_release_runbook",
        "description": "Export a complete Markdown production release and rollback runbook.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "service": {"type": "string"},
                "version": {"type": "string"},
                "tier": {"type": "string", "enum": list(_VALID_TIERS)},
                "change_type": {"type": "string", "enum": list(_VALID_CHANGE_TYPES)},
                "requester": {"type": "string"},
                "window": {"type": "string"},
                "regions": {"type": "integer"},
                "dependents": {"type": "integer"},
                "has_db_migration": {"type": "boolean"},
                "feature_flag_enabled": {"type": "boolean"},
                "rollback_tested": {"type": "boolean"},
                "rollback_command": {"type": "string"},
                "signoffs": {"type": "array", "items": {"type": "object"}},
                "metrics": {"type": "object"},
                "thresholds": {"type": "object"},
            },
            "required": ["service", "version"],
        },
    },
]


def _normalize_tier(tier: str) -> str:
    val = tier.strip().lower()
    if val not in _VALID_TIERS:
        raise ValueError(f"tier must be one of {_VALID_TIERS}")
    return val


def _normalize_change_type(change_type: str) -> str:
    val = change_type.strip().lower()
    if val not in _VALID_CHANGE_TYPES:
        raise ValueError(f"change_type must be one of {_VALID_CHANGE_TYPES}")
    return val


def compute_blast_radius(
    tier: str = "tier2",
    change_type: str = "app_deploy",
    traffic_pct: float = 100.0,
    regions: int = 1,
    dependents: int = 2,
    has_db_migration: bool = False,
    feature_flag_enabled: bool = True,
    rollback_minutes: float = 5.0,
) -> dict[str, Any]:
    """Compute release blast radius (0-100) and recommended canary schedule."""
    t = _normalize_tier(tier)
    ct = _normalize_change_type(change_type)
    score = _TIER_WEIGHT[t] + _CHANGE_WEIGHT[ct]

    if traffic_pct >= 80:
        score += 12
    elif traffic_pct >= 30:
        score += 6
    if regions >= 3:
        score += 12
    elif regions == 2:
        score += 6
    if dependents >= 6:
        score += 12
    elif dependents >= 3:
        score += 6
    if has_db_migration:
        score += 15
    if rollback_minutes > 15:
        score += 10
    elif rollback_minutes > 5:
        score += 4
    if feature_flag_enabled:
        score -= 10

    score = max(0, min(100, score))
    if score >= 80:
        level = "critical"
        ramp = ["shadow", "1%", "5%", "10%", "25%", "50%", "100%"]
        bake_min = 30
    elif score >= 55:
        level = "wide"
        ramp = ["1%", "5%", "25%", "50%", "100%"]
        bake_min = 20
    elif score >= 30:
        level = "moderate"
        ramp = ["5%", "25%", "50%", "100%"]
        bake_min = 15
    else:
        level = "contained"
        ramp = ["10%", "50%", "100%"]
        bake_min = 10

    return {
        "blast_radius_score": score,
        "blast_radius_level": level,
        "tier": t,
        "change_type": ct,
        "recommended_canary_ramp": ramp,
        "min_bake_minutes_per_stage": bake_min,
    }


def build_checklists(
    service: str,
    tier: str = "tier2",
    change_type: str = "app_deploy",
    has_db_migration: bool = False,
    feature_flag_enabled: bool = True,
    rollback_tested: bool = False,
) -> dict[str, Any]:
    """Generate tailored pre-flight, canary, promote, and rollback checklists."""
    if not isinstance(service, str) or not service.strip():
        raise ValueError("service must be a non-empty string")
    t = _normalize_tier(tier)
    ct = _normalize_change_type(change_type)
    svc = service.strip()

    pre_flight = [
        {"item": f"Confirm release artifact digest and changelog for {svc}.", "done": False},
        {"item": "Verify CI checks, unit tests, and security scans passed.", "done": False},
        {"item": "Confirm no active SEV0/SEV1 incident or change freeze.", "done": False},
        {"item": "Open SLO dashboards (5xx rate, p95/p99 latency, saturation).", "done": False},
        {"item": "Verify previous known-good release version is pinned for rollback.", "done": rollback_tested},
    ]
    if has_db_migration or ct == "schema_migration":
        pre_flight.append({"item": "Verify recent DB snapshot/backup and lock_timeout settings.", "done": False})
    if t in ("tier0", "tier1"):
        pre_flight.append({"item": "Confirm dedicated on-call SRE standby during rollout window.", "done": False})

    canary = [
        {"item": "Shift initial canary slice and confirm pod/instance health.", "done": False},
        {"item": "Check structured logs for new error signatures or panics.", "done": False},
        {"item": "Wait for minimum bake duration before evaluating SLO gates.", "done": False},
    ]
    if feature_flag_enabled:
        canary.append({"item": "Confirm feature-flag kill switch toggles cleanly in canary.", "done": False})

    promote = [
        {"item": "Verify all SLO bake gates pass with no sustained alerts.", "done": False},
        {"item": "Advance traffic step-by-step according to canary ramp.", "done": False},
        {"item": "Record promotion timestamps and metrics snapshot in release log.", "done": False},
        {"item": "Announce completion and keep dashboards watched for 15 minutes.", "done": False},
    ]

    rollback = [
        {"item": "Halt further rollout progression immediately.", "done": False},
        {"item": "Disable feature flag kill switch (if applicable)." if feature_flag_enabled else "Shift 100% traffic back to previous stable version.", "done": False},
        {"item": "Verify error rate and latency return to pre-release baseline.", "done": False},
        {"item": "Capture logs/metrics and open a blameless follow-up postmortem.", "done": False},
    ]
    if has_db_migration or ct == "schema_migration":
        rollback.append({"item": "Run backward-compatible DB rollback script or preserve expand columns.", "done": False})

    return {
        "service": svc,
        "tier": t,
        "change_type": ct,
        "pre_flight": pre_flight,
        "canary": canary,
        "promote": promote,
        "rollback": rollback,
    }


def verify_slo_gates(
    metrics: dict[str, Any],
    thresholds: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Evaluate canary/bake metrics against SLO thresholds."""
    if not isinstance(metrics, dict):
        raise ValueError("metrics must be an object")
    limits = {
        "max_error_rate_pct": 0.5,
        "max_p95_ms": 300.0,
        "max_p99_ms": 600.0,
        "max_saturation_pct": 85.0,
        "min_bake_minutes": 15.0,
    }
    if thresholds and isinstance(thresholds, dict):
        for key, val in thresholds.items():
            if val is not None:
                limits[key] = float(val)

    checks: list[dict[str, Any]] = []
    breaches: list[str] = []
    holds: list[str] = []

    def _check_max(metric_key: str, limit_key: str, label: str, severe_mult: float = 2.0) -> None:
        if metric_key not in metrics or metrics[metric_key] is None:
            return
        val = float(metrics[metric_key])
        lim = float(limits[limit_key])
        passed = val <= lim
        checks.append({"gate": label, "value": val, "threshold": f"<= {lim}", "passed": passed})
        if not passed:
            if val >= lim * severe_mult:
                breaches.append(f"{label}_critical:{val}>{lim}")
            else:
                holds.append(f"{label}_exceeded:{val}>{lim}")

    _check_max("error_rate_pct", "max_error_rate_pct", "error_rate_pct", severe_mult=1.5)
    _check_max("p95_latency_ms", "max_p95_ms", "p95_latency_ms")
    _check_max("p99_latency_ms", "max_p99_ms", "p99_latency_ms")
    _check_max("saturation_pct", "max_saturation_pct", "saturation_pct", severe_mult=1.12)

    if "bake_minutes" in metrics and metrics["bake_minutes"] is not None:
        baked = float(metrics["bake_minutes"])
        min_bake = float(limits["min_bake_minutes"])
        passed = baked >= min_bake
        checks.append({"gate": "bake_minutes", "value": baked, "threshold": f">= {min_bake}", "passed": passed})
        if not passed:
            holds.append(f"bake_incomplete:{baked}<{min_bake}")

    if breaches:
        decision = "rollback"
    elif holds:
        decision = "hold"
    else:
        decision = "promote"

    return {
        "decision": decision,
        "all_passed": len(breaches) == 0 and len(holds) == 0,
        "checks": checks,
        "breaches": breaches,
        "holds": holds,
        "thresholds": limits,
    }


def audit_signoffs(
    signoffs: list[dict[str, Any]],
    tier: str = "tier2",
    requester: str = "",
    has_db_migration: bool = False,
) -> dict[str, Any]:
    """Validate required role sign-offs and detect self-approval conflicts."""
    if not isinstance(signoffs, list):
        raise ValueError("signoffs must be a list")
    t = _normalize_tier(tier)

    required_roles = ["release_owner", "oncall_sre", "qa_verifier"]
    if t in ("tier0", "tier1"):
        required_roles.append("security_reviewer")
    if has_db_migration:
        required_roles.append("dba")

    approved_roles: set[str] = set()
    rejected_roles: list[str] = []
    pending_roles: list[str] = []
    self_approvals: list[dict[str, str]] = []
    req_norm = requester.strip().lower()

    for entry in signoffs:
        if not isinstance(entry, dict):
            continue
        role = str(entry.get("role", "")).strip().lower()
        approver = str(entry.get("approver", "")).strip()
        status = str(entry.get("status", "pending")).strip().lower()
        if status not in _VALID_APPROVAL_STATES:
            status = "pending"
        if req_norm and approver.lower() == req_norm and status == "approved":
            self_approvals.append({"role": role, "approver": approver})
            continue
        if status == "approved" and approver:
            approved_roles.add(role)
        elif status == "rejected":
            rejected_roles.append(role)
        else:
            pending_roles.append(role)

    missing_roles = [r for r in required_roles if r not in approved_roles]
    ready = len(missing_roles) == 0 and len(rejected_roles) == 0 and len(self_approvals) == 0
    return {
        "ready": ready,
        "tier": t,
        "required_roles": required_roles,
        "approved_roles": sorted(approved_roles),
        "missing_roles": missing_roles,
        "pending_roles": sorted(set(pending_roles)),
        "rejected_roles": sorted(set(rejected_roles)),
        "self_approvals": self_approvals,
    }


def render_release_runbook(
    service: str,
    version: str,
    tier: str = "tier2",
    change_type: str = "app_deploy",
    requester: str = "@release-mgr",
    window: str = "TBD",
    regions: int = 1,
    dependents: int = 2,
    has_db_migration: bool = False,
    feature_flag_enabled: bool = True,
    rollback_tested: bool = False,
    rollback_command: str = "# Roll back service deployment to previous pinned digest",
    signoffs: list[dict[str, Any]] | None = None,
    metrics: dict[str, Any] | None = None,
    thresholds: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Render a complete Markdown production release and rollback runbook."""
    if not service.strip() or not version.strip():
        raise ValueError("service and version must be non-empty strings")
    blast = compute_blast_radius(
        tier=tier,
        change_type=change_type,
        regions=regions,
        dependents=dependents,
        has_db_migration=has_db_migration,
        feature_flag_enabled=feature_flag_enabled,
    )
    lists = build_checklists(
        service=service,
        tier=tier,
        change_type=change_type,
        has_db_migration=has_db_migration,
        feature_flag_enabled=feature_flag_enabled,
        rollback_tested=rollback_tested,
    )
    sign_audit = audit_signoffs(signoffs or [], tier=tier, requester=requester, has_db_migration=has_db_migration)
    slo = verify_slo_gates(metrics or {}, thresholds=thresholds) if metrics is not None else None

    lines: list[str] = [
        f"# Release Runbook: {service.strip()} `{version.strip()}`",
        "",
        "| Field | Value |",
        "| --- | --- |",
        f"| Service Tier | `{tier}` |",
        f"| Change Type | `{change_type}` |",
        f"| Requester | {requester} |",
        f"| Window | {window} |",
        f"| Blast Radius | **{blast['blast_radius_score']}/100 ({blast['blast_radius_level']})** |",
        f"| Canary Ramp | `{' -> '.join(blast['recommended_canary_ramp'])}` ({blast['min_bake_minutes_per_stage']} min bake) |",
        f"| Sign-Offs Ready | {'yes' if sign_audit['ready'] else 'no (missing: ' + ', '.join(sign_audit['missing_roles']) + ')'} |",
    ]
    if slo is not None:
        lines.append(f"| SLO Gate Decision | `{slo['decision']}` |")

    for heading, key in (
        ("Pre-Flight Checklist", "pre_flight"),
        ("Canary Verification", "canary"),
        ("Promotion Steps", "promote"),
        ("Rollback Procedure", "rollback"),
    ):
        lines.extend(["", f"## {heading}"])
        for item in lists[key]:
            mark = "x" if item["done"] else " "
            lines.append(f"- [{mark}] {item['item']}")

    lines.extend([
        "",
        "## Rollback Command",
        "```text",
        rollback_command.strip(),
        "```",
        "",
        "## Sign-Off Matrix",
        "| Role | Status |",
        "| --- | --- |",
    ])
    for role in sign_audit["required_roles"]:
        if role in sign_audit["approved_roles"]:
            state = "approved"
        elif role in sign_audit["rejected_roles"]:
            state = "rejected"
        else:
            state = "pending/missing"
        lines.append(f"| `{role}` | `{state}` |")

    lines.append("")
    return {
        "markdown": "\n".join(lines),
        "blast_radius": blast,
        "signoff_audit": sign_audit,
        "slo_gates": slo,
        "ready_to_release": sign_audit["ready"] and (slo is None or slo["decision"] == "promote"),
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool invocation and return the standard SuperAI envelope."""
    payload = args or {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "build_checklists":
            result = build_checklists(
                service=payload["service"],
                tier=str(payload.get("tier", "tier2")),
                change_type=str(payload.get("change_type", "app_deploy")),
                has_db_migration=bool(payload.get("has_db_migration", False)),
                feature_flag_enabled=bool(payload.get("feature_flag_enabled", True)),
                rollback_tested=bool(payload.get("rollback_tested", False)),
            )
        elif name == "verify_slo_gates":
            result = verify_slo_gates(payload["metrics"], payload.get("thresholds"))
        elif name == "audit_signoffs":
            result = audit_signoffs(
                signoffs=payload["signoffs"],
                tier=str(payload.get("tier", "tier2")),
                requester=str(payload.get("requester", "")),
                has_db_migration=bool(payload.get("has_db_migration", False)),
            )
        elif name == "compute_blast_radius":
            result = compute_blast_radius(
                tier=str(payload.get("tier", "tier2")),
                change_type=str(payload.get("change_type", "app_deploy")),
                traffic_pct=float(payload.get("traffic_pct", 100.0)),
                regions=int(payload.get("regions", 1)),
                dependents=int(payload.get("dependents", 2)),
                has_db_migration=bool(payload.get("has_db_migration", False)),
                feature_flag_enabled=bool(payload.get("feature_flag_enabled", True)),
                rollback_minutes=float(payload.get("rollback_minutes", 5.0)),
            )
        elif name == "render_release_runbook":
            result = render_release_runbook(
                service=payload["service"],
                version=payload["version"],
                tier=str(payload.get("tier", "tier2")),
                change_type=str(payload.get("change_type", "app_deploy")),
                requester=str(payload.get("requester", "@release-mgr")),
                window=str(payload.get("window", "TBD")),
                regions=int(payload.get("regions", 1)),
                dependents=int(payload.get("dependents", 2)),
                has_db_migration=bool(payload.get("has_db_migration", False)),
                feature_flag_enabled=bool(payload.get("feature_flag_enabled", True)),
                rollback_tested=bool(payload.get("rollback_tested", False)),
                rollback_command=str(payload.get("rollback_command", "# Roll back service deployment to previous pinned digest")),
                signoffs=payload.get("signoffs"),
                metrics=payload.get("metrics"),
                thresholds=payload.get("thresholds"),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Production release checklist & rollback runbook kit")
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
