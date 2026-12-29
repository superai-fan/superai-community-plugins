"""Pure-stdlib zero-trust plugin compliance shield evaluator and SVG badge builder."""

from __future__ import annotations

import argparse
import html
import json
import sys
from typing import Any

PLUGIN_ID = "superai-trust-badge-audit"

_TIER_ORDER: dict[str, int] = {"pending": 0, "silver": 1, "gold": 2, "platinum": 3}
_TIER_STYLES: dict[str, dict[str, str]] = {
    "platinum": {"message": "Platinum Verified", "color": "platinum", "hex": "#4F46E5"},
    "gold": {"message": "Gold Verified", "color": "gold", "hex": "#D97706"},
    "silver": {"message": "Silver Verified", "color": "silver", "hex": "#64748B"},
    "pending": {"message": "Pending Review", "color": "amber", "hex": "#B91C1C"},
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "evaluate_trust_signals",
        "description": "Evaluate individual zero-trust gates and compute weighted compliance score (0-100).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "signals": {"type": "object"},
            },
            "required": ["signals"],
        },
    },
    {
        "name": "assign_trust_tier",
        "description": "Assign deterministic platinum, gold, silver, or pending tier with promotion blockers.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "plugin_id": {"type": "string"},
                "signals": {"type": "object"},
            },
            "required": ["plugin_id", "signals"],
        },
    },
    {
        "name": "build_badge_metadata",
        "description": "Emit SVG-ready badge metadata and safe escaped inline SVG shield snippet.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "plugin_id": {"type": "string"},
                "signals": {"type": "object"},
                "label": {"type": "string"},
            },
            "required": ["plugin_id", "signals"],
        },
    },
    {
        "name": "batch_audit_trust_tiers",
        "description": "Batch-evaluate plugin signal records and summarize trust tier distribution.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "records": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["records"],
        },
    },
    {
        "name": "diff_trust_snapshots",
        "description": "Compare previous vs current trust evaluation lists for upgrades and regressions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "previous": {"type": "array", "items": {"type": "object"}},
                "current": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["previous", "current"],
        },
    },
]


def evaluate_trust_signals(signals: dict[str, Any]) -> dict[str, Any]:
    """Evaluate zero-trust gates and calculate weighted score (0-100)."""
    if not isinstance(signals, dict):
        raise ValueError("signals must be an object")

    manifest_ok = bool(signals.get("manifest_14_keys", False))
    mit_ok = bool(signals.get("mit_license", False))
    stdlib_ok = bool(signals.get("pure_stdlib", False))
    zero_net = bool(signals.get("zero_network", False))
    red_findings = int(signals.get("red_findings", 0))
    yellow_findings = int(signals.get("yellow_findings", 0))
    tests_passed = int(signals.get("tests_passed", 0))
    tests_total = int(signals.get("tests_total", 0))
    effective_loc = int(signals.get("effective_loc", 0))
    bilingual_docs = bool(signals.get("bilingual_docs", False))

    if red_findings < 0 or yellow_findings < 0 or tests_passed < 0 or tests_total < 0 or effective_loc < 0:
        raise ValueError("Numeric signal counts must be non-negative")

    all_tests_pass = tests_total > 0 and tests_passed == tests_total
    gates = {
        "manifest_14_keys": manifest_ok,
        "mit_license": mit_ok,
        "pure_stdlib": stdlib_ok,
        "zero_network": zero_net,
        "zero_red": red_findings == 0,
        "tests_passing": all_tests_pass,
        "tests_ge_8": all_tests_pass and tests_total >= 8,
        "loc_floor": effective_loc >= 220,
        "loc_platinum": effective_loc >= 300,
        "bilingual_docs": bilingual_docs,
        "low_yellow": yellow_findings <= 1,
    }

    score = 0
    score += 15 if gates["manifest_14_keys"] else 0
    score += 10 if gates["mit_license"] else 0
    score += 10 if gates["pure_stdlib"] else 0
    score += 10 if gates["zero_network"] else 0
    score += 20 if gates["zero_red"] else 0
    score += 10 if gates["tests_passing"] else 0
    score += 5 if gates["tests_ge_8"] else 0
    score += 10 if gates["loc_floor"] else 0
    score += 5 if gates["bilingual_docs"] else 0
    score += 5 if gates["low_yellow"] else 0

    return {
        "score": min(100, score),
        "gates": gates,
        "failed_gates": sorted(k for k, v in gates.items() if not v),
    }


def assign_trust_tier(plugin_id: str, signals: dict[str, Any]) -> dict[str, Any]:
    """Assign deterministic zero-trust verification tier and promotion blockers."""
    ev = evaluate_trust_signals(signals)
    g = ev["gates"]
    blockers: list[str] = []

    hard_base = g["manifest_14_keys"] and g["mit_license"] and g["zero_red"] and g["tests_passing"]
    if not hard_base:
        tier = "pending"
        for key in ("manifest_14_keys", "mit_license", "zero_red", "tests_passing"):
            if not g[key]:
                blockers.append(f"required_for_silver:{key}")
    elif g["pure_stdlib"] and g["zero_network"] and g["loc_floor"] and g["bilingual_docs"] and g["tests_ge_8"]:
        if g["loc_platinum"] and g["low_yellow"]:
            tier = "platinum"
        else:
            tier = "gold"
            if not g["loc_platinum"]:
                blockers.append("for_platinum:effective_loc>=300")
            if not g["low_yellow"]:
                blockers.append("for_platinum:yellow_findings<=1")
    elif g["pure_stdlib"] and g["zero_network"] and g["loc_floor"]:
        tier = "gold"
        if not g["bilingual_docs"]:
            blockers.append("for_platinum:bilingual_docs")
        if not g["tests_ge_8"]:
            blockers.append("for_platinum:tests_ge_8")
    else:
        tier = "silver"
        for key in ("pure_stdlib", "zero_network", "loc_floor"):
            if not g[key]:
                blockers.append(f"for_gold:{key}")

    return {
        "plugin_id": str(plugin_id),
        "tier": tier,
        "score": ev["score"],
        "blockers": blockers,
        "gates": g,
    }


def build_badge_metadata(
    plugin_id: str,
    signals: dict[str, Any],
    label: str = "SuperAI Trust",
) -> dict[str, Any]:
    """Emit badge metadata and safe escaped inline SVG shield snippet."""
    assigned = assign_trust_tier(plugin_id, signals)
    style = _TIER_STYLES[assigned["tier"]]
    lbl = str(label).strip() or "SuperAI Trust"
    msg = style["message"]
    lbl_w = max(72, len(lbl) * 7 + 16)
    msg_w = max(92, len(msg) * 7 + 16)
    total_w = lbl_w + msg_w
    esc_lbl = html.escape(lbl)
    esc_msg = html.escape(msg)
    esc_alt = html.escape(f"{lbl}: {msg} ({assigned['score']}/100)")

    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{total_w}" height="22" role="img" aria-label="{esc_alt}">'
        f"<title>{esc_alt}</title>"
        f'<rect width="{lbl_w}" height="22" rx="4" fill="#1E293B"/>'
        f'<rect x="{lbl_w}" width="{msg_w}" height="22" rx="4" fill="{style["hex"]}"/>'
        f'<g fill="#FFFFFF" font-family="sans-serif" font-size="11" text-anchor="middle">'
        f'<text x="{lbl_w / 2:.1f}" y="15">{esc_lbl}</text>'
        f'<text x="{lbl_w + msg_w / 2:.1f}" y="15">{esc_msg}</text>'
        f"</g></svg>"
    )
    return {
        "plugin_id": assigned["plugin_id"],
        "tier": assigned["tier"],
        "score": assigned["score"],
        "label": lbl,
        "message": msg,
        "color": style["color"],
        "hex": style["hex"],
        "alt_text": f"{lbl}: {msg} ({assigned['score']}/100)",
        "blockers": assigned["blockers"],
        "svg_snippet": svg,
    }


def batch_audit_trust_tiers(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Batch-evaluate plugin records and aggregate tier counts."""
    if not isinstance(records, list):
        raise ValueError("records must be a list of objects")
    results: list[dict[str, Any]] = []
    counts = {"platinum": 0, "gold": 0, "silver": 0, "pending": 0}
    for rec in records:
        pid = str(rec.get("plugin_id") or rec.get("id") or "unknown")
        sigs = rec.get("signals") if isinstance(rec.get("signals"), dict) else rec
        assigned = assign_trust_tier(pid, sigs)
        counts[assigned["tier"]] += 1
        results.append(assigned)
    results.sort(key=lambda r: (-_TIER_ORDER[r["tier"]], -r["score"], r["plugin_id"]))
    return {
        "total": len(results),
        "tier_counts": counts,
        "results": results,
    }


def diff_trust_snapshots(previous: list[dict[str, Any]], current: list[dict[str, Any]]) -> dict[str, Any]:
    """Compare previous vs current trust evaluations for upgrades and downgrades."""
    if not isinstance(previous, list) or not isinstance(current, list):
        raise ValueError("previous and current must be lists")
    prev_map = {str(r["plugin_id"]): r for r in previous}
    curr_map = {str(r["plugin_id"]): r for r in current}

    upgraded: list[dict[str, str]] = []
    downgraded: list[dict[str, str]] = []
    unchanged: list[str] = []
    for pid in sorted(set(prev_map) & set(curr_map)):
        pt = str(prev_map[pid].get("tier", "pending"))
        ct = str(curr_map[pid].get("tier", "pending"))
        if _TIER_ORDER.get(ct, 0) > _TIER_ORDER.get(pt, 0):
            upgraded.append({"plugin_id": pid, "from": pt, "to": ct})
        elif _TIER_ORDER.get(ct, 0) < _TIER_ORDER.get(pt, 0):
            downgraded.append({"plugin_id": pid, "from": pt, "to": ct})
        else:
            unchanged.append(pid)

    return {
        "upgraded": upgraded,
        "downgraded": downgraded,
        "unchanged": unchanged,
        "added": sorted(set(curr_map) - set(prev_map)),
        "removed": sorted(set(prev_map) - set(curr_map)),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "evaluate_trust_signals":
            res = evaluate_trust_signals(args["signals"])
        elif tool_name == "assign_trust_tier":
            res = assign_trust_tier(str(args["plugin_id"]), args["signals"])
        elif tool_name == "build_badge_metadata":
            res = build_badge_metadata(
                str(args["plugin_id"]),
                args["signals"],
                label=str(args.get("label", "SuperAI Trust")),
            )
        elif tool_name == "batch_audit_trust_tiers":
            res = batch_audit_trust_tiers(args["records"])
        elif tool_name == "diff_trust_snapshots":
            res = diff_trust_snapshots(args["previous"], args["current"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Zero-trust badge compliance auditor")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, payload)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
