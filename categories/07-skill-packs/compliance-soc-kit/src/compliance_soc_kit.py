"""Offline SOC 2 and ISO 27001 audit-evidence and readiness review toolkit."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-compliance-soc-kit"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_scope_and_owners",
        "description": "Audit system inventory, subprocessors, observation window, and control owners.",
        "input_schema": {
            "type": "object",
            "properties": {
                "system_inventory_complete": {"type": "boolean"},
                "subprocessors_listed": {"type": "boolean"},
                "observation_window_defined": {"type": "boolean"},
                "controls_with_owners_pct": {"type": "number"},
                "management_assertion_drafted": {"type": "boolean"},
            },
            "required": [],
        },
    },
    {
        "name": "audit_evidence_automation",
        "description": "Score automated vs manual evidence, freshness, and timestamp integrity.",
        "input_schema": {
            "type": "object",
            "properties": {
                "controls": {"type": "array", "items": {"type": "object"}},
                "min_automation_pct": {"type": "number"},
            },
            "required": ["controls"],
        },
    },
    {
        "name": "audit_exceptions_waivers",
        "description": "Audit active policy exceptions for approval, compensating controls, and expiry.",
        "input_schema": {
            "type": "object",
            "properties": {
                "exceptions": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["exceptions"],
        },
    },
    {
        "name": "build_walkthrough_prep",
        "description": "Generate an auditor walkthrough prep checklist for SOC 2 or ISO 27001.",
        "input_schema": {
            "type": "object",
            "properties": {
                "framework": {"type": "string"},
            },
            "required": [],
        },
    },
    {
        "name": "render_compliance_review",
        "description": "Render a Markdown SOC 2 / ISO 27001 readiness review report.",
        "input_schema": {
            "type": "object",
            "properties": {
                "org_name": {"type": "string"},
                "scope": {"type": "object"},
                "evidence_controls": {"type": "array", "items": {"type": "object"}},
                "exceptions": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["org_name"],
        },
    },
]


def _audit_scope_and_owners(args: dict[str, Any]) -> dict[str, Any]:
    inv = bool(args.get("system_inventory_complete", False))
    subs = bool(args.get("subprocessors_listed", False))
    window = bool(args.get("observation_window_defined", False))
    owner_pct = float(args.get("controls_with_owners_pct", 0.0))
    assertion = bool(args.get("management_assertion_drafted", False))

    blockers: list[str] = []
    warnings: list[str] = []

    if not inv:
        blockers.append("Complete the in-scope production system and data-store inventory.")
    if not window:
        blockers.append("Define formal audit observation window dates before evidence collection.")
    if owner_pct < 100.0:
        blockers.append(f"Every in-scope control must have an assigned owner (currently {owner_pct}%).")
    if not subs:
        warnings.append("Document all in-scope third-party subprocessors and latest SOC/ISO reports.")
    if not assertion:
        warnings.append("Draft management assertion / SoA narrative ahead of auditor kickoff.")

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {"status": status, "controls_with_owners_pct": owner_pct, "blockers": blockers, "warnings": warnings}


def _audit_evidence_automation(args: dict[str, Any]) -> dict[str, Any]:
    controls = args.get("controls")
    if not isinstance(controls, list) or not controls:
        raise ValueError("controls must be a non-empty list")
    min_auto = float(args.get("min_automation_pct", 70.0))

    auto_n = 0
    fresh_n = 0
    ts_n = 0
    stale_ids: list[str] = []
    untrusted_ids: list[str] = []

    for c in controls:
        if not isinstance(c, dict) or not c.get("id"):
            raise ValueError("each control requires an id")
        cid = str(c["id"]).strip()
        if bool(c.get("automated", False)):
            auto_n += 1
        if bool(c.get("fresh", False)):
            fresh_n += 1
        else:
            stale_ids.append(cid)
        if bool(c.get("timestamped", False)):
            ts_n += 1
        else:
            untrusted_ids.append(cid)

    total = len(controls)
    auto_pct = round((auto_n / total) * 100.0, 1)
    fresh_pct = round((fresh_n / total) * 100.0, 1)
    ts_pct = round((ts_n / total) * 100.0, 1)

    blockers: list[str] = []
    warnings: list[str] = []
    if stale_ids:
        blockers.append(f"Stale or missing evidence on control(s): {', '.join(stale_ids)}.")
    if untrusted_ids:
        warnings.append(f"Add immutable timestamps/source metadata for: {', '.join(untrusted_ids)}.")
    if auto_pct < min_auto:
        warnings.append(f"Automation rate ({auto_pct}%) is below target ({min_auto}%).")

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {
        "status": status,
        "total_controls": total,
        "automation_pct": auto_pct,
        "freshness_pct": fresh_pct,
        "timestamped_pct": ts_pct,
        "blockers": blockers,
        "warnings": warnings,
    }


def _audit_exceptions_waivers(args: dict[str, Any]) -> dict[str, Any]:
    exceptions = args.get("exceptions")
    if not isinstance(exceptions, list):
        raise ValueError("exceptions must be a list")

    blockers: list[str] = []
    warnings: list[str] = []
    for ex in exceptions:
        if not isinstance(ex, dict) or not ex.get("id"):
            raise ValueError("each exception requires an id")
        eid = str(ex["id"]).strip()
        approved = bool(ex.get("approved", False))
        comp = str(ex.get("compensating_control", "")).strip()
        expired = bool(ex.get("expired", False))
        has_expiry = bool(ex.get("has_expiry_date", True))

        if not approved:
            blockers.append(f"Exception '{eid}' lacks documented executive/security approval.")
        if expired:
            blockers.append(f"Exception '{eid}' is expired; remediate or formally renew before audit.")
        if not comp:
            warnings.append(f"Exception '{eid}' should specify a compensating_control.")
        if not has_expiry:
            warnings.append(f"Exception '{eid}' lacks a hard expiry date.")

    status = "BLOCKED" if blockers else ("CONDITIONAL" if warnings else "READY")
    return {"status": status, "total_exceptions": len(exceptions), "blockers": blockers, "warnings": warnings}


def _build_walkthrough_prep(args: dict[str, Any]) -> dict[str, Any]:
    fw = str(args.get("framework", "soc2_type2")).strip().lower()
    items = [
        {"id": "W1", "item": "Stage full population exports (PR merges, access grants, incidents) for sampling."},
        {"id": "W2", "item": "Verify control owners rehearsed live screen-share demos of key workflows."},
        {"id": "W3", "item": "Ensure screenshots show full clock/date, URL/source, and query filters."},
        {"id": "W4", "item": "Confirm change-management tickets link approval -> review -> deployment."},
    ]
    if fw == "iso27001":
        items.append({"id": "W5", "item": "Prepare latest Statement of Applicability (SoA), risk register, and internal audit minutes."})
    else:
        items.append({"id": "W5", "item": "Prepare system description, subprocessor matrix, and CUEC mappings."})
    return {"framework": fw, "total_items": len(items), "items": items}


def _render_compliance_review(args: dict[str, Any]) -> dict[str, Any]:
    name = str(args.get("org_name", "")).strip()
    if not name:
        raise ValueError("org_name is required")

    sections: list[str] = [f"# SOC 2 / ISO 27001 Readiness Review: {name}", ""]
    statuses: list[str] = []

    if isinstance(args.get("scope"), dict):
        r = _audit_scope_and_owners(args["scope"])
        statuses.append(r["status"])
        sections.extend(["## 1. Scope & Control Owners", f"- Status: **{r['status']}** (owners `{r['controls_with_owners_pct']}%`)", ""])
    if args.get("evidence_controls"):
        r = _audit_evidence_automation({"controls": args["evidence_controls"]})
        statuses.append(r["status"])
        sections.extend(["## 2. Evidence Automation", f"- Status: **{r['status']}** (auto `{r['automation_pct']}%`, fresh `{r['freshness_pct']}%`)", ""])
    if args.get("exceptions") is not None:
        r = _audit_exceptions_waivers({"exceptions": args["exceptions"]})
        statuses.append(r["status"])
        sections.extend(["## 3. Exceptions & Waivers", f"- Status: **{r['status']}** (`{r['total_exceptions']}` exceptions)", ""])

    gate = "BLOCKED" if "BLOCKED" in statuses else ("CONDITIONAL" if "CONDITIONAL" in statuses else "READY")
    sections.insert(2, f"**Overall Gate: {gate}**")
    sections.insert(3, "")
    return {
        "org_name": name,
        "gate_status": gate,
        "sections_evaluated": len(statuses),
        "markdown": "\n".join(sections).strip() + "\n",
    }


_HANDLERS = {
    "audit_scope_and_owners": _audit_scope_and_owners,
    "audit_evidence_automation": _audit_evidence_automation,
    "audit_exceptions_waivers": _audit_exceptions_waivers,
    "build_walkthrough_prep": _build_walkthrough_prep,
    "render_compliance_review": _render_compliance_review,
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
    parser = argparse.ArgumentParser(prog="compliance-soc-kit")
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
