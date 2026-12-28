"""Offline PCI-DSS v4.0 CDE segmentation, scope-reduction, and SAQ auditor."""

from __future__ import annotations

import argparse
from collections import deque
import json
import sys
from typing import Any

PLUGIN_ID = "superai-pci-dss-scope-map"

REQUIRED_COMP_FIELDS = ("constraint", "objective", "definition", "risk_addressed", "maintenance_plan")

SAQ_CHECKS = (
    ("tls_1_2_plus", 20),
    ("mfa_admin", 20),
    ("segmentation_tested", 15),
    ("waf_enabled", 15),
    ("quarterly_asv_scan", 15),
    ("immutable_audit_logs", 15),
)

TOOL_SPEC = [
    {
        "name": "classify_cde_scope",
        "description": "Classify assets into cde, connected_to, security_impacting, or out_of_scope zones.",
        "input_schema": {
            "type": "object",
            "properties": {
                "assets": {"type": "array", "items": {"type": "object"}},
                "flows": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["assets", "flows"],
        },
    },
    {
        "name": "audit_segmentation_flows",
        "description": "Audit data flows entering or leaving the CDE for plaintext, broad ports, or missing controls.",
        "input_schema": {
            "type": "object",
            "properties": {
                "assets": {"type": "array", "items": {"type": "object"}},
                "flows": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["assets", "flows"],
        },
    },
    {
        "name": "validate_compensating_control",
        "description": "Validate completeness of a PCI-DSS v4.0 compensating control worksheet entry.",
        "input_schema": {
            "type": "object",
            "properties": {
                "control": {"type": "object"},
            },
            "required": ["control"],
        },
    },
    {
        "name": "assess_saq_readiness",
        "description": "Determine likely SAQ eligibility and compute a weighted readiness score.",
        "input_schema": {
            "type": "object",
            "properties": {
                "stores_chd": {"type": "boolean"},
                "uses_redirect_iframe_only": {"type": "boolean"},
                "controls": {"type": "object"},
            },
        },
    },
    {
        "name": "suggest_scope_reduction",
        "description": "Identify boundary flows whose tokenization or removal shrinks in-scope asset count most.",
        "input_schema": {
            "type": "object",
            "properties": {
                "assets": {"type": "array", "items": {"type": "object"}},
                "flows": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["assets", "flows"],
        },
    },
]


def _classify(assets: list[dict[str, Any]], flows: list[dict[str, Any]]) -> dict[str, str]:
    cde: set[str] = set()
    sec_imp: set[str] = set()
    all_ids: set[str] = set()

    for a in assets:
        if not isinstance(a, dict) or not a.get("id"):
            continue
        aid = str(a["id"])
        all_ids.add(aid)
        if a.get("stores_chd") or a.get("processes_chd") or a.get("transmits_chd"):
            cde.add(aid)
        elif a.get("security_impacting"):
            sec_imp.add(aid)

    adj: dict[str, set[str]] = {}
    for fl in flows:
        if not isinstance(fl, dict):
            continue
        if fl.get("tokenized_boundary") is True:
            continue
        src = str(fl.get("source") or "")
        dst = str(fl.get("target") or "")
        if not src or not dst:
            continue
        all_ids.update((src, dst))
        adj.setdefault(src, set()).add(dst)
        adj.setdefault(dst, set()).add(src)

    connected: set[str] = set()
    q: deque[str] = deque(cde)
    visited = set(cde)
    while q:
        curr = q.popleft()
        for nxt in adj.get(curr, set()):
            if nxt not in visited:
                visited.add(nxt)
                connected.add(nxt)
                q.append(nxt)

    result: dict[str, str] = {}
    for aid in sorted(all_ids):
        if aid in cde:
            result[aid] = "cde"
        elif aid in connected:
            result[aid] = "connected_to"
        elif aid in sec_imp:
            result[aid] = "security_impacting"
        else:
            result[aid] = "out_of_scope"
    return result


def classify_cde_scope(args: dict[str, Any]) -> dict[str, Any]:
    assets = args.get("assets")
    flows = args.get("flows")
    if not isinstance(assets, list) or not isinstance(flows, list):
        raise ValueError("'assets' and 'flows' must be lists.")
    zones = _classify(assets, flows)
    counts = {"cde": 0, "connected_to": 0, "security_impacting": 0, "out_of_scope": 0}
    for z in zones.values():
        counts[z] += 1
    in_scope = counts["cde"] + counts["connected_to"] + counts["security_impacting"]
    return {
        "asset_count": len(zones),
        "in_scope_count": in_scope,
        "out_of_scope_count": counts["out_of_scope"],
        "zone_counts": counts,
        "classifications": zones,
    }


def audit_segmentation_flows(args: dict[str, Any]) -> dict[str, Any]:
    assets = args.get("assets")
    flows = args.get("flows")
    if not isinstance(assets, list) or not isinstance(flows, list):
        raise ValueError("'assets' and 'flows' must be lists.")
    zones = _classify(assets, flows)
    findings: list[dict[str, Any]] = []

    for idx, fl in enumerate(flows):
        if not isinstance(fl, dict):
            continue
        src = str(fl.get("source") or "")
        dst = str(fl.get("target") or "")
        touches_cde = zones.get(src) == "cde" or zones.get(dst) == "cde"
        if not touches_cde:
            continue
        if fl.get("encrypted", False) is False:
            findings.append({"flow_index": idx, "source": src, "target": dst, "code": "UNENCRYPTED_CDE_FLOW", "severity": "critical", "message": "Flow touching CDE must be strongly encrypted in transit."})
        if fl.get("firewall_enforced", True) is False:
            findings.append({"flow_index": idx, "source": src, "target": dst, "code": "UNSEGMENTED_BOUNDARY", "severity": "high", "message": "Flow lacks explicit firewall/segmentation enforcement."})
        if fl.get("business_justified", True) is False:
            findings.append({"flow_index": idx, "source": src, "target": dst, "code": "UNDOCUMENTED_CDE_FLOW", "severity": "medium", "message": "CDE flow lacks documented business justification."})
        if str(fl.get("port") or "") in ("*", "any", "all"):
            findings.append({"flow_index": idx, "source": src, "target": dst, "code": "WILDCARD_PORT_CDE", "severity": "high", "message": "CDE boundary rule must restrict explicit ports."})

    high_or_crit = sum(1 for f in findings if f["severity"] in ("critical", "high"))
    return {
        "flow_count": len(flows),
        "finding_count": len(findings),
        "high_or_critical_count": high_or_crit,
        "compliant": high_or_crit == 0,
        "findings": findings,
    }


def validate_compensating_control(args: dict[str, Any]) -> dict[str, Any]:
    ctrl = args.get("control")
    if not isinstance(ctrl, dict):
        raise ValueError("'control' must be a JSON object.")
    missing = [f for f in REQUIRED_COMP_FIELDS if len(str(ctrl.get(f) or "").strip()) < 10]
    validated_by_assessor = bool(ctrl.get("assessor_validated", False))
    issues = [f"Field '{m}' is missing or too brief (< 10 chars)." for m in missing]
    if not validated_by_assessor:
        issues.append("Compensating control should record independent assessor validation.")
    return {
        "control_id": str(ctrl.get("id") or "unnamed"),
        "missing_fields": missing,
        "valid": len(missing) == 0,
        "assessor_validated": validated_by_assessor,
        "issues": issues,
    }


def assess_saq_readiness(args: dict[str, Any]) -> dict[str, Any]:
    stores_chd = bool(args.get("stores_chd", False))
    redirect_only = bool(args.get("uses_redirect_iframe_only", False))
    controls = args.get("controls") or {}
    if not isinstance(controls, dict):
        raise ValueError("'controls' must be a JSON object.")

    if stores_chd:
        saq = "SAQ-D"
    elif redirect_only:
        saq = "SAQ-A"
    else:
        saq = "SAQ-A-EP"

    earned = 0
    total = sum(w for _, w in SAQ_CHECKS)
    gaps = []
    for key, weight in SAQ_CHECKS:
        if controls.get(key, False):
            earned += weight
        else:
            gaps.append({"control": key, "weight": weight})

    score = round((earned / total) * 100.0, 2) if total else 0.0
    return {
        "recommended_saq": saq,
        "readiness_score": score,
        "ready": score >= 85.0,
        "missing_controls": gaps,
    }


def suggest_scope_reduction(args: dict[str, Any]) -> dict[str, Any]:
    assets = args.get("assets")
    flows = args.get("flows")
    if not isinstance(assets, list) or not isinstance(flows, list):
        raise ValueError("'assets' and 'flows' must be lists.")
    base = classify_cde_scope({"assets": assets, "flows": flows})
    base_in = base["in_scope_count"]

    candidates = []
    for idx, fl in enumerate(flows):
        if not isinstance(fl, dict) or fl.get("tokenized_boundary") is True:
            continue
        mod_flows = [dict(f) for f in flows]
        mod_flows[idx]["tokenized_boundary"] = True
        sim = classify_cde_scope({"assets": assets, "flows": mod_flows})
        saved = base_in - sim["in_scope_count"]
        if saved > 0:
            candidates.append({
                "flow_index": idx,
                "source": str(fl.get("source") or ""),
                "target": str(fl.get("target") or ""),
                "assets_removed_from_scope": saved,
                "new_in_scope_count": sim["in_scope_count"],
                "action": "Introduce tokenization proxy or isolate boundary via strict deny-by-default firewall.",
            })

    candidates.sort(key=lambda c: (-c["assets_removed_from_scope"], c["flow_index"]))
    return {
        "baseline_in_scope": base_in,
        "candidate_count": len(candidates),
        "suggestions": candidates,
    }


_HANDLERS = {
    "classify_cde_scope": classify_cde_scope,
    "audit_segmentation_flows": audit_segmentation_flows,
    "validate_compensating_control": validate_compensating_control,
    "assess_saq_readiness": assess_saq_readiness,
    "suggest_scope_reduction": suggest_scope_reduction,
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
    parser = argparse.ArgumentParser(description="PCI-DSS v4.0 CDE segmentation auditor CLI.")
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
