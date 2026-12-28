"""Offline HIPAA Security and Privacy Rule safeguard and BAA auditor."""

from __future__ import annotations

import argparse
from datetime import date, timedelta
import json
import sys
from typing import Any

PLUGIN_ID = "superai-hipaa-rule-audit"

REQUIRED_BAA_CLAUSES = (
    "permitted_uses",
    "safeguards",
    "breach_notice",
    "subcontractor_flowdown",
    "termination_return",
)

SAFEGUARDS: tuple[dict[str, Any], ...] = (
    {"id": "164.308(a)(1)(i)", "family": "administrative", "spec": "required", "weight": 5, "title": "Risk analysis of ePHI confidentiality, integrity, and availability"},
    {"id": "164.308(a)(1)(ii)(B)", "family": "administrative", "spec": "required", "weight": 5, "title": "Risk management measures reducing vulnerabilities"},
    {"id": "164.308(a)(3)", "family": "administrative", "spec": "addressable", "weight": 4, "title": "Workforce authorization and termination procedures"},
    {"id": "164.308(a)(5)", "family": "administrative", "spec": "addressable", "weight": 4, "title": "Security awareness and training program"},
    {"id": "164.308(a)(6)", "family": "administrative", "spec": "required", "weight": 5, "title": "Security incident response and reporting procedures"},
    {"id": "164.308(a)(7)", "family": "administrative", "spec": "required", "weight": 4, "title": "Contingency plan, data backup, and disaster recovery"},
    {"id": "164.310(a)(1)", "family": "physical", "spec": "addressable", "weight": 3, "title": "Facility access controls and visitor logs"},
    {"id": "164.310(c)", "family": "physical", "spec": "required", "weight": 3, "title": "Workstation physical security safeguards"},
    {"id": "164.310(d)(1)", "family": "physical", "spec": "required", "weight": 4, "title": "Device and media disposal and re-use controls"},
    {"id": "164.312(a)(1)", "family": "technical", "spec": "required", "weight": 5, "title": "Unique user IDs, emergency access, and auto logoff"},
    {"id": "164.312(a)(2)(iv)", "family": "technical", "spec": "addressable", "weight": 5, "title": "Encryption of ePHI at rest"},
    {"id": "164.312(b)", "family": "technical", "spec": "required", "weight": 5, "title": "Audit controls recording ePHI system activity"},
    {"id": "164.312(c)(1)", "family": "technical", "spec": "addressable", "weight": 4, "title": "Integrity controls preventing improper ePHI alteration"},
    {"id": "164.312(d)", "family": "technical", "spec": "required", "weight": 5, "title": "Person or entity authentication (MFA)"},
    {"id": "164.312(e)(2)(ii)", "family": "technical", "spec": "addressable", "weight": 5, "title": "Encryption of ePHI in transit"},
)

FAMILIES = ("administrative", "physical", "technical")

TOOL_SPEC = [
    {
        "name": "list_safeguards",
        "description": "List built-in HIPAA Security Rule safeguards filtered by family or spec type.",
        "input_schema": {
            "type": "object",
            "properties": {
                "family": {"type": "string"},
                "spec": {"type": "string"},
            },
        },
    },
    {
        "name": "evaluate_safeguards",
        "description": "Evaluate implemented HIPAA safeguards and validate addressable justifications.",
        "input_schema": {
            "type": "object",
            "properties": {
                "statuses": {"type": "array", "items": {"type": "object"}},
                "families": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["statuses"],
        },
    },
    {
        "name": "audit_baa_checklist",
        "description": "Audit vendor Business Associate Agreements (BAAs) for signature and required clauses.",
        "input_schema": {
            "type": "object",
            "properties": {
                "vendors": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["vendors"],
        },
    },
    {
        "name": "check_breach_notice",
        "description": "Evaluate HIPAA 60-day breach notification obligations and deadlines.",
        "input_schema": {
            "type": "object",
            "properties": {
                "discovered_at": {"type": "string"},
                "individuals_affected": {"type": "integer"},
                "as_of": {"type": "string"},
                "notified_individuals": {"type": "boolean"},
                "notified_regulator": {"type": "boolean"},
                "encrypted_safe_harbor": {"type": "boolean"},
            },
            "required": ["discovered_at", "individuals_affected"],
        },
    },
    {
        "name": "generate_gap_plan",
        "description": "Generate prioritized remediation roadmap for failing or unjustified HIPAA safeguards.",
        "input_schema": {
            "type": "object",
            "properties": {
                "statuses": {"type": "array", "items": {"type": "object"}},
                "families": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["statuses"],
        },
    },
]


def _select_safeguards(families: list[str] | None, spec: str = "all") -> list[dict[str, Any]]:
    if families:
        norm = [str(f).strip().lower() for f in families if str(f).strip()]
        for f in norm:
            if f not in FAMILIES:
                raise ValueError(f"Unknown family '{f}'. Expected one of {list(FAMILIES)}.")
    else:
        norm = list(FAMILIES)
    if spec not in ("all", "required", "addressable"):
        raise ValueError(f"Unknown spec '{spec}'.")
    return [dict(s) for s in SAFEGUARDS if s["family"] in norm and (spec == "all" or s["spec"] == spec)]


def list_safeguards(args: dict[str, Any]) -> dict[str, Any]:
    fam = str(args.get("family") or "all").strip().lower()
    spec = str(args.get("spec") or "all").strip().lower()
    items = _select_safeguards(None if fam == "all" else [fam], spec=spec)
    return {"family": fam, "spec": spec, "count": len(items), "safeguards": items}


def evaluate_safeguards(args: dict[str, Any]) -> dict[str, Any]:
    statuses = args.get("statuses")
    if not isinstance(statuses, list):
        raise ValueError("'statuses' must be a list of objects.")
    selected = _select_safeguards(args.get("families"))
    smap = {str(s["id"]).strip(): s for s in statuses if isinstance(s, dict) and s.get("id")}

    total_w = 0.0
    earned_w = 0.0
    results = []
    counts = {"compliant": 0, "equivalent_justified": 0, "gap": 0}
    for sg in selected:
        rec = smap.get(sg["id"], {})
        implemented = bool(rec.get("implemented", False))
        just = str(rec.get("justification") or "").strip()
        w = float(sg["weight"])
        total_w += w
        if implemented:
            state = "compliant"
            earned_w += w
        elif sg["spec"] == "addressable" and len(just) >= 15:
            state = "equivalent_justified"
            earned_w += w * 0.85
        else:
            state = "gap"
        counts[state] += 1
        results.append({
            "id": sg["id"],
            "family": sg["family"],
            "spec": sg["spec"],
            "weight": sg["weight"],
            "status": state,
            "title": sg["title"],
        })

    score = round((earned_w / total_w) * 100.0, 2) if total_w else 0.0
    return {
        "total_safeguards": len(results),
        "score": score,
        "counts": counts,
        "compliant": counts["gap"] == 0,
        "safeguards": results,
    }


def audit_baa_checklist(args: dict[str, Any]) -> dict[str, Any]:
    vendors = args.get("vendors")
    if not isinstance(vendors, list):
        raise ValueError("'vendors' must be a list of objects.")

    findings = []
    checked = 0
    for idx, v in enumerate(vendors):
        if not isinstance(v, dict):
            continue
        name = str(v.get("name") or f"vendor-{idx + 1}")
        if not v.get("handles_ephi", False):
            continue
        checked += 1
        if not v.get("signed", False):
            findings.append({"vendor": name, "code": "UNSIGNED_BAA", "severity": "critical", "message": "Vendor handles ePHI without a signed BAA."})
        clauses = {str(c).strip().lower() for c in (v.get("clauses") or [])}
        missing = [c for c in REQUIRED_BAA_CLAUSES if c not in clauses]
        if missing:
            findings.append({"vendor": name, "code": "MISSING_BAA_CLAUSES", "severity": "high", "message": f"Missing BAA clause(s): {', '.join(missing)}."})

    return {
        "ephi_vendor_count": checked,
        "finding_count": len(findings),
        "compliant": len(findings) == 0,
        "findings": findings,
    }


def check_breach_notice(args: dict[str, Any]) -> dict[str, Any]:
    raw_disc = str(args.get("discovered_at") or "").strip()[:10]
    try:
        disc = date.fromisoformat(raw_disc)
    except ValueError as exc:
        raise ValueError("Invalid 'discovered_at' ISO date.") from exc
    count = max(0, int(args.get("individuals_affected", 0)))
    as_of_raw = str(args.get("as_of") or "").strip()[:10]
    as_of = date.fromisoformat(as_of_raw) if as_of_raw else disc
    safe_harbor = bool(args.get("encrypted_safe_harbor", False))

    if safe_harbor:
        return {
            "reportable_breach": False,
            "reason": "Encryption safe harbor applies; no breach notice required.",
            "deadline": None,
            "immediate_regulator_notice": False,
            "media_notice_required": False,
        }

    deadline = disc + timedelta(days=60)
    days_remaining = (deadline - as_of).days
    large = count >= 500
    notified_ind = bool(args.get("notified_individuals", False))
    notified_reg = bool(args.get("notified_regulator", False))
    overdue = (days_remaining < 0) and (not notified_ind or (large and not notified_reg))

    return {
        "reportable_breach": True,
        "discovered_at": disc.isoformat(),
        "deadline": deadline.isoformat(),
        "days_remaining": days_remaining,
        "individuals_affected": count,
        "immediate_regulator_notice": large,
        "media_notice_required": large,
        "overdue": overdue,
    }


def generate_gap_plan(args: dict[str, Any]) -> dict[str, Any]:
    ev = evaluate_safeguards(args)
    gaps = [s for s in ev["safeguards"] if s["status"] == "gap"]
    gaps.sort(key=lambda g: (0 if g["spec"] == "required" else 1, -g["weight"], g["id"]))
    return {
        "current_score": ev["score"],
        "gap_count": len(gaps),
        "plan": [
            {
                "id": g["id"],
                "family": g["family"],
                "spec": g["spec"],
                "weight": g["weight"],
                "action": "Implement safeguard control." if g["spec"] == "required" else "Implement control or document equivalent alternative justification.",
            }
            for g in gaps
        ],
    }


_HANDLERS = {
    "list_safeguards": list_safeguards,
    "evaluate_safeguards": evaluate_safeguards,
    "audit_baa_checklist": audit_baa_checklist,
    "check_breach_notice": check_breach_notice,
    "generate_gap_plan": generate_gap_plan,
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
    parser = argparse.ArgumentParser(description="HIPAA Security & Privacy Rule auditor CLI.")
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
