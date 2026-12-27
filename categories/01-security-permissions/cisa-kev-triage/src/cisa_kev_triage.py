"""Offline CISA-KEV / EPSS / SSVC-style vulnerability prioritization matrix."""

from __future__ import annotations

import argparse
from datetime import date, datetime, timedelta, timezone
import json
import sys
from typing import Any

PLUGIN_ID = "superai-cisa-kev-triage"

EXPOSURE_MULT = {"internet": 1.35, "internal": 1.0, "isolated": 0.65}
CRIT_MULT = {"critical": 1.3, "high": 1.15, "medium": 1.0, "low": 0.75}
DEFAULT_SLA_DAYS = {"act": 3, "attend": 14, "track_star": 30, "track": 90}

TOOL_SPEC = [
    {
        "name": "prioritize_finding",
        "description": "Compute composite risk score, SSVC verdict, and SLA window for a single vulnerability.",
        "input_schema": {
            "type": "object",
            "properties": {
                "finding": {"type": "object"},
                "sla_days": {"type": "object"},
            },
            "required": ["finding"],
        },
    },
    {
        "name": "rank_vulnerability_queue",
        "description": "Score and rank a list of vulnerability findings into act/attend/track_star/track buckets.",
        "input_schema": {
            "type": "object",
            "properties": {
                "findings": {"type": "array", "items": {"type": "object"}},
                "sla_days": {"type": "object"},
            },
            "required": ["findings"],
        },
    },
    {
        "name": "evaluate_kev_slas",
        "description": "Track KEV remediation due dates and overdue breaches against an as_of ISO date.",
        "input_schema": {
            "type": "object",
            "properties": {
                "findings": {"type": "array", "items": {"type": "object"}},
                "as_of": {"type": "string"},
                "sla_days": {"type": "object"},
            },
            "required": ["findings"],
        },
    },
    {
        "name": "simulate_epss_cutoff",
        "description": "Sweep EPSS probability thresholds to measure queue reduction and KEV recall.",
        "input_schema": {
            "type": "object",
            "properties": {
                "findings": {"type": "array", "items": {"type": "object"}},
                "cutoffs": {"type": "array", "items": {"type": "number"}},
            },
            "required": ["findings"],
        },
    },
    {
        "name": "get_sla_policy",
        "description": "Return built-in SSVC decision SLA windows in days.",
        "input_schema": {"type": "object", "properties": {}},
    },
]


def _parse_date(raw: Any) -> date | None:
    if not raw or not isinstance(raw, str):
        return None
    try:
        return date.fromisoformat(raw.strip()[:10])
    except ValueError:
        return None


def _resolve_sla(override: Any) -> dict[str, int]:
    pol = dict(DEFAULT_SLA_DAYS)
    if isinstance(override, dict):
        for k, v in override.items():
            key = str(k).strip().lower()
            if key in pol and isinstance(v, (int, float)) and v >= 0:
                pol[key] = int(v)
    return pol


def prioritize_finding(args: dict[str, Any]) -> dict[str, Any]:
    f = args.get("finding")
    if not isinstance(f, dict):
        raise ValueError("'finding' must be a JSON object.")
    sla_pol = _resolve_sla(args.get("sla_days"))

    cve = str(f.get("cve") or "UNKNOWN").strip().upper()
    in_kev = bool(f.get("in_kev", False))
    ransomware = bool(f.get("known_ransomware", False))
    poc_public = bool(f.get("poc_available", False))
    epss = max(0.0, min(1.0, float(f.get("epss", 0.0))))
    cvss = max(0.0, min(10.0, float(f.get("cvss", 5.0))))
    exposure = str(f.get("exposure") or "internal").strip().lower()
    crit = str(f.get("asset_criticality") or "medium").strip().lower()
    exp_m = EXPOSURE_MULT.get(exposure, 1.0)
    crit_m = CRIT_MULT.get(crit, 1.0)

    # SSVC-inspired decision matrix
    if in_kev and (exposure == "internet" or crit in ("critical", "high") or ransomware):
        verdict = "act"
    elif in_kev or (epss >= 0.5 and exposure == "internet") or (poc_public and exposure == "internet" and cvss >= 8.0):
        verdict = "attend"
    elif epss >= 0.2 or cvss >= 8.5 or (poc_public and crit in ("critical", "high")):
        verdict = "track_star"
    else:
        verdict = "track"

    base = (cvss / 10.0) * 30.0 + epss * 40.0 + (25.0 if in_kev else 0.0) + (10.0 if ransomware else 0.0)
    priority_score = round(min(100.0, base * exp_m * crit_m), 2)
    return {
        "cve": cve,
        "ssvc_decision": verdict,
        "priority_score": priority_score,
        "sla_days": sla_pol[verdict],
        "in_kev": in_kev,
        "known_ransomware": ransomware,
        "epss": epss,
        "cvss": cvss,
        "exposure": exposure,
        "asset_criticality": crit,
    }


def rank_vulnerability_queue(args: dict[str, Any]) -> dict[str, Any]:
    findings = args.get("findings")
    if not isinstance(findings, list):
        raise ValueError("'findings' must be a list of objects.")
    sla_pol = _resolve_sla(args.get("sla_days"))

    verdict_rank = {"act": 0, "attend": 1, "track_star": 2, "track": 3}
    counts = {"act": 0, "attend": 0, "track_star": 0, "track": 0}
    queue = []
    for item in findings:
        if not isinstance(item, dict):
            continue
        res = prioritize_finding({"finding": item, "sla_days": sla_pol})
        counts[res["ssvc_decision"]] += 1
        queue.append(res)

    queue.sort(key=lambda r: (verdict_rank[r["ssvc_decision"]], -r["priority_score"], r["cve"]))
    total = len(queue)
    immediate = counts["act"] + counts["attend"]
    return {
        "total_findings": total,
        "decision_counts": counts,
        "immediate_action_count": immediate,
        "noise_filtered_pct": round(((total - immediate) / total) * 100.0, 2) if total else 0.0,
        "queue": queue,
    }


def evaluate_kev_slas(args: dict[str, Any]) -> dict[str, Any]:
    findings = args.get("findings")
    if not isinstance(findings, list):
        raise ValueError("'findings' must be a list of objects.")
    as_of = _parse_date(args.get("as_of")) if args.get("as_of") else datetime.now(timezone.utc).date()
    if as_of is None:
        raise ValueError("Invalid 'as_of' ISO date.")
    sla_pol = _resolve_sla(args.get("sla_days"))

    results = []
    overdue_count = 0
    for item in findings:
        if not isinstance(item, dict):
            continue
        pr = prioritize_finding({"finding": item, "sla_days": sla_pol})
        det = _parse_date(item.get("detected_at"))
        if det is None:
            continue
        explicit_due = _parse_date(item.get("kev_due_date"))
        sla_due = det + timedelta(days=pr["sla_days"])
        due = min(explicit_due, sla_due) if explicit_due else sla_due
        remaining = (due - as_of).days
        status = str(item.get("status") or "open").strip().lower()
        overdue = status not in ("patched", "closed", "mitigated") and remaining < 0
        if overdue:
            overdue_count += 1
        results.append({
            "cve": pr["cve"],
            "ssvc_decision": pr["ssvc_decision"],
            "in_kev": pr["in_kev"],
            "due_date": due.isoformat(),
            "days_remaining": remaining,
            "overdue": overdue,
            "status": status,
        })

    results.sort(key=lambda r: (0 if r["overdue"] else 1, r["days_remaining"], r["cve"]))
    return {
        "as_of": as_of.isoformat(),
        "evaluated_count": len(results),
        "overdue_count": overdue_count,
        "compliant": overdue_count == 0,
        "items": results,
    }


def simulate_epss_cutoff(args: dict[str, Any]) -> dict[str, Any]:
    findings = args.get("findings")
    if not isinstance(findings, list) or not findings:
        raise ValueError("'findings' must be a non-empty list.")
    raw_cuts = args.get("cutoffs")
    cutoffs = [float(c) for c in raw_cuts] if isinstance(raw_cuts, list) and raw_cuts else [0.05, 0.1, 0.25, 0.5, 0.75]

    total = len(findings)
    total_kev = sum(1 for f in findings if isinstance(f, dict) and f.get("in_kev"))
    sweep = []
    for cut in sorted(cutoffs):
        kept = [f for f in findings if isinstance(f, dict) and (float(f.get("epss", 0.0)) >= cut or f.get("in_kev"))]
        kept_no_kev = [f for f in findings if isinstance(f, dict) and float(f.get("epss", 0.0)) >= cut]
        kev_caught = sum(1 for f in kept_no_kev if f.get("in_kev"))
        sweep.append({
            "epss_cutoff": round(cut, 3),
            "retained_with_kev_override": len(kept),
            "queue_reduction_pct": round(((total - len(kept_no_kev)) / total) * 100.0, 2),
            "kev_recall_without_override": round((kev_caught / total_kev) * 100.0, 2) if total_kev else 100.0,
        })
    return {"total_findings": total, "total_kev": total_kev, "sweep": sweep}


def get_sla_policy(_args: dict[str, Any]) -> dict[str, Any]:
    return {"sla_days": dict(DEFAULT_SLA_DAYS)}


_HANDLERS = {
    "prioritize_finding": prioritize_finding,
    "rank_vulnerability_queue": rank_vulnerability_queue,
    "evaluate_kev_slas": evaluate_kev_slas,
    "simulate_epss_cutoff": simulate_epss_cutoff,
    "get_sla_policy": get_sla_policy,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    handler = _HANDLERS.get(name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {name}"}
    payload = {} if args is None else args
    if not isinstance(payload, dict):
        return {"ok": False, "error": "Tool arguments must be a JSON object."}
    try:
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": handler(payload)}
    except (ValueError, TypeError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="CISA-KEV and EPSS vulnerability triage CLI.")
    parser.add_argument("--list-tools", action="store_true", help="List available tools.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments object.")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.print_help(sys.stderr)
        return 2
    try:
        tool_args = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}, ensure_ascii=False))
        return 1
    response = handle_tool(parsed.tool, tool_args)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
