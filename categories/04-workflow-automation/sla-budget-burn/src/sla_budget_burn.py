"""Pure-stdlib SRE multi-window multi-burn-rate error-budget calculator."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-sla-budget-burn"

DEFAULT_RULES: list[dict[str, Any]] = [
    {"name": "fast_page_1h", "long_window": "1h", "short_window": "5m", "burn_rate": 14.4, "severity": "page", "budget_pct": 2.0},
    {"name": "medium_page_6h", "long_window": "6h", "short_window": "30m", "burn_rate": 6.0, "severity": "page", "budget_pct": 5.0},
    {"name": "slow_ticket_3d", "long_window": "3d", "short_window": "6h", "burn_rate": 1.0, "severity": "ticket", "budget_pct": 10.0},
]

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_error_budget",
        "description": "Compute allowed error fraction, downtime minutes, and request budget for an SLO.",
        "input_schema": {
            "type": "object",
            "required": ["slo_target"],
            "properties": {
                "slo_target": {"type": "number"},
                "window_days": {"type": "number"},
                "total_requests": {"type": "integer"},
                "consumed_errors": {"type": "integer"},
            },
        },
    },
    {
        "name": "evaluate_burn_alerts",
        "description": "Evaluate Google-SRE multi-window multi-burn-rate alerting rules.",
        "input_schema": {
            "type": "object",
            "required": ["slo_target", "window_error_rates"],
            "properties": {
                "slo_target": {"type": "number"},
                "window_days": {"type": "number"},
                "window_error_rates": {"type": "object"},
                "rules": {"type": "array"},
            },
        },
    },
    {
        "name": "estimate_exhaustion_eta",
        "description": "Estimate time remaining until error-budget exhaustion at current error rate.",
        "input_schema": {
            "type": "object",
            "required": ["slo_target", "remaining_budget_pct", "current_error_rate"],
            "properties": {
                "slo_target": {"type": "number"},
                "window_days": {"type": "number"},
                "remaining_budget_pct": {"type": "number"},
                "current_error_rate": {"type": "number"},
            },
        },
    },
    {
        "name": "evaluate_freeze_gate",
        "description": "Determine release freeze-gate verdict and recovery time to target headroom.",
        "input_schema": {
            "type": "object",
            "required": ["remaining_budget_pct"],
            "properties": {
                "remaining_budget_pct": {"type": "number"},
                "window_days": {"type": "number"},
                "freeze_threshold_pct": {"type": "number"},
                "canary_threshold_pct": {"type": "number"},
                "recovery_target_pct": {"type": "number"},
                "burn_rate": {"type": "number"},
            },
        },
    },
    {
        "name": "audit_slo_policy",
        "description": "Audit an SLO policy definition for unrealistic targets and alert blind spots.",
        "input_schema": {
            "type": "object",
            "required": ["policy"],
            "properties": {
                "policy": {"type": "object"},
            },
        },
    },
]


def _validate_slo(slo_target: float) -> float:
    if not 0.5 <= slo_target < 1.0:
        raise ValueError("slo_target must be in [0.5, 1.0)")
    return slo_target


def compute_error_budget(args: dict[str, Any]) -> dict[str, Any]:
    """Convert an SLO availability target into error-budget metrics."""
    slo = _validate_slo(float(args.get("slo_target", 0.0)))
    window_days = float(args.get("window_days", 30.0))
    if window_days <= 0.0:
        raise ValueError("window_days must be > 0")
    error_budget_fraction = 1.0 - slo
    total_minutes = window_days * 24.0 * 60.0
    allowed_downtime_min = total_minutes * error_budget_fraction

    out: dict[str, Any] = {
        "slo_target": slo,
        "window_days": window_days,
        "error_budget_fraction": round(error_budget_fraction, 8),
        "error_budget_pct": round(error_budget_fraction * 100.0, 5),
        "allowed_downtime_minutes": round(allowed_downtime_min, 3),
        "allowed_downtime_seconds": round(allowed_downtime_min * 60.0, 2),
    }
    total_reqs = args.get("total_requests")
    if total_reqs is not None:
        reqs = int(total_reqs)
        if reqs < 0:
            raise ValueError("total_requests must be >= 0")
        allowed_errors = reqs * error_budget_fraction
        consumed = max(0, int(args.get("consumed_errors", 0)))
        remaining = allowed_errors - consumed
        out["total_requests"] = reqs
        out["allowed_errors"] = round(allowed_errors, 2)
        out["consumed_errors"] = consumed
        out["remaining_errors"] = round(remaining, 2)
        out["remaining_budget_pct"] = round((remaining / allowed_errors) * 100.0, 2) if allowed_errors > 0 else 0.0
    return out


def evaluate_burn_alerts(args: dict[str, Any]) -> dict[str, Any]:
    """Evaluate multi-window multi-burn-rate rules against observed error rates."""
    slo = _validate_slo(float(args.get("slo_target", 0.0)))
    budget = 1.0 - slo
    rates_raw = args.get("window_error_rates")
    if not isinstance(rates_raw, dict) or not rates_raw:
        raise ValueError("window_error_rates must be a non-empty mapping")
    rates = {str(k): float(v) for k, v in rates_raw.items()}
    for win, val in rates.items():
        if not 0.0 <= val <= 1.0:
            raise ValueError(f"window_error_rates[{win}] must be in [0, 1]")

    rules = args.get("rules") or DEFAULT_RULES
    evaluations: list[dict[str, Any]] = []
    page_firing: list[str] = []
    ticket_firing: list[str] = []

    for rule in rules:
        name = str(rule["name"])
        long_w = str(rule["long_window"])
        short_w = str(rule["short_window"])
        factor = float(rule["burn_rate"])
        severity = str(rule.get("severity", "ticket")).lower()
        threshold = budget * factor
        long_rate = rates.get(long_w, 0.0)
        short_rate = rates.get(short_w, 0.0)
        long_burn = long_rate / budget if budget > 0 else 0.0
        short_burn = short_rate / budget if budget > 0 else 0.0
        firing = long_rate >= threshold and short_rate >= threshold
        if firing:
            if severity == "page":
                page_firing.append(name)
            else:
                ticket_firing.append(name)
        evaluations.append(
            {
                "rule": name,
                "severity": severity,
                "long_window": long_w,
                "short_window": short_w,
                "threshold_error_rate": round(threshold, 6),
                "long_burn_rate": round(long_burn, 2),
                "short_burn_rate": round(short_burn, 2),
                "firing": firing,
            }
        )

    return {
        "slo_target": slo,
        "error_budget_fraction": round(budget, 8),
        "any_firing": bool(page_firing or ticket_firing),
        "page_firing": page_firing,
        "ticket_firing": ticket_firing,
        "evaluations": evaluations,
    }


def estimate_exhaustion_eta(args: dict[str, Any]) -> dict[str, Any]:
    """Calculate exhaustion ETA in hours/days at the current observed error rate."""
    slo = _validate_slo(float(args.get("slo_target", 0.0)))
    window_days = float(args.get("window_days", 30.0))
    remaining_pct = float(args.get("remaining_budget_pct", 0.0))
    err_rate = float(args.get("current_error_rate", 0.0))
    if window_days <= 0.0:
        raise ValueError("window_days must be > 0")
    if not 0.0 <= err_rate <= 1.0:
        raise ValueError("current_error_rate must be in [0, 1]")

    budget = 1.0 - slo
    burn_rate = err_rate / budget if budget > 0 else 0.0
    window_hours = window_days * 24.0
    if remaining_pct <= 0.0:
        eta_hours = 0.0
        status = "exhausted"
    elif burn_rate <= 0.0:
        eta_hours = None
        status = "stable_no_burn"
    else:
        eta_hours = (remaining_pct / 100.0) * (window_hours / burn_rate)
        status = "critical" if eta_hours <= 6.0 else ("elevated" if eta_hours <= 48.0 else "healthy")

    return {
        "slo_target": slo,
        "window_days": window_days,
        "remaining_budget_pct": round(remaining_pct, 2),
        "current_error_rate": err_rate,
        "burn_rate": round(burn_rate, 3),
        "eta_hours": round(eta_hours, 2) if eta_hours is not None else None,
        "eta_days": round(eta_hours / 24.0, 2) if eta_hours is not None else None,
        "status": status,
    }


def evaluate_freeze_gate(args: dict[str, Any]) -> dict[str, Any]:
    """Recommend release action (ship/canary_only/freeze) and recovery window."""
    remaining_pct = float(args.get("remaining_budget_pct", 0.0))
    window_days = float(args.get("window_days", 30.0))
    freeze_thr = float(args.get("freeze_threshold_pct", 0.0))
    canary_thr = float(args.get("canary_threshold_pct", 25.0))
    recovery_target = float(args.get("recovery_target_pct", 25.0))
    burn_rate = float(args.get("burn_rate", 0.0))

    if remaining_pct <= freeze_thr or burn_rate >= 10.0:
        decision = "freeze"
        rationale = "error budget exhausted or active fast-burn incident"
    elif remaining_pct <= canary_thr or burn_rate >= 3.0:
        decision = "canary_only"
        rationale = "low budget headroom or elevated burn rate; restrict to staged canaries"
    else:
        decision = "ship"
        rationale = "healthy error budget headroom for normal releases"

    deficit_pct = max(0.0, recovery_target - remaining_pct)
    # With zero new errors, budget rolls off linearly over the SLO window.
    recovery_days = (deficit_pct / 100.0) * window_days
    return {
        "decision": decision,
        "rationale": rationale,
        "remaining_budget_pct": round(remaining_pct, 2),
        "burn_rate": round(burn_rate, 2),
        "recovery_target_pct": round(recovery_target, 2),
        "estimated_clean_recovery_days": round(recovery_days, 2),
    }


def audit_slo_policy(args: dict[str, Any]) -> dict[str, Any]:
    """Audit SLO target and multi-window alerting configuration."""
    policy = args.get("policy")
    if not isinstance(policy, dict):
        raise ValueError("policy must be an object")

    findings: list[dict[str, str]] = []
    score = 100
    slo = float(policy.get("slo_target", 0.999))
    window_days = float(policy.get("window_days", 30.0))
    rules = policy.get("rules") or []

    if slo >= 0.99999:
        findings.append({"severity": "high", "issue": "extreme_slo_target", "detail": "five-nines+ SLO rarely matches underlying dependencies"})
        score -= 22
    if slo < 0.9:
        findings.append({"severity": "medium", "issue": "weak_slo_target", "detail": "SLO below 90% offers weak reliability guarantee"})
        score -= 15
    if window_days < 7.0 or window_days > 90.0:
        findings.append({"severity": "low", "issue": "unusual_window_days", "detail": "typical rolling SLO windows are 7-90 days"})
        score -= 8
    if not rules:
        findings.append({"severity": "high", "issue": "missing_burn_rules", "detail": "no multi-window burn-rate alerts configured"})
        score -= 30
    else:
        severities = {str(r.get("severity", "")).lower() for r in rules}
        if "page" not in severities:
            findings.append({"severity": "medium", "issue": "missing_page_rule", "detail": "no fast-burn page rule configured"})
            score -= 15
        if "ticket" not in severities:
            findings.append({"severity": "low", "issue": "missing_ticket_rule", "detail": "no slow-burn ticket rule configured"})
            score -= 10
        if any(not r.get("short_window") for r in rules):
            findings.append({"severity": "medium", "issue": "single_window_alert", "detail": "missing short_window risks slow reset noise"})
            score -= 14

    score = max(0, score)
    grade = "pass" if score >= 80 else ("warn" if score >= 60 else "fail")
    return {"score": score, "grade": grade, "finding_count": len(findings), "findings": findings}


_DISPATCH = {
    "compute_error_budget": compute_error_budget,
    "evaluate_burn_alerts": evaluate_burn_alerts,
    "estimate_exhaustion_eta": estimate_exhaustion_eta,
    "evaluate_freeze_gate": evaluate_freeze_gate,
    "audit_slo_policy": audit_slo_policy,
}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a plugin tool call with uniform response envelope."""
    handler = _DISPATCH.get(tool_name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    try:
        result = handler(arguments or {})
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(description=PLUGIN_ID)
    parser.add_argument("--list-tools", action="store_true")
    parser.add_argument("--tool", type=str)
    parser.add_argument("--args", type=str, default="{}")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, indent=2))
        return 0
    if not parsed.tool:
        parser.print_help(sys.stderr)
        return 2
    try:
        payload = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    response = handle_tool(parsed.tool, payload)
    print(json.dumps(response, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
