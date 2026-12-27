"""Pure-stdlib Disaster Recovery (DR) RTO/RPO and failover-drill toolkit."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-dr-failover-skill"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_dr_plan",
        "description": "Validate DR plan metadata including RTO/RPO, DNS TTL, split-brain guards, and failback.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "plan": {"type": "object"},
            },
            "required": ["plan"],
        },
    },
    {
        "name": "check_rto_rpo",
        "description": "Compare actual failover drill RTO/RPO against target ceilings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "target_rto_minutes": {"type": "number"},
                "actual_rto_minutes": {"type": "number"},
                "target_rpo_minutes": {"type": "number"},
                "actual_rpo_minutes": {"type": "number"},
            },
            "required": ["target_rto_minutes", "actual_rto_minutes", "target_rpo_minutes", "actual_rpo_minutes"],
        },
    },
    {
        "name": "audit_backup_cadence",
        "description": "Audit backup frequency vs RPO, restore-test freshness, encryption, and immutability.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rpo_minutes": {"type": "number"},
                "backup_interval_minutes": {"type": "number"},
                "last_restore_test_days_ago": {"type": "integer"},
                "cross_region": {"type": "boolean"},
                "encrypted": {"type": "boolean"},
                "immutable": {"type": "boolean"},
            },
            "required": ["rpo_minutes", "backup_interval_minutes"],
        },
    },
    {
        "name": "score_dr_drill",
        "description": "Score overall DR drill readiness across plan, backup, and RTO/RPO outcomes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "plan": {"type": "object"},
                "actual_rto_minutes": {"type": "number"},
                "actual_rpo_minutes": {"type": "number"},
                "failback_verified": {"type": "boolean"},
            },
            "required": ["plan", "actual_rto_minutes", "actual_rpo_minutes"],
        },
    },
    {
        "name": "render_dr_runbook",
        "description": "Render a clean Markdown DR RTO/RPO runbook and failover-drill scorecard.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "service": {"type": "string"},
                "plan": {"type": "object"},
                "actual_rto_minutes": {"type": "number"},
                "actual_rpo_minutes": {"type": "number"},
                "failback_verified": {"type": "boolean"},
            },
            "required": ["service", "plan"],
        },
    },
]


def check_rto_rpo(
    target_rto_minutes: float,
    actual_rto_minutes: float,
    target_rpo_minutes: float,
    actual_rpo_minutes: float,
) -> dict[str, Any]:
    """Compare achieved drill RTO/RPO against target limits."""
    t_rto = float(target_rto_minutes)
    a_rto = float(actual_rto_minutes)
    t_rpo = float(target_rpo_minutes)
    a_rpo = float(actual_rpo_minutes)
    if t_rto <= 0 or t_rpo <= 0 or a_rto < 0 or a_rpo < 0:
        raise ValueError("RTO/RPO values must be positive (actual >= 0)")

    rto_met = a_rto <= t_rto
    rpo_met = a_rpo <= t_rpo
    return {
        "rto_met": rto_met,
        "rpo_met": rpo_met,
        "all_met": rto_met and rpo_met,
        "rto_margin_minutes": round(t_rto - a_rto, 2),
        "rpo_margin_minutes": round(t_rpo - a_rpo, 2),
    }


def audit_backup_cadence(
    rpo_minutes: float,
    backup_interval_minutes: float,
    last_restore_test_days_ago: int | None = None,
    cross_region: bool = False,
    encrypted: bool = False,
    immutable: bool = False,
) -> dict[str, Any]:
    """Audit backup cadence, restore freshness, and durability safeguards."""
    rpo = float(rpo_minutes)
    interval = float(backup_interval_minutes)
    if rpo <= 0 or interval <= 0:
        raise ValueError("rpo_minutes and backup_interval_minutes must be > 0")
    issues: list[str] = []
    if interval > rpo:
        issues.append(f"backup_interval_exceeds_rpo:{interval}>{rpo}")
    if last_restore_test_days_ago is None or int(last_restore_test_days_ago) > 90:
        issues.append("restore_test_stale_or_missing")
    if not cross_region:
        issues.append("missing_cross_region_backup_copy")
    if not encrypted:
        issues.append("backups_not_encrypted")
    if not immutable:
        issues.append("backups_not_immutable")

    score = max(0, 100 - len(issues) * 20)
    return {
        "score": score,
        "healthy": len(issues) == 0,
        "issues": issues,
    }


def audit_dr_plan(plan: dict[str, Any]) -> dict[str, Any]:
    """Validate DR plan completeness, DNS TTL, split-brain guards, and ownership."""
    if not isinstance(plan, dict):
        raise ValueError("plan must be an object")
    issues: list[dict[str, str]] = []
    rto = float(plan.get("rto_minutes", 0))
    rpo = float(plan.get("rpo_minutes", 0))
    dns_ttl = int(plan.get("dns_ttl_seconds", 0))
    if rto <= 0:
        issues.append({"rule": "missing_rto_target", "severity": "error"})
    if rpo <= 0:
        issues.append({"rule": "missing_rpo_target", "severity": "error"})
    if not str(plan.get("owner", "")).strip():
        issues.append({"rule": "missing_runbook_owner", "severity": "error"})
    if not plan.get("split_brain_guard", False):
        issues.append({"rule": "missing_split_brain_guard", "severity": "error"})
    if dns_ttl <= 0 or dns_ttl > 60:
        issues.append({"rule": "dns_ttl_too_high_for_fast_failover", "severity": "warning"})
    if not plan.get("multi_region", False):
        issues.append({"rule": "single_region_exposure", "severity": "warning"})
    if not plan.get("failback_documented", False):
        issues.append({"rule": "missing_failback_procedure", "severity": "warning"})

    backup_audit = None
    if rpo > 0 and plan.get("backup_interval_minutes"):
        backup_audit = audit_backup_cadence(
            rpo_minutes=rpo,
            backup_interval_minutes=float(plan["backup_interval_minutes"]),
            last_restore_test_days_ago=plan.get("last_restore_test_days_ago"),
            cross_region=bool(plan.get("cross_region_backup", False)),
            encrypted=bool(plan.get("encrypted_backup", False)),
            immutable=bool(plan.get("immutable_backup", False)),
        )
        for bi in backup_audit["issues"]:
            issues.append({"rule": bi, "severity": "warning"})

    errors = sum(1 for i in issues if i["severity"] == "error")
    warnings = sum(1 for i in issues if i["severity"] == "warning")
    score = max(0, 100 - errors * 20 - warnings * 8)
    grade = "A" if score >= 90 else ("B" if score >= 75 else ("C" if score >= 60 else "D"))
    return {
        "score": score,
        "grade": grade,
        "error_count": errors,
        "warning_count": warnings,
        "backup_audit": backup_audit,
        "issues": issues,
    }


def score_dr_drill(
    plan: dict[str, Any],
    actual_rto_minutes: float,
    actual_rpo_minutes: float,
    failback_verified: bool = False,
) -> dict[str, Any]:
    """Score overall DR drill readiness across plan, backup, and RTO/RPO."""
    pa = audit_dr_plan(plan)
    chk = check_rto_rpo(
        target_rto_minutes=float(plan.get("rto_minutes", 30)),
        actual_rto_minutes=actual_rto_minutes,
        target_rpo_minutes=float(plan.get("rpo_minutes", 15)),
        actual_rpo_minutes=actual_rpo_minutes,
    )
    score = round(pa["score"] * 0.50 + (100 if chk["rto_met"] else 30) * 0.20 + (100 if chk["rpo_met"] else 30) * 0.20 + (100 if failback_verified else 40) * 0.10)
    grade = "A" if score >= 90 else ("B" if score >= 75 else ("C" if score >= 60 else "D"))
    if score >= 85 and chk["all_met"] and pa["error_count"] == 0:
        verdict = "dr_ready"
    elif score >= 60:
        verdict = "needs_hardening"
    else:
        verdict = "critical_gap"
    return {
        "score": score,
        "grade": grade,
        "verdict": verdict,
        "plan_audit": pa,
        "rto_rpo": chk,
        "failback_verified": bool(failback_verified),
    }


def render_dr_runbook(
    service: str,
    plan: dict[str, Any],
    actual_rto_minutes: float | None = None,
    actual_rpo_minutes: float | None = None,
    failback_verified: bool = False,
) -> dict[str, Any]:
    """Render a clean Markdown DR RTO/RPO runbook and scorecard."""
    if not service.strip():
        raise ValueError("service must be non-empty")
    pa = audit_dr_plan(plan)
    drill = (
        score_dr_drill(plan, actual_rto_minutes, actual_rpo_minutes, failback_verified=failback_verified)
        if actual_rto_minutes is not None and actual_rpo_minutes is not None
        else None
    )
    lines = [
        f"# DR Failover Runbook: `{service.strip()}`",
        "",
        "| Field | Value |",
        "| --- | --- |",
        f"| Owner | {plan.get('owner', 'TBD')} |",
        f"| Target RTO / RPO | `{plan.get('rto_minutes', 'TBD')}m` / `{plan.get('rpo_minutes', 'TBD')}m` |",
        f"| DNS TTL | `{plan.get('dns_ttl_seconds', 'TBD')}s` |",
        f"| Split-Brain Guard | {'yes' if plan.get('split_brain_guard') else 'no'} |",
        f"| Plan Score | **{pa['score']}/100 (Grade {pa['grade']})** |",
    ]
    if drill:
        lines.append(f"| Drill Verdict | **`{drill['verdict']}` ({drill['score']}/100)** |")

    lines.extend(["", "## Readiness Findings"])
    if pa["issues"]:
        for iss in pa["issues"]:
            lines.append(f"- **[{iss['severity'].upper()}]** `{iss['rule']}`")
    else:
        lines.append("- All DR readiness controls verified.")

    lines.extend([
        "",
        "## Failover Execution Steps",
        "1. Verify primary region outage and declare DR incident channel.",
        "2. Fence old primary writes to prevent split-brain divergence.",
        "3. Promote standby database/storage and verify consistency checks.",
        "4. Shift DNS/traffic routing and monitor core user SLIs.",
        "5. Execute documented failback only after primary stabilization and data resync.",
        "",
    ])
    return {"markdown": "\n".join(lines), "plan_audit": pa, "drill": drill}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool invocation and return the standard SuperAI envelope."""
    payload = args or {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "audit_dr_plan":
            result = audit_dr_plan(payload["plan"])
        elif name == "check_rto_rpo":
            result = check_rto_rpo(
                payload["target_rto_minutes"],
                payload["actual_rto_minutes"],
                payload["target_rpo_minutes"],
                payload["actual_rpo_minutes"],
            )
        elif name == "audit_backup_cadence":
            result = audit_backup_cadence(
                rpo_minutes=payload["rpo_minutes"],
                backup_interval_minutes=payload["backup_interval_minutes"],
                last_restore_test_days_ago=payload.get("last_restore_test_days_ago"),
                cross_region=bool(payload.get("cross_region", False)),
                encrypted=bool(payload.get("encrypted", False)),
                immutable=bool(payload.get("immutable", False)),
            )
        elif name == "score_dr_drill":
            result = score_dr_drill(
                payload["plan"],
                payload["actual_rto_minutes"],
                payload["actual_rpo_minutes"],
                bool(payload.get("failback_verified", False)),
            )
        elif name == "render_dr_runbook":
            result = render_dr_runbook(
                service=payload["service"],
                plan=payload["plan"],
                actual_rto_minutes=payload.get("actual_rto_minutes"),
                actual_rpo_minutes=payload.get("actual_rpo_minutes"),
                failback_verified=bool(payload.get("failback_verified", False)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="DR RTO/RPO runbook and failover-drill skill")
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
