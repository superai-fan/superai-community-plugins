"""Offline SOC 2 Type II Trust Services Criteria control-to-evidence mapper."""

from __future__ import annotations

import argparse
from datetime import date, datetime, timezone
import json
import sys
from typing import Any

PLUGIN_ID = "superai-soc2-control-map"

CRITERIA: tuple[dict[str, Any], ...] = (
    {"id": "CC1.1", "category": "security", "weight": 3, "min_samples": 1, "max_age_days": 365, "title": "Integrity and ethical values policy", "artifact_hint": "signed code of conduct"},
    {"id": "CC2.1", "category": "security", "weight": 3, "min_samples": 2, "max_age_days": 180, "title": "Internal security communication", "artifact_hint": "security policy updates"},
    {"id": "CC5.2", "category": "security", "weight": 4, "min_samples": 4, "max_age_days": 180, "title": "Control activities over technology", "artifact_hint": "change review records"},
    {"id": "CC6.1", "category": "security", "weight": 5, "min_samples": 10, "max_age_days": 90, "title": "Logical access controls and MFA", "artifact_hint": "IAM & access review export"},
    {"id": "CC6.2", "category": "security", "weight": 5, "min_samples": 5, "max_age_days": 90, "title": "Access provisioning and deprovisioning", "artifact_hint": "onboarding/offboarding tickets"},
    {"id": "CC7.2", "category": "security", "weight": 5, "min_samples": 4, "max_age_days": 90, "title": "Security event monitoring and alerting", "artifact_hint": "SIEM alert triage samples"},
    {"id": "CC8.1", "category": "security", "weight": 4, "min_samples": 10, "max_age_days": 90, "title": "Change management authorization and testing", "artifact_hint": "PR approval & CI logs"},
    {"id": "A1.1", "category": "availability", "weight": 4, "min_samples": 4, "max_age_days": 90, "title": "Capacity monitoring and thresholds", "artifact_hint": "capacity utilization report"},
    {"id": "A1.2", "category": "availability", "weight": 5, "min_samples": 1, "max_age_days": 180, "title": "Backup and recovery testing", "artifact_hint": "restore drill evidence"},
    {"id": "C1.1", "category": "confidentiality", "weight": 5, "min_samples": 2, "max_age_days": 180, "title": "Identification and encryption of confidential data", "artifact_hint": "data classification & KMS inventory"},
    {"id": "C1.2", "category": "confidentiality", "weight": 4, "min_samples": 2, "max_age_days": 180, "title": "Confidential data disposal", "artifact_hint": "retention purge logs"},
    {"id": "PI1.1", "category": "processing_integrity", "weight": 4, "min_samples": 4, "max_age_days": 90, "title": "Input validation and processing accuracy", "artifact_hint": "reconciliation & QA checks"},
    {"id": "PI1.3", "category": "processing_integrity", "weight": 4, "min_samples": 2, "max_age_days": 180, "title": "Output completeness and error handling", "artifact_hint": "exception monitoring logs"},
    {"id": "P2.1", "category": "privacy", "weight": 4, "min_samples": 1, "max_age_days": 365, "title": "Privacy notice and consent management", "artifact_hint": "published privacy policy"},
    {"id": "P4.2", "category": "privacy", "weight": 4, "min_samples": 2, "max_age_days": 180, "title": "Data subject deletion and access requests", "artifact_hint": "DSAR fulfillment log"},
)

VALID_CATEGORIES = ("security", "availability", "confidentiality", "processing_integrity", "privacy")

TOOL_SPEC = [
    {
        "name": "list_criteria",
        "description": "List built-in SOC 2 Trust Services Criteria filtered by category.",
        "input_schema": {
            "type": "object",
            "properties": {
                "category": {"type": "string"},
            },
        },
    },
    {
        "name": "map_evidence",
        "description": "Map evidence artifacts to SOC 2 controls and identify missing or under-sampled controls.",
        "input_schema": {
            "type": "object",
            "properties": {
                "evidence": {"type": "array", "items": {"type": "object"}},
                "categories": {"type": "array", "items": {"type": "string"}},
                "as_of": {"type": "string"},
            },
            "required": ["evidence"],
        },
    },
    {
        "name": "detect_stale_evidence",
        "description": "Detect evidence items whose review date exceeds control freshness limits.",
        "input_schema": {
            "type": "object",
            "properties": {
                "evidence": {"type": "array", "items": {"type": "object"}},
                "as_of": {"type": "string"},
                "default_max_age_days": {"type": "integer"},
            },
            "required": ["evidence"],
        },
    },
    {
        "name": "compute_readiness_score",
        "description": "Compute weighted SOC 2 Type II audit readiness score per category and overall.",
        "input_schema": {
            "type": "object",
            "properties": {
                "evidence": {"type": "array", "items": {"type": "object"}},
                "categories": {"type": "array", "items": {"type": "string"}},
                "as_of": {"type": "string"},
            },
            "required": ["evidence"],
        },
    },
    {
        "name": "generate_gap_checklist",
        "description": "Generate prioritized remediation checklist for missing, under-sampled, or stale SOC 2 controls.",
        "input_schema": {
            "type": "object",
            "properties": {
                "evidence": {"type": "array", "items": {"type": "object"}},
                "categories": {"type": "array", "items": {"type": "string"}},
                "as_of": {"type": "string"},
            },
            "required": ["evidence"],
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


def _select_criteria(categories: list[str] | None) -> list[dict[str, Any]]:
    if not categories:
        return [dict(c) for c in CRITERIA]
    norm = [str(x).strip().lower() for x in categories if str(x).strip()]
    for cat in norm:
        if cat not in VALID_CATEGORIES:
            raise ValueError(f"Unknown category '{cat}'. Expected one of {list(VALID_CATEGORIES)}.")
    return [dict(c) for c in CRITERIA if c["category"] in norm]


def list_criteria(args: dict[str, Any]) -> dict[str, Any]:
    cat = str(args.get("category") or "all").strip().lower()
    items = _select_criteria(None if cat == "all" else [cat])
    return {"category": cat, "count": len(items), "criteria": items}


def detect_stale_evidence(args: dict[str, Any]) -> dict[str, Any]:
    evidence = args.get("evidence")
    if not isinstance(evidence, list):
        raise ValueError("'evidence' must be a list of objects.")
    as_of = _parse_date(args.get("as_of")) if args.get("as_of") else datetime.now(timezone.utc).date()
    if as_of is None:
        raise ValueError("Invalid 'as_of' ISO date.")
    default_max = int(args.get("default_max_age_days", 90))
    crit_map = {c["id"]: c for c in CRITERIA}

    stale: list[dict[str, Any]] = []
    fresh_count = 0
    unknown_date_count = 0
    for idx, ev in enumerate(evidence):
        if not isinstance(ev, dict):
            continue
        eid = str(ev.get("id") or f"ev-{idx + 1}")
        cid = str(ev.get("control_id") or "").strip().upper()
        max_age = crit_map[cid]["max_age_days"] if cid in crit_map else default_max
        rev_date = _parse_date(ev.get("reviewed_at") or ev.get("collected_at"))
        if rev_date is None:
            unknown_date_count += 1
            stale.append({"evidence_id": eid, "control_id": cid, "reason": "missing_review_date", "age_days": None, "max_age_days": max_age})
            continue
        age_days = (as_of - rev_date).days
        if age_days > max_age:
            stale.append({"evidence_id": eid, "control_id": cid, "reason": "expired_review", "age_days": age_days, "max_age_days": max_age})
        else:
            fresh_count += 1

    return {
        "as_of": as_of.isoformat(),
        "total_evidence": len(evidence),
        "fresh_count": fresh_count,
        "stale_count": len(stale),
        "unknown_date_count": unknown_date_count,
        "stale_items": stale,
    }


def map_evidence(args: dict[str, Any]) -> dict[str, Any]:
    evidence = args.get("evidence")
    if not isinstance(evidence, list):
        raise ValueError("'evidence' must be a list of objects.")
    selected = _select_criteria(args.get("categories"))
    as_of = _parse_date(args.get("as_of")) if args.get("as_of") else datetime.now(timezone.utc).date()
    if as_of is None:
        raise ValueError("Invalid 'as_of' ISO date.")

    by_ctrl: dict[str, list[dict[str, Any]]] = {}
    orphan_evidence: list[str] = []
    valid_ids = {c["id"] for c in selected}
    for idx, ev in enumerate(evidence):
        if not isinstance(ev, dict):
            continue
        cid = str(ev.get("control_id") or "").strip().upper()
        if cid in valid_ids:
            by_ctrl.setdefault(cid, []).append(ev)
        else:
            orphan_evidence.append(str(ev.get("id") or f"ev-{idx + 1}"))

    mappings: list[dict[str, Any]] = []
    counts = {"satisfied": 0, "partial": 0, "stale": 0, "missing": 0}
    for c in selected:
        items = by_ctrl.get(c["id"], [])
        if not items:
            status = "missing"
            samples = 0
            fresh_items = 0
        else:
            samples = sum(max(1, int(it.get("samples", 1))) for it in items)
            fresh_items = 0
            for it in items:
                rd = _parse_date(it.get("reviewed_at") or it.get("collected_at"))
                if rd is not None and (as_of - rd).days <= c["max_age_days"]:
                    fresh_items += 1
            if fresh_items == 0:
                status = "stale"
            elif samples >= c["min_samples"]:
                status = "satisfied"
            else:
                status = "partial"
        counts[status] += 1
        mappings.append({
            "control_id": c["id"],
            "category": c["category"],
            "weight": c["weight"],
            "status": status,
            "evidence_count": len(items),
            "fresh_count": fresh_items,
            "samples": samples,
            "min_samples": c["min_samples"],
            "title": c["title"],
            "artifact_hint": c["artifact_hint"],
        })

    return {
        "as_of": as_of.isoformat(),
        "total_controls": len(mappings),
        "status_counts": counts,
        "orphan_evidence_ids": orphan_evidence,
        "mappings": mappings,
    }


def compute_readiness_score(args: dict[str, Any]) -> dict[str, Any]:
    mapped = map_evidence(args)
    status_factor = {"satisfied": 1.0, "partial": 0.55, "stale": 0.25, "missing": 0.0}

    total_w = 0.0
    earned_w = 0.0
    by_cat: dict[str, dict[str, float]] = {}
    for m in mapped["mappings"]:
        w = float(m["weight"])
        e = w * status_factor[m["status"]]
        total_w += w
        earned_w += e
        bucket = by_cat.setdefault(m["category"], {"earned": 0.0, "total": 0.0, "gaps": 0.0})
        bucket["earned"] += e
        bucket["total"] += w
        if m["status"] != "satisfied":
            bucket["gaps"] += 1.0

    overall = round((earned_w / total_w) * 100.0, 2) if total_w > 0 else 0.0
    cat_scores = {
        cat: {
            "score": round((vals["earned"] / vals["total"]) * 100.0, 2) if vals["total"] else 0.0,
            "gap_count": int(vals["gaps"]),
        }
        for cat, vals in sorted(by_cat.items())
    }
    grade = "A" if overall >= 90 else "B" if overall >= 80 else "C" if overall >= 65 else "D" if overall >= 50 else "F"
    return {
        "as_of": mapped["as_of"],
        "overall_score": overall,
        "grade": grade,
        "audit_ready": overall >= 85.0 and mapped["status_counts"]["missing"] == 0,
        "status_counts": mapped["status_counts"],
        "category_scores": cat_scores,
    }


def generate_gap_checklist(args: dict[str, Any]) -> dict[str, Any]:
    mapped = map_evidence(args)
    priority_rank = {"missing": 0, "stale": 1, "partial": 2}
    gaps = [m for m in mapped["mappings"] if m["status"] != "satisfied"]
    gaps.sort(key=lambda m: (priority_rank[m["status"]], -m["weight"], m["control_id"]))

    items = []
    for g in gaps:
        if g["status"] == "missing":
            action = f"Collect initial evidence ({g['artifact_hint']}) with >= {g['min_samples']} sample(s)."
        elif g["status"] == "stale":
            action = f"Refresh and re-review evidence ({g['artifact_hint']}) before audit fieldwork."
        else:
            action = f"Add {g['min_samples'] - g['samples']} additional sample(s) to meet Type II sampling."
        items.append({
            "control_id": g["control_id"],
            "category": g["category"],
            "status": g["status"],
            "weight": g["weight"],
            "title": g["title"],
            "action": action,
        })
    return {
        "as_of": mapped["as_of"],
        "gap_count": len(items),
        "checklist": items,
    }


_HANDLERS = {
    "list_criteria": list_criteria,
    "map_evidence": map_evidence,
    "detect_stale_evidence": detect_stale_evidence,
    "compute_readiness_score": compute_readiness_score,
    "generate_gap_checklist": generate_gap_checklist,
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
    parser = argparse.ArgumentParser(description="SOC 2 Type II control-to-evidence mapper CLI.")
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
