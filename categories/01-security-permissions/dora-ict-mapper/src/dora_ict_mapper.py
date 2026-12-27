"""Offline EU DORA ICT operational-resilience and concentration-risk mapper."""

from __future__ import annotations

import argparse
from collections import defaultdict
from datetime import datetime, timedelta, timezone
import json
import sys
from typing import Any

PLUGIN_ID = "superai-dora-ict-mapper"

PILLARS = ("risk_management", "incident_reporting", "resilience_testing", "third_party_risk", "information_sharing")

DORA_CONTROLS: tuple[dict[str, Any], ...] = (
    {"id": "DORA-RM-1", "pillar": "risk_management", "weight": 5, "title": "Board-approved ICT risk-management framework"},
    {"id": "DORA-RM-2", "pillar": "risk_management", "weight": 5, "title": "Asset inventory and business-impact dependency map"},
    {"id": "DORA-RM-3", "pillar": "risk_management", "weight": 4, "title": "Continuous anomaly detection and backup recovery drills"},
    {"id": "DORA-IR-1", "pillar": "incident_reporting", "weight": 5, "title": "Major ICT incident classification criteria implemented"},
    {"id": "DORA-IR-2", "pillar": "incident_reporting", "weight": 5, "title": "Initial, intermediate, and final authority reporting templates"},
    {"id": "DORA-RT-1", "pillar": "resilience_testing", "weight": 4, "title": "Annual basic ICT resilience and failover testing"},
    {"id": "DORA-RT-2", "pillar": "resilience_testing", "weight": 5, "title": "Threat-Led Penetration Testing (TLPT) every 3 years"},
    {"id": "DORA-TP-1", "pillar": "third_party_risk", "weight": 5, "title": "Complete register of critical ICT third-party providers"},
    {"id": "DORA-TP-2", "pillar": "third_party_risk", "weight": 5, "title": "Exit strategies and substitution plans for critical vendors"},
    {"id": "DORA-IS-1", "pillar": "information_sharing", "weight": 3, "title": "Trusted cyber threat-intelligence sharing participation"},
)

TOOL_SPEC = [
    {
        "name": "list_dora_controls",
        "description": "List built-in EU DORA controls filtered by pillar.",
        "input_schema": {
            "type": "object",
            "properties": {
                "pillar": {"type": "string"},
            },
        },
    },
    {
        "name": "evaluate_dora_posture",
        "description": "Score overall and per-pillar EU DORA operational resilience readiness.",
        "input_schema": {
            "type": "object",
            "properties": {
                "implemented_ids": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["implemented_ids"],
        },
    },
    {
        "name": "check_incident_timeline",
        "description": "Compute DORA initial, intermediate, and final major incident reporting deadlines.",
        "input_schema": {
            "type": "object",
            "properties": {
                "classified_at": {"type": "string"},
                "as_of": {"type": "string"},
                "initial_sent": {"type": "boolean"},
                "intermediate_sent": {"type": "boolean"},
                "final_sent": {"type": "boolean"},
            },
            "required": ["classified_at"],
        },
    },
    {
        "name": "analyze_concentration_risk",
        "description": "Measure third-party ICT provider share, HHI concentration index, and exit-plan gaps.",
        "input_schema": {
            "type": "object",
            "properties": {
                "functions": {"type": "array", "items": {"type": "object"}},
                "single_vendor_threshold": {"type": "number"},
            },
            "required": ["functions"],
        },
    },
    {
        "name": "audit_testing_schedule",
        "description": "Audit annual resilience tests and 3-year TLPT schedules across critical services.",
        "input_schema": {
            "type": "object",
            "properties": {
                "services": {"type": "array", "items": {"type": "object"}},
                "as_of_year": {"type": "integer"},
            },
            "required": ["services"],
        },
    },
]


def _parse_iso(raw: str) -> datetime:
    text = raw.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    dt = datetime.fromisoformat(text)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def list_dora_controls(args: dict[str, Any]) -> dict[str, Any]:
    pillar = str(args.get("pillar") or "all").strip().lower()
    if pillar != "all" and pillar not in PILLARS:
        raise ValueError(f"Unknown pillar '{pillar}'. Expected one of {list(PILLARS)}.")
    items = [dict(c) for c in DORA_CONTROLS if pillar == "all" or c["pillar"] == pillar]
    return {"pillar": pillar, "count": len(items), "controls": items}


def evaluate_dora_posture(args: dict[str, Any]) -> dict[str, Any]:
    impl = args.get("implemented_ids")
    if not isinstance(impl, list):
        raise ValueError("'implemented_ids' must be a list of control IDs.")
    impl_set = {str(x).strip().upper() for x in impl}

    by_pillar: dict[str, dict[str, float]] = {p: {"earned": 0.0, "total": 0.0} for p in PILLARS}
    missing = []
    total_w = 0.0
    earned_w = 0.0

    for c in DORA_CONTROLS:
        w = float(c["weight"])
        total_w += w
        by_pillar[c["pillar"]]["total"] += w
        if c["id"] in impl_set:
            earned_w += w
            by_pillar[c["pillar"]]["earned"] += w
        else:
            missing.append({"id": c["id"], "pillar": c["pillar"], "weight": c["weight"], "title": c["title"]})

    overall = round((earned_w / total_w) * 100.0, 2) if total_w else 0.0
    pillar_scores = {
        p: round((v["earned"] / v["total"]) * 100.0, 2) if v["total"] else 0.0
        for p, v in by_pillar.items()
    }
    return {
        "overall_score": overall,
        "ready": overall >= 85.0,
        "missing_count": len(missing),
        "pillar_scores": pillar_scores,
        "missing_controls": missing,
    }


def check_incident_timeline(args: dict[str, Any]) -> dict[str, Any]:
    raw_cls = args.get("classified_at")
    if not isinstance(raw_cls, str) or not raw_cls.strip():
        raise ValueError("'classified_at' must be an ISO timestamp string.")
    cls_dt = _parse_iso(raw_cls)
    as_of = _parse_iso(str(args["as_of"])) if args.get("as_of") else cls_dt

    initial_due = cls_dt + timedelta(hours=4)
    inter_due = cls_dt + timedelta(hours=72)
    final_due = cls_dt + timedelta(days=30)

    breaches = []
    if not args.get("initial_sent", False) and as_of > initial_due:
        breaches.append("initial_notification_overdue")
    if not args.get("intermediate_sent", False) and as_of > inter_due:
        breaches.append("intermediate_report_overdue")
    if not args.get("final_sent", False) and as_of > final_due:
        breaches.append("final_report_overdue")

    return {
        "classified_at": cls_dt.isoformat(),
        "as_of": as_of.isoformat(),
        "initial_due": initial_due.isoformat(),
        "intermediate_due": inter_due.isoformat(),
        "final_due": final_due.isoformat(),
        "breaches": breaches,
        "sla_compliant": len(breaches) == 0,
    }


def analyze_concentration_risk(args: dict[str, Any]) -> dict[str, Any]:
    functions = args.get("functions")
    if not isinstance(functions, list) or not functions:
        raise ValueError("'functions' must be a non-empty list of objects.")
    thresh = float(args.get("single_vendor_threshold", 0.5))

    provider_share: dict[str, float] = defaultdict(float)
    provider_critical: dict[str, int] = defaultdict(int)
    missing_exit: list[str] = []

    for fn in functions:
        if not isinstance(fn, dict):
            continue
        prov = str(fn.get("provider") or "unknown").strip().lower()
        share = max(0.0, float(fn.get("spend_share", 1.0 / len(functions))))
        provider_share[prov] += share
        if fn.get("critical", False):
            provider_critical[prov] += 1
            if not fn.get("has_exit_plan", True):
                missing_exit.append(str(fn.get("function") or prov))

    total_share = sum(provider_share.values()) or 1.0
    norm_shares = {p: round(v / total_share, 4) for p, v in sorted(provider_share.items())}
    hhi = round(sum((s * 100.0) ** 2 for s in norm_shares.values()), 1)
    concentrated = [p for p, s in norm_shares.items() if s >= thresh]
    level = "high" if (hhi >= 2500 or concentrated) else ("moderate" if hhi >= 1500 else "low")

    return {
        "provider_count": len(norm_shares),
        "provider_shares": norm_shares,
        "hhi": hhi,
        "concentration_level": level,
        "concentrated_providers": concentrated,
        "critical_without_exit_plan": missing_exit,
    }


def audit_testing_schedule(args: dict[str, Any]) -> dict[str, Any]:
    services = args.get("services")
    if not isinstance(services, list):
        raise ValueError("'services' must be a list of objects.")
    year = int(args.get("as_of_year", 2026))

    findings = []
    for idx, svc in enumerate(services):
        if not isinstance(svc, dict):
            continue
        name = str(svc.get("name") or f"svc-{idx + 1}")
        last_basic = svc.get("last_basic_test_year")
        if not isinstance(last_basic, int) or (year - last_basic) > 1:
            findings.append({"service": name, "code": "BASIC_TEST_OVERDUE", "severity": "high", "message": "Annual basic resilience test overdue."})
        if svc.get("critical", False):
            last_tlpt = svc.get("last_tlpt_year")
            if not isinstance(last_tlpt, int) or (year - last_tlpt) > 3:
                findings.append({"service": name, "code": "TLPT_OVERDUE", "severity": "critical", "message": "Critical service TLPT exceeds 3-year cadence."})

    return {
        "as_of_year": year,
        "service_count": len(services),
        "finding_count": len(findings),
        "compliant": len(findings) == 0,
        "findings": findings,
    }


_HANDLERS = {
    "list_dora_controls": list_dora_controls,
    "evaluate_dora_posture": evaluate_dora_posture,
    "check_incident_timeline": check_incident_timeline,
    "analyze_concentration_risk": analyze_concentration_risk,
    "audit_testing_schedule": audit_testing_schedule,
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
    parser = argparse.ArgumentParser(description="EU DORA ICT resilience mapper CLI.")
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
