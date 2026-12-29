"""Offline release-train coordination and Go/No-Go governance toolkit."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from typing import Any

PLUGIN_ID = "superai-release-train-kit"

_DEFAULT_STAKEHOLDERS = ("engineering", "qa", "sre", "security", "product", "support")
_MILESTONES = ("branch_cut", "code_freeze", "canary_start", "ga_launch")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_train_schedule",
        "description": "Validate chronological release-train milestones and bake duration.",
        "input_schema": {
            "type": "object",
            "properties": {
                "train_id": {"type": "string"},
                "branch_cut": {"type": "string"},
                "code_freeze": {"type": "string"},
                "canary_start": {"type": "string"},
                "ga_launch": {"type": "string"},
                "min_bake_days": {"type": "integer"},
            },
            "required": ["train_id", "branch_cut", "code_freeze", "canary_start", "ga_launch"],
        },
    },
    {
        "name": "audit_cherry_picks",
        "description": "Audit post-freeze cherry-picks for approvals, tickets, tests, and risk.",
        "input_schema": {
            "type": "object",
            "properties": {
                "items": {"type": "array", "items": {"type": "object"}},
                "max_high_risk": {"type": "integer"},
            },
            "required": ["items"],
        },
    },
    {
        "name": "evaluate_bake_criteria",
        "description": "Evaluate canary soak metrics against Go/No-Go release thresholds.",
        "input_schema": {
            "type": "object",
            "properties": {
                "soak_hours": {"type": "number"},
                "min_soak_hours": {"type": "number"},
                "crash_free_pct": {"type": "number"},
                "min_crash_free_pct": {"type": "number"},
                "error_rate_pct": {"type": "number"},
                "max_error_rate_pct": {"type": "number"},
                "p95_latency_delta_pct": {"type": "number"},
                "max_latency_delta_pct": {"type": "number"},
                "open_sev1": {"type": "integer"},
                "open_sev2": {"type": "integer"},
            },
            "required": ["soak_hours"],
        },
    },
    {
        "name": "check_go_nogo_signoffs",
        "description": "Check stakeholder approvals, waivers, and blocking objections.",
        "input_schema": {
            "type": "object",
            "properties": {
                "signoffs": {"type": "object"},
                "required_teams": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["signoffs"],
        },
    },
    {
        "name": "render_train_brief",
        "description": "Render a Markdown Go/No-Go release-train briefing packet.",
        "input_schema": {
            "type": "object",
            "properties": {
                "train_id": {"type": "string"},
                "schedule": {"type": "object"},
                "cherry_picks": {"type": "array", "items": {"type": "object"}},
                "bake": {"type": "object"},
                "signoffs": {"type": "object"},
            },
            "required": ["train_id"],
        },
    },
]


def _parse_iso_date(value: str, label: str) -> dt.date:
    try:
        return dt.date.fromisoformat(str(value).strip())
    except ValueError as exc:
        raise ValueError(f"Invalid ISO date for '{label}': {value}") from exc


def _validate_train_schedule(args: dict[str, Any]) -> dict[str, Any]:
    train_id = str(args.get("train_id", "")).strip()
    if not train_id:
        raise ValueError("train_id is required")
    min_bake = int(args.get("min_bake_days", 2))
    dates = {m: _parse_iso_date(args.get(m, ""), m) for m in _MILESTONES}

    blockers: list[str] = []
    warnings: list[str] = []
    for idx in range(len(_MILESTONES) - 1):
        a, b = _MILESTONES[idx], _MILESTONES[idx + 1]
        if dates[b] < dates[a]:
            blockers.append(f"Milestone '{b}' ({dates[b]}) precedes '{a}' ({dates[a]}).")

    bake_days = (dates["ga_launch"] - dates["canary_start"]).days
    lead_days = (dates["ga_launch"] - dates["branch_cut"]).days
    if bake_days < min_bake:
        blockers.append(f"Bake window ({bake_days}d) is shorter than required minimum ({min_bake}d).")
    if dates["ga_launch"].weekday() == 4:
        warnings.append("GA launch falls on a Friday; consider shifting earlier to preserve weekday support.")
    if dates["ga_launch"].weekday() >= 5:
        warnings.append("GA launch falls on a weekend; confirm on-call staffing.")

    status = "NO_GO" if blockers else ("CONDITIONAL" if warnings else "GO")
    return {
        "train_id": train_id,
        "status": status,
        "bake_days": bake_days,
        "total_lead_days": lead_days,
        "blockers": blockers,
        "warnings": warnings,
    }


def _audit_cherry_picks(args: dict[str, Any]) -> dict[str, Any]:
    items = args.get("items")
    if not isinstance(items, list):
        raise ValueError("items must be a list")
    max_high = int(args.get("max_high_risk", 1))

    blockers: list[str] = []
    warnings: list[str] = []
    high_risk = 0
    approved = 0
    details: list[dict[str, Any]] = []

    for item in items:
        if not isinstance(item, dict) or not item.get("id"):
            raise ValueError("each cherry-pick item requires an id")
        cid = str(item["id"]).strip()
        risk = str(item.get("risk", "medium")).strip().lower()
        ticket = str(item.get("ticket", "")).strip()
        approver = str(item.get("approved_by", "")).strip()
        tests_ok = bool(item.get("tests_passed", False))
        freeze_exc = bool(item.get("freeze_exception_granted", False))
        rollback_ok = bool(item.get("rollback_safe", True))

        issues: list[str] = []
        if risk == "high":
            high_risk += 1
        if not ticket:
            issues.append("missing_ticket")
            blockers.append(f"Cherry-pick '{cid}' lacks a linked ticket ID.")
        if not approver:
            issues.append("missing_approver")
            blockers.append(f"Cherry-pick '{cid}' lacks release-manager approval.")
        if not tests_ok:
            issues.append("tests_not_passed")
            blockers.append(f"Cherry-pick '{cid}' has not passed automated/QA tests.")
        if not freeze_exc:
            issues.append("missing_freeze_exception")
            warnings.append(f"Cherry-pick '{cid}' has no explicit freeze_exception_granted flag.")
        if not rollback_ok:
            issues.append("not_rollback_safe")
            warnings.append(f"Cherry-pick '{cid}' is marked non-rollback-safe; document forward-fix plan.")

        if not any(i in {"missing_ticket", "missing_approver", "tests_not_passed"} for i in issues):
            approved += 1
        details.append({"id": cid, "risk": risk, "issues": issues})

    if high_risk > max_high:
        warnings.append(f"High-risk cherry-picks ({high_risk}) exceed target cap ({max_high}).")

    status = "NO_GO" if blockers else ("CONDITIONAL" if warnings else "GO")
    return {
        "status": status,
        "total_items": len(items),
        "approved_items": approved,
        "high_risk_count": high_risk,
        "blockers": blockers,
        "warnings": warnings,
        "items": details,
    }


def _evaluate_bake_criteria(args: dict[str, Any]) -> dict[str, Any]:
    soak = float(args.get("soak_hours", -1))
    min_soak = float(args.get("min_soak_hours", 24.0))
    crash_free = float(args.get("crash_free_pct", 100.0))
    min_crash_free = float(args.get("min_crash_free_pct", 99.9))
    err_rate = float(args.get("error_rate_pct", 0.0))
    max_err_rate = float(args.get("max_error_rate_pct", 0.5))
    lat_delta = float(args.get("p95_latency_delta_pct", 0.0))
    max_lat_delta = float(args.get("max_latency_delta_pct", 10.0))
    sev1 = int(args.get("open_sev1", 0))
    sev2 = int(args.get("open_sev2", 0))

    if soak < 0 or min_soak <= 0 or sev1 < 0 or sev2 < 0:
        raise ValueError("invalid soak/severity input")

    blockers: list[str] = []
    warnings: list[str] = []
    if soak < min_soak:
        blockers.append(f"Soak duration ({soak}h) below required minimum ({min_soak}h).")
    if crash_free < min_crash_free:
        blockers.append(f"Crash-free rate ({crash_free}%) below threshold ({min_crash_free}%).")
    if err_rate > max_err_rate:
        blockers.append(f"Error rate ({err_rate}%) exceeds ceiling ({max_err_rate}%).")
    if lat_delta > max_lat_delta:
        warnings.append(f"p95 latency delta (+{lat_delta}%) exceeds target (+{max_lat_delta}%).")
    if sev1 > 0:
        blockers.append(f"Open Sev1 defects ({sev1}) block release promotion.")
    if sev2 > 0:
        blockers.append(f"Open Sev2 defects ({sev2}) require fix or documented waiver before GA.")

    status = "NO_GO" if blockers else ("CONDITIONAL" if warnings else "GO")
    return {
        "status": status,
        "soak_hours": soak,
        "crash_free_pct": crash_free,
        "error_rate_pct": err_rate,
        "p95_latency_delta_pct": lat_delta,
        "open_sev1": sev1,
        "open_sev2": sev2,
        "blockers": blockers,
        "warnings": warnings,
    }


def _check_go_nogo_signoffs(args: dict[str, Any]) -> dict[str, Any]:
    signoffs = args.get("signoffs")
    if not isinstance(signoffs, dict):
        raise ValueError("signoffs must be an object mapping team -> status")
    req_raw = args.get("required_teams", list(_DEFAULT_STAKEHOLDERS))
    required = [str(t).strip().lower() for t in req_raw if str(t).strip()]
    norm = {str(k).strip().lower(): str(v).strip().lower() for k, v in signoffs.items()}

    approved: list[str] = []
    waived: list[str] = []
    pending: list[str] = []
    blocked: list[str] = []

    for team in required:
        st = norm.get(team, "pending")
        if st in {"approved", "go", "signed"}:
            approved.append(team)
        elif st in {"waived", "conditional"}:
            waived.append(team)
        elif st in {"blocked", "no_go", "rejected"}:
            blocked.append(team)
        else:
            pending.append(team)

    status = "NO_GO" if (blocked or pending) else ("CONDITIONAL" if waived else "GO")
    return {
        "status": status,
        "approved": approved,
        "waived": waived,
        "pending": pending,
        "blocked": blocked,
        "completion_pct": round(((len(approved) + len(waived)) / len(required)) * 100.0, 1) if required else 100.0,
    }


def _render_train_brief(args: dict[str, Any]) -> dict[str, Any]:
    train_id = str(args.get("train_id", "")).strip()
    if not train_id:
        raise ValueError("train_id is required")

    sections: list[str] = [f"# Release-Train Go/No-Go Brief: {train_id}", ""]
    statuses: list[str] = []

    if isinstance(args.get("schedule"), dict):
        sched = dict(args["schedule"])
        sched.setdefault("train_id", train_id)
        r = _validate_train_schedule(sched)
        statuses.append(r["status"])
        sections.extend(["## 1. Train Schedule", f"- Status: **{r['status']}** (bake `{r['bake_days']}d`, lead `{r['total_lead_days']}d`)", ""])
    if args.get("cherry_picks") is not None:
        r = _audit_cherry_picks({"items": args["cherry_picks"]})
        statuses.append(r["status"])
        sections.extend(["## 2. Cherry-Picks", f"- Status: **{r['status']}** (`{r['approved_items']}/{r['total_items']}` approved, high-risk `{r['high_risk_count']}`)", ""])
    if isinstance(args.get("bake"), dict):
        r = _evaluate_bake_criteria(args["bake"])
        statuses.append(r["status"])
        sections.extend(["## 3. Canary Bake Criteria", f"- Status: **{r['status']}** (soak `{r['soak_hours']}h`, crash-free `{r['crash_free_pct']}%`, err `{r['error_rate_pct']}%`)", ""])
    if isinstance(args.get("signoffs"), dict):
        r = _check_go_nogo_signoffs({"signoffs": args["signoffs"]})
        statuses.append(r["status"])
        sections.extend(["## 4. Stakeholder Sign-Offs", f"- Status: **{r['status']}** (`{r['completion_pct']}%` complete)", ""])

    decision = "NO_GO" if "NO_GO" in statuses else ("CONDITIONAL" if "CONDITIONAL" in statuses else "GO")
    sections.insert(2, f"**Decision: {decision}**")
    sections.insert(3, "")
    return {
        "train_id": train_id,
        "decision": decision,
        "sections_evaluated": len(statuses),
        "markdown": "\n".join(sections).strip() + "\n",
    }


_HANDLERS = {
    "validate_train_schedule": _validate_train_schedule,
    "audit_cherry_picks": _audit_cherry_picks,
    "evaluate_bake_criteria": _evaluate_bake_criteria,
    "check_go_nogo_signoffs": _check_go_nogo_signoffs,
    "render_train_brief": _render_train_brief,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool call by name with JSON-serializable arguments."""
    handler = _HANDLERS.get(name)
    if handler is None:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
    try:
        result = handler(args if args is not None else {})
    except (TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool/--args."""
    parser = argparse.ArgumentParser(prog="release-train-kit")
    parser.add_argument("--list-tools", action="store_true")
    parser.add_argument("--tool")
    parser.add_argument("--args", default="{}")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(ns.tool, payload)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
