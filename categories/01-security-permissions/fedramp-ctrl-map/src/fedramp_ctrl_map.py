"""Offline FedRAMP Low/Moderate/High NIST 800-53 baseline and POA&M mapper."""

from __future__ import annotations

import argparse
from datetime import date, datetime, timedelta, timezone
import json
import sys
from typing import Any

PLUGIN_ID = "superai-fedramp-ctrl-map"

IMPACT_RANK = {"low": 1, "moderate": 2, "high": 3}
POAM_SLA_DAYS = {"high": 30, "moderate": 90, "low": 180}

CONTROLS: tuple[dict[str, Any], ...] = (
    {"id": "AC-2", "family": "AC", "min_level": "low", "weight": 5, "title": "Account Management"},
    {"id": "AC-3", "family": "AC", "min_level": "low", "weight": 5, "title": "Access Enforcement"},
    {"id": "AC-6", "family": "AC", "min_level": "moderate", "weight": 5, "title": "Least Privilege"},
    {"id": "AC-4", "family": "AC", "min_level": "high", "weight": 5, "title": "Information Flow Enforcement"},
    {"id": "AU-2", "family": "AU", "min_level": "low", "weight": 4, "title": "Event Logging"},
    {"id": "AU-9", "family": "AU", "min_level": "moderate", "weight": 4, "title": "Protection of Audit Information"},
    {"id": "CM-2", "family": "CM", "min_level": "low", "weight": 4, "title": "Baseline Configuration"},
    {"id": "CM-6", "family": "CM", "min_level": "moderate", "weight": 4, "title": "Configuration Settings"},
    {"id": "IA-2", "family": "IA", "min_level": "low", "weight": 5, "title": "Identification and Authentication (MFA)"},
    {"id": "IA-5", "family": "IA", "min_level": "moderate", "weight": 4, "title": "Authenticator Management"},
    {"id": "IR-4", "family": "IR", "min_level": "low", "weight": 4, "title": "Incident Handling"},
    {"id": "IR-6", "family": "IR", "min_level": "moderate", "weight": 4, "title": "Incident Reporting"},
    {"id": "RA-5", "family": "RA", "min_level": "low", "weight": 5, "title": "Vulnerability Monitoring and Scanning"},
    {"id": "SC-7", "family": "SC", "min_level": "low", "weight": 5, "title": "Boundary Protection"},
    {"id": "SC-12", "family": "SC", "min_level": "moderate", "weight": 4, "title": "Cryptographic Key Establishment"},
    {"id": "SC-28", "family": "SC", "min_level": "high", "weight": 5, "title": "Protection of Information at Rest"},
    {"id": "SI-2", "family": "SI", "min_level": "low", "weight": 5, "title": "Flaw Remediation"},
    {"id": "SI-4", "family": "SI", "min_level": "high", "weight": 5, "title": "System Monitoring"},
)

TOOL_SPEC = [
    {
        "name": "list_baseline_controls",
        "description": "List NIST 800-53 controls included in a FedRAMP Low, Moderate, or High baseline.",
        "input_schema": {
            "type": "object",
            "properties": {
                "impact_level": {"type": "string"},
                "family": {"type": "string"},
            },
        },
    },
    {
        "name": "map_ssp_controls",
        "description": "Map SSP control implementation records and evidence against a FedRAMP baseline.",
        "input_schema": {
            "type": "object",
            "properties": {
                "impact_level": {"type": "string"},
                "controls": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["controls"],
        },
    },
    {
        "name": "evaluate_poam_slas",
        "description": "Evaluate FedRAMP POA&M remediation deadlines (30/90/180 days) and overdue breaches.",
        "input_schema": {
            "type": "object",
            "properties": {
                "items": {"type": "array", "items": {"type": "object"}},
                "as_of": {"type": "string"},
            },
            "required": ["items"],
        },
    },
    {
        "name": "compute_ato_readiness",
        "description": "Compute composite FedRAMP ATO readiness score from SSP controls and POA&M status.",
        "input_schema": {
            "type": "object",
            "properties": {
                "impact_level": {"type": "string"},
                "controls": {"type": "array", "items": {"type": "object"}},
                "poam_items": {"type": "array", "items": {"type": "object"}},
                "as_of": {"type": "string"},
            },
            "required": ["controls"],
        },
    },
    {
        "name": "render_ssp_summary",
        "description": "Render family-level FedRAMP SSP implementation summary as a Markdown table.",
        "input_schema": {
            "type": "object",
            "properties": {
                "impact_level": {"type": "string"},
                "controls": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["controls"],
        },
    },
]


def _parse_date(raw: Any) -> date | None:
    if not raw or not isinstance(raw, str):
        return None
    try:
        return date.fromisoformat(raw.strip()[:10])
    except ValueError:
        return None


def _select_baseline(level: str | None, family: str | None = None) -> tuple[str, list[dict[str, Any]]]:
    lvl = str(level or "moderate").strip().lower()
    if lvl not in IMPACT_RANK:
        raise ValueError(f"Unknown impact_level '{lvl}'. Expected low, moderate, or high.")
    fam = str(family or "all").strip().upper()
    rank = IMPACT_RANK[lvl]
    selected = [
        dict(c) for c in CONTROLS
        if IMPACT_RANK[c["min_level"]] <= rank and (fam == "ALL" or c["family"] == fam)
    ]
    return lvl, selected


def list_baseline_controls(args: dict[str, Any]) -> dict[str, Any]:
    lvl, items = _select_baseline(args.get("impact_level"), args.get("family"))
    return {"impact_level": lvl, "count": len(items), "controls": items}


def map_ssp_controls(args: dict[str, Any]) -> dict[str, Any]:
    records = args.get("controls")
    if not isinstance(records, list):
        raise ValueError("'controls' must be a list of objects.")
    lvl, baseline = _select_baseline(args.get("impact_level"))
    rec_map = {str(r["id"]).strip().upper(): r for r in records if isinstance(r, dict) and r.get("id")}

    counts = {"implemented": 0, "inherited": 0, "planned": 0, "missing": 0}
    rows = []
    for c in baseline:
        rec = rec_map.get(c["id"], {})
        raw_st = str(rec.get("status") or "missing").strip().lower()
        ev = [str(e).strip() for e in (rec.get("evidence") or []) if str(e).strip()]
        if raw_st not in counts:
            raw_st = "missing"
        if raw_st == "implemented" and not ev:
            raw_st = "planned"
        counts[raw_st] += 1
        rows.append({
            "id": c["id"],
            "family": c["family"],
            "weight": c["weight"],
            "status": raw_st,
            "evidence_count": len(ev),
            "title": c["title"],
        })

    return {
        "impact_level": lvl,
        "total_controls": len(rows),
        "status_counts": counts,
        "rows": rows,
    }


def evaluate_poam_slas(args: dict[str, Any]) -> dict[str, Any]:
    items = args.get("items")
    if not isinstance(items, list):
        raise ValueError("'items' must be a list of objects.")
    as_of = _parse_date(args.get("as_of")) if args.get("as_of") else datetime.now(timezone.utc).date()
    if as_of is None:
        raise ValueError("Invalid 'as_of' ISO date.")

    evaluated = []
    overdue_count = 0
    overdue_high = 0
    for idx, it in enumerate(items):
        if not isinstance(it, dict):
            continue
        pid = str(it.get("id") or f"POAM-{idx + 1}")
        sev = str(it.get("severity") or "moderate").strip().lower()
        if sev not in POAM_SLA_DAYS:
            sev = "moderate"
        det = _parse_date(it.get("detected_at"))
        if det is None:
            raise ValueError(f"POA&M '{pid}' requires valid ISO detected_at date.")
        sla_days = POAM_SLA_DAYS[sev]
        due = det + timedelta(days=sla_days)
        status = str(it.get("status") or "open").strip().lower()
        deviation = bool(it.get("deviation_approved", False))
        remaining = (due - as_of).days
        is_overdue = status not in ("closed", "resolved", "risk_accepted") and not deviation and remaining < 0
        if is_overdue:
            overdue_count += 1
            if sev == "high":
                overdue_high += 1
        evaluated.append({
            "id": pid,
            "control_id": str(it.get("control_id") or ""),
            "severity": sev,
            "detected_at": det.isoformat(),
            "due_date": due.isoformat(),
            "days_remaining": remaining,
            "overdue": is_overdue,
            "deviation_approved": deviation,
            "status": status,
        })

    return {
        "as_of": as_of.isoformat(),
        "total_items": len(evaluated),
        "overdue_count": overdue_count,
        "overdue_high_count": overdue_high,
        "compliant": overdue_count == 0,
        "items": evaluated,
    }


def compute_ato_readiness(args: dict[str, Any]) -> dict[str, Any]:
    mapped = map_ssp_controls({"impact_level": args.get("impact_level"), "controls": args.get("controls")})
    poam = evaluate_poam_slas({"items": args.get("poam_items") or [], "as_of": args.get("as_of")})
    factors = {"implemented": 1.0, "inherited": 1.0, "planned": 0.4, "missing": 0.0}

    total_w = sum(r["weight"] for r in mapped["rows"])
    earned_w = sum(r["weight"] * factors[r["status"]] for r in mapped["rows"])
    ssp_score = (earned_w / total_w) * 100.0 if total_w else 0.0
    penalty = poam["overdue_high_count"] * 12.0 + (poam["overdue_count"] - poam["overdue_high_count"]) * 4.0
    final_score = round(max(0.0, ssp_score - penalty), 2)
    ready = final_score >= 85.0 and mapped["status_counts"]["missing"] == 0 and poam["overdue_high_count"] == 0

    return {
        "impact_level": mapped["impact_level"],
        "ssp_score": round(ssp_score, 2),
        "poam_penalty": round(penalty, 2),
        "ato_readiness_score": final_score,
        "ato_ready": ready,
        "status_counts": mapped["status_counts"],
        "overdue_poam_count": poam["overdue_count"],
    }


def render_ssp_summary(args: dict[str, Any]) -> dict[str, Any]:
    mapped = map_ssp_controls(args)
    by_fam: dict[str, dict[str, int]] = {}
    for r in mapped["rows"]:
        b = by_fam.setdefault(r["family"], {"total": 0, "done": 0})
        b["total"] += 1
        if r["status"] in ("implemented", "inherited"):
            b["done"] += 1

    lines = [
        f"FedRAMP Baseline: **{mapped['impact_level'].upper()}**",
        "",
        "| Family | Ready | Total | Coverage |",
        "| --- | --- | --- | --- |",
    ]
    for fam in sorted(by_fam.keys()):
        b = by_fam[fam]
        pct = round((b["done"] / b["total"]) * 100.0, 1) if b["total"] else 0.0
        lines.append(f"| {fam} | {b['done']} | {b['total']} | {pct}% |")
    return {"impact_level": mapped["impact_level"], "markdown": "\n".join(lines)}


_HANDLERS = {
    "list_baseline_controls": list_baseline_controls,
    "map_ssp_controls": map_ssp_controls,
    "evaluate_poam_slas": evaluate_poam_slas,
    "compute_ato_readiness": compute_ato_readiness,
    "render_ssp_summary": render_ssp_summary,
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
    parser = argparse.ArgumentParser(description="FedRAMP NIST 800-53 baseline mapper CLI.")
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
