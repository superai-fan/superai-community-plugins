"""Offline ISO/IEC 27001:2022 Annex A control-to-evidence and SoA mapper."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-iso27001-gap-map"

THEMES = ("organizational", "people", "physical", "technological")

ANNEX_CONTROLS: tuple[dict[str, Any], ...] = (
    {"id": "A.5.1", "theme": "organizational", "weight": 5, "core": True, "title": "Policies for information security", "evidence_hint": "approved security policy suite"},
    {"id": "A.5.7", "theme": "organizational", "weight": 3, "core": False, "title": "Threat intelligence", "evidence_hint": "threat feed triage log"},
    {"id": "A.5.15", "theme": "organizational", "weight": 5, "core": True, "title": "Access control", "evidence_hint": "RBAC policy and access review"},
    {"id": "A.5.19", "theme": "organizational", "weight": 4, "core": False, "title": "Information security in supplier relationships", "evidence_hint": "vendor risk assessments"},
    {"id": "A.5.24", "theme": "organizational", "weight": 5, "core": True, "title": "Incident management planning and preparation", "evidence_hint": "incident response playbook and drill"},
    {"id": "A.5.30", "theme": "organizational", "weight": 4, "core": False, "title": "ICT readiness for business continuity", "evidence_hint": "BCP/DR test report"},
    {"id": "A.6.1", "theme": "people", "weight": 3, "core": False, "title": "Screening", "evidence_hint": "HR screening checklist"},
    {"id": "A.6.3", "theme": "people", "weight": 4, "core": True, "title": "Information security awareness and training", "evidence_hint": "annual training completion log"},
    {"id": "A.6.5", "theme": "people", "weight": 4, "core": True, "title": "Responsibilities after termination or change", "evidence_hint": "offboarding revocation records"},
    {"id": "A.7.1", "theme": "physical", "weight": 3, "core": False, "title": "Physical security perimeters", "evidence_hint": "office access badge policy"},
    {"id": "A.7.4", "theme": "physical", "weight": 3, "core": False, "title": "Physical security monitoring", "evidence_hint": "facility monitoring logs"},
    {"id": "A.8.2", "theme": "technological", "weight": 5, "core": True, "title": "Privileged access rights", "evidence_hint": "PAM review and JIT grant logs"},
    {"id": "A.8.5", "theme": "technological", "weight": 5, "core": True, "title": "Secure authentication", "evidence_hint": "MFA enforcement report"},
    {"id": "A.8.8", "theme": "technological", "weight": 5, "core": True, "title": "Management of technical vulnerabilities", "evidence_hint": "scan reports and SLA closure"},
    {"id": "A.8.15", "theme": "technological", "weight": 4, "core": True, "title": "Logging", "evidence_hint": "centralized immutable log config"},
    {"id": "A.8.24", "theme": "technological", "weight": 5, "core": True, "title": "Use of cryptography", "evidence_hint": "encryption standard and KMS inventory"},
)

TOOL_SPEC = [
    {
        "name": "list_annex_controls",
        "description": "List built-in ISO 27001:2022 Annex A controls filtered by theme.",
        "input_schema": {
            "type": "object",
            "properties": {
                "theme": {"type": "string"},
                "core_only": {"type": "boolean"},
            },
        },
    },
    {
        "name": "build_soa",
        "description": "Build a Statement of Applicability (SoA) merging provided entries with Annex A catalog.",
        "input_schema": {
            "type": "object",
            "properties": {
                "entries": {"type": "array", "items": {"type": "object"}},
                "themes": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["entries"],
        },
    },
    {
        "name": "audit_exclusions",
        "description": "Audit excluded controls for missing justifications or unwarranted core exclusions.",
        "input_schema": {
            "type": "object",
            "properties": {
                "entries": {"type": "array", "items": {"type": "object"}},
                "min_justification_len": {"type": "integer"},
            },
            "required": ["entries"],
        },
    },
    {
        "name": "compute_isms_readiness",
        "description": "Compute weighted ISMS audit-readiness score overall and per Annex A theme.",
        "input_schema": {
            "type": "object",
            "properties": {
                "entries": {"type": "array", "items": {"type": "object"}},
                "themes": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["entries"],
        },
    },
    {
        "name": "render_soa_markdown",
        "description": "Render the generated Statement of Applicability as a structured Markdown table.",
        "input_schema": {
            "type": "object",
            "properties": {
                "entries": {"type": "array", "items": {"type": "object"}},
                "themes": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["entries"],
        },
    },
]


def _select_controls(themes: list[str] | None, core_only: bool = False) -> list[dict[str, Any]]:
    if themes:
        norm = [str(t).strip().lower() for t in themes if str(t).strip()]
        for t in norm:
            if t not in THEMES:
                raise ValueError(f"Unknown theme '{t}'. Expected one of {list(THEMES)}.")
    else:
        norm = list(THEMES)
    return [dict(c) for c in ANNEX_CONTROLS if c["theme"] in norm and (not core_only or c["core"])]


def list_annex_controls(args: dict[str, Any]) -> dict[str, Any]:
    theme = str(args.get("theme") or "all").strip().lower()
    core_only = bool(args.get("core_only", False))
    items = _select_controls(None if theme == "all" else [theme], core_only=core_only)
    return {"theme": theme, "count": len(items), "controls": items}


def build_soa(args: dict[str, Any]) -> dict[str, Any]:
    entries = args.get("entries")
    if not isinstance(entries, list):
        raise ValueError("'entries' must be a list of objects.")
    controls = _select_controls(args.get("themes"))
    entry_map: dict[str, dict[str, Any]] = {}
    for ev in entries:
        if isinstance(ev, dict) and ev.get("control_id"):
            entry_map[str(ev["control_id"]).strip().upper()] = ev

    rows: list[dict[str, Any]] = []
    summary = {"applicable": 0, "excluded": 0, "implemented_with_evidence": 0, "missing_evidence": 0, "not_implemented": 0, "invalid_exclusions": 0}
    for ctrl in controls:
        cid = ctrl["id"]
        rec = entry_map.get(cid, {})
        applicable = bool(rec.get("applicable", True))
        implemented = bool(rec.get("implemented", False)) if applicable else False
        ev_list = [str(e).strip() for e in (rec.get("evidence") or []) if str(e).strip()]
        just = str(rec.get("justification") or "").strip()
        owner = str(rec.get("owner") or "unassigned").strip()

        if not applicable:
            summary["excluded"] += 1
            if len(just) < 12 or ctrl["core"]:
                status = "invalid_exclusion"
                summary["invalid_exclusions"] += 1
            else:
                status = "excluded"
        else:
            summary["applicable"] += 1
            if implemented and ev_list:
                status = "ready"
                summary["implemented_with_evidence"] += 1
            elif implemented and not ev_list:
                status = "missing_evidence"
                summary["missing_evidence"] += 1
            else:
                status = "not_implemented"
                summary["not_implemented"] += 1

        rows.append({
            "control_id": cid,
            "theme": ctrl["theme"],
            "title": ctrl["title"],
            "core": ctrl["core"],
            "weight": ctrl["weight"],
            "applicable": applicable,
            "implemented": implemented,
            "evidence_count": len(ev_list),
            "evidence": ev_list,
            "owner": owner,
            "justification": just or None,
            "status": status,
            "evidence_hint": ctrl["evidence_hint"],
        })

    return {
        "total_controls": len(rows),
        "summary": summary,
        "rows": rows,
    }


def audit_exclusions(args: dict[str, Any]) -> dict[str, Any]:
    entries = args.get("entries")
    if not isinstance(entries, list):
        raise ValueError("'entries' must be a list of objects.")
    min_len = int(args.get("min_justification_len", 12))
    ctrl_map = {c["id"]: c for c in ANNEX_CONTROLS}

    issues: list[dict[str, Any]] = []
    excluded_count = 0
    for ev in entries:
        if not isinstance(ev, dict) or ev.get("applicable", True) is not False:
            continue
        excluded_count += 1
        cid = str(ev.get("control_id") or "").strip().upper()
        just = str(ev.get("justification") or "").strip()
        ctrl = ctrl_map.get(cid)
        if ctrl and ctrl["core"]:
            issues.append({"control_id": cid, "code": "CORE_CONTROL_EXCLUDED", "severity": "critical", "message": f"Core control {cid} ({ctrl['title']}) generally cannot be excluded."})
        if len(just) < min_len:
            issues.append({"control_id": cid, "code": "WEAK_JUSTIFICATION", "severity": "high", "message": f"Exclusion justification length {len(just)} < {min_len} chars."})

    return {
        "excluded_count": excluded_count,
        "issue_count": len(issues),
        "compliant": len(issues) == 0,
        "issues": issues,
    }


def compute_isms_readiness(args: dict[str, Any]) -> dict[str, Any]:
    soa = build_soa(args)
    factor = {"ready": 1.0, "missing_evidence": 0.45, "not_implemented": 0.0, "invalid_exclusion": 0.0}

    total_w = 0.0
    earned_w = 0.0
    by_theme: dict[str, dict[str, float]] = {}
    for row in soa["rows"]:
        if row["status"] == "excluded":
            continue
        w = float(row["weight"])
        e = w * factor.get(row["status"], 0.0)
        total_w += w
        earned_w += e
        b = by_theme.setdefault(row["theme"], {"earned": 0.0, "total": 0.0, "gaps": 0.0})
        b["earned"] += e
        b["total"] += w
        if row["status"] != "ready":
            b["gaps"] += 1.0

    overall = round((earned_w / total_w) * 100.0, 2) if total_w > 0 else 100.0
    theme_scores = {
        t: {"score": round((v["earned"] / v["total"]) * 100.0, 2) if v["total"] else 100.0, "gap_count": int(v["gaps"])}
        for t, v in sorted(by_theme.items())
    }
    grade = "A" if overall >= 90 else "B" if overall >= 80 else "C" if overall >= 65 else "D" if overall >= 50 else "F"
    return {
        "overall_score": overall,
        "grade": grade,
        "certification_ready": overall >= 85.0 and soa["summary"]["invalid_exclusions"] == 0,
        "summary": soa["summary"],
        "theme_scores": theme_scores,
    }


def render_soa_markdown(args: dict[str, Any]) -> dict[str, Any]:
    soa = build_soa(args)
    lines = [
        "| Control | Theme | Applicable | Implemented | Evidence | Status |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for r in soa["rows"]:
        lines.append(
            f"| {r['control_id']} | {r['theme']} | {'Yes' if r['applicable'] else 'No'} | "
            f"{'Yes' if r['implemented'] else 'No'} | {r['evidence_count']} | {r['status']} |"
        )
    return {
        "row_count": len(soa["rows"]),
        "markdown": "\n".join(lines),
    }


_HANDLERS = {
    "list_annex_controls": list_annex_controls,
    "build_soa": build_soa,
    "audit_exclusions": audit_exclusions,
    "compute_isms_readiness": compute_isms_readiness,
    "render_soa_markdown": render_soa_markdown,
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
    parser = argparse.ArgumentParser(description="ISO 27001:2022 Annex A and SoA mapper CLI.")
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
