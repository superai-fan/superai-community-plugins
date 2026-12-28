"""Offline NIST CSF 2.0 maturity-tier mapper and gap roadmap generator."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-nist-csf-mapper"

FUNCTIONS = ("govern", "identify", "protect", "detect", "respond", "recover")

SUBCATEGORIES: tuple[dict[str, Any], ...] = (
    {"id": "GV.OC-01", "function": "govern", "weight": 4, "effort": "low", "title": "Organizational mission and risk context understood"},
    {"id": "GV.RM-01", "function": "govern", "weight": 5, "effort": "medium", "title": "Risk management objectives established and agreed"},
    {"id": "GV.SC-01", "function": "govern", "weight": 5, "effort": "medium", "title": "Cybersecurity supply-chain risk program established"},
    {"id": "ID.AM-01", "function": "identify", "weight": 5, "effort": "medium", "title": "Hardware and cloud asset inventories maintained"},
    {"id": "ID.AM-02", "function": "identify", "weight": 5, "effort": "medium", "title": "Software, API, and service inventories maintained"},
    {"id": "ID.RA-01", "function": "identify", "weight": 4, "effort": "medium", "title": "Vulnerabilities identified, validated, and recorded"},
    {"id": "PR.AA-01", "function": "protect", "weight": 5, "effort": "medium", "title": "Identities and credentials managed for authorized access"},
    {"id": "PR.DS-01", "function": "protect", "weight": 5, "effort": "high", "title": "Confidentiality and integrity of data at rest protected"},
    {"id": "PR.PS-01", "function": "protect", "weight": 4, "effort": "medium", "title": "Configuration management baselines established"},
    {"id": "DE.CM-01", "function": "detect", "weight": 5, "effort": "medium", "title": "Networks and cloud services continuously monitored"},
    {"id": "DE.AE-02", "function": "detect", "weight": 4, "effort": "medium", "title": "Potentially adverse events analyzed and correlated"},
    {"id": "RS.MA-01", "function": "respond", "weight": 5, "effort": "low", "title": "Incident response plan executed when triggered"},
    {"id": "RS.MI-01", "function": "respond", "weight": 4, "effort": "medium", "title": "Incidents contained to limit operational impact"},
    {"id": "RC.RP-01", "function": "recover", "weight": 5, "effort": "medium", "title": "Recovery plan executed during or after incidents"},
    {"id": "RC.CO-03", "function": "recover", "weight": 3, "effort": "low", "title": "Recovery activities communicated to stakeholders"},
)

TOOL_SPEC = [
    {
        "name": "list_subcategories",
        "description": "List built-in NIST CSF 2.0 subcategories filtered by core function.",
        "input_schema": {
            "type": "object",
            "properties": {
                "function": {"type": "string"},
            },
        },
    },
    {
        "name": "assess_maturity",
        "description": "Evaluate CSF 2.0 maturity tiers (0-4) per subcategory and function with evidence gating.",
        "input_schema": {
            "type": "object",
            "properties": {
                "assessments": {"type": "array", "items": {"type": "object"}},
                "require_evidence_above_tier": {"type": "integer"},
            },
            "required": ["assessments"],
        },
    },
    {
        "name": "generate_gap_roadmap",
        "description": "Compute prioritized remediation roadmap from current assessments to target maturity tiers.",
        "input_schema": {
            "type": "object",
            "properties": {
                "assessments": {"type": "array", "items": {"type": "object"}},
                "target_tier": {"type": "integer"},
                "target_overrides": {"type": "object"},
            },
            "required": ["assessments"],
        },
    },
    {
        "name": "compare_profiles",
        "description": "Compare previous and current CSF 2.0 assessment snapshots for improvements and regressions.",
        "input_schema": {
            "type": "object",
            "properties": {
                "previous": {"type": "array", "items": {"type": "object"}},
                "current": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["previous", "current"],
        },
    },
    {
        "name": "render_profile_markdown",
        "description": "Render function-level CSF 2.0 maturity summary as a Markdown table.",
        "input_schema": {
            "type": "object",
            "properties": {
                "assessments": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["assessments"],
        },
    },
]


def _tier_label(tier: float) -> str:
    if tier >= 3.5:
        return "Adaptive (Tier 4)"
    if tier >= 2.5:
        return "Repeatable (Tier 3)"
    if tier >= 1.5:
        return "Risk Informed (Tier 2)"
    if tier >= 0.5:
        return "Partial (Tier 1)"
    return "Not Implemented (Tier 0)"


def list_subcategories(args: dict[str, Any]) -> dict[str, Any]:
    fn = str(args.get("function") or "all").strip().lower()
    if fn != "all" and fn not in FUNCTIONS:
        raise ValueError(f"Unknown function '{fn}'. Expected one of {list(FUNCTIONS)}.")
    items = [dict(s) for s in SUBCATEGORIES if fn == "all" or s["function"] == fn]
    return {"function": fn, "count": len(items), "subcategories": items}


def assess_maturity(args: dict[str, Any]) -> dict[str, Any]:
    assessments = args.get("assessments")
    if not isinstance(assessments, list):
        raise ValueError("'assessments' must be a list of objects.")
    ev_gate = int(args.get("require_evidence_above_tier", 1))

    entry_map: dict[str, dict[str, Any]] = {}
    for rec in assessments:
        if isinstance(rec, dict) and rec.get("id"):
            entry_map[str(rec["id"]).strip().upper()] = rec

    items: list[dict[str, Any]] = []
    fn_accum: dict[str, list[tuple[float, float]]] = {fn: [] for fn in FUNCTIONS}
    downgraded = 0

    for sub in SUBCATEGORIES:
        sid = sub["id"]
        rec = entry_map.get(sid, {})
        reported = max(0, min(4, int(rec.get("tier", 0))))
        ev_list = [str(e).strip() for e in (rec.get("evidence") or []) if str(e).strip()]
        effective = reported
        capped = False
        if reported > ev_gate and not ev_list:
            effective = ev_gate
            capped = True
            downgraded += 1
        fn_accum[sub["function"]].append((float(effective), float(sub["weight"])))
        items.append({
            "id": sid,
            "function": sub["function"],
            "weight": sub["weight"],
            "effort": sub["effort"],
            "reported_tier": reported,
            "effective_tier": effective,
            "evidence_count": len(ev_list),
            "downgraded_for_missing_evidence": capped,
            "title": sub["title"],
        })

    fn_scores: dict[str, dict[str, Any]] = {}
    total_w = 0.0
    total_ws = 0.0
    for fn in FUNCTIONS:
        pairs = fn_accum[fn]
        w_sum = sum(w for _, w in pairs)
        ws = sum(t * w for t, w in pairs)
        avg = round(ws / w_sum, 2) if w_sum else 0.0
        total_w += w_sum
        total_ws += ws
        fn_scores[fn] = {"avg_tier": avg, "label": _tier_label(avg), "subcategory_count": len(pairs)}

    overall = round(total_ws / total_w, 2) if total_w else 0.0
    return {
        "overall_tier": overall,
        "overall_label": _tier_label(overall),
        "downgraded_count": downgraded,
        "function_scores": fn_scores,
        "subcategories": items,
    }


def generate_gap_roadmap(args: dict[str, Any]) -> dict[str, Any]:
    target_default = max(1, min(4, int(args.get("target_tier", 3))))
    overrides = args.get("target_overrides") or {}
    norm_ov = {str(k).strip().upper(): max(0, min(4, int(v))) for k, v in overrides.items()} if isinstance(overrides, dict) else {}

    cur = assess_maturity({"assessments": args.get("assessments")})
    effort_rank = {"low": 1, "medium": 2, "high": 3}
    gaps = []
    for sub in cur["subcategories"]:
        tgt = norm_ov.get(sub["id"], target_default)
        delta = tgt - sub["effective_tier"]
        if delta > 0:
            gaps.append({
                "id": sub["id"],
                "function": sub["function"],
                "current_tier": sub["effective_tier"],
                "target_tier": tgt,
                "gap": delta,
                "priority_score": delta * sub["weight"],
                "effort": sub["effort"],
                "needs_evidence": sub["downgraded_for_missing_evidence"],
                "title": sub["title"],
            })

    gaps.sort(key=lambda g: (-g["priority_score"], effort_rank.get(g["effort"], 2), g["id"]))
    return {
        "current_overall_tier": cur["overall_tier"],
        "target_tier": target_default,
        "gap_count": len(gaps),
        "roadmap": gaps,
    }


def compare_profiles(args: dict[str, Any]) -> dict[str, Any]:
    prev = assess_maturity({"assessments": args.get("previous")})
    curr = assess_maturity({"assessments": args.get("current")})
    pmap = {s["id"]: s["effective_tier"] for s in prev["subcategories"]}
    cmap = {s["id"]: s["effective_tier"] for s in curr["subcategories"]}

    improved = []
    regressed = []
    for sid in sorted(cmap.keys()):
        delta = cmap[sid] - pmap[sid]
        if delta > 0:
            improved.append({"id": sid, "from": pmap[sid], "to": cmap[sid], "delta": delta})
        elif delta < 0:
            regressed.append({"id": sid, "from": pmap[sid], "to": cmap[sid], "delta": delta})

    overall_delta = round(curr["overall_tier"] - prev["overall_tier"], 2)
    return {
        "previous_overall_tier": prev["overall_tier"],
        "current_overall_tier": curr["overall_tier"],
        "overall_delta": overall_delta,
        "status": "regressed" if regressed else ("improved" if overall_delta > 0 else "stable"),
        "improved": improved,
        "regressed": regressed,
    }


def render_profile_markdown(args: dict[str, Any]) -> dict[str, Any]:
    ev = assess_maturity(args)
    lines = [
        "| Function | Avg Tier | Maturity Label | Subcategories |",
        "| --- | --- | --- | --- |",
    ]
    for fn in FUNCTIONS:
        sc = ev["function_scores"][fn]
        lines.append(f"| {fn.title()} | {sc['avg_tier']:.2f} | {sc['label']} | {sc['subcategory_count']} |")
    lines.append(f"\nOverall: **{ev['overall_tier']:.2f}** — {ev['overall_label']}")
    return {"overall_tier": ev["overall_tier"], "markdown": "\n".join(lines)}


_HANDLERS = {
    "list_subcategories": list_subcategories,
    "assess_maturity": assess_maturity,
    "generate_gap_roadmap": generate_gap_roadmap,
    "compare_profiles": compare_profiles,
    "render_profile_markdown": render_profile_markdown,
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
    parser = argparse.ArgumentParser(description="NIST CSF 2.0 maturity mapper CLI.")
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
