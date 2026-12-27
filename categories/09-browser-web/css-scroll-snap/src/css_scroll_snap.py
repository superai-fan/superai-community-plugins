"""Offline CSS Scroll-Snap, position: sticky, and overscroll-behavior ergonomics linter."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-css-scroll-snap"

_COMMENT_RE = re.compile(r"/\*.*?\*/", re.DOTALL)
_RULE_RE = re.compile(r"([^{}@][^{}]*?)\{([^{}]*)\}", re.DOTALL)
_DECL_RE = re.compile(r"([a-zA-Z-]+)\s*:\s*([^;]+)")

_SCROLL_PROPS = {
    "scroll-snap-type",
    "scroll-snap-align",
    "scroll-snap-stop",
    "scroll-padding",
    "scroll-padding-top",
    "scroll-padding-bottom",
    "scroll-padding-left",
    "scroll-padding-right",
    "scroll-margin",
    "scroll-margin-top",
    "scroll-behavior",
    "overscroll-behavior",
    "overscroll-behavior-x",
    "overscroll-behavior-y",
    "overflow",
    "overflow-x",
    "overflow-y",
    "-webkit-overflow-scrolling",
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_scroll_rules",
        "description": "Extract CSS rules governing scroll-snap, sticky positioning, overflow, and overscroll behavior.",
        "inputSchema": {
            "type": "object",
            "properties": {"css": {"type": "string"}},
            "required": ["css"],
        },
    },
    {
        "name": "audit_scroll_snap",
        "description": "Validate scroll-snap-type containers, strictness, overflow scrolling, and snap children.",
        "inputSchema": {
            "type": "object",
            "properties": {"css": {"type": "string"}},
            "required": ["css"],
        },
    },
    {
        "name": "audit_sticky_traps",
        "description": "Detect position: sticky rules missing inset edges and potential overflow: hidden traps.",
        "inputSchema": {
            "type": "object",
            "properties": {"css": {"type": "string"}},
            "required": ["css"],
        },
    },
    {
        "name": "audit_overscroll_behavior",
        "description": "Check modal/drawer/panel scroll rules for overscroll-behavior containment and legacy properties.",
        "inputSchema": {
            "type": "object",
            "properties": {"css": {"type": "string"}},
            "required": ["css"],
        },
    },
    {
        "name": "scroll_snap_summary",
        "description": "Run combined scroll-snap, sticky, and overscroll ergonomics audits into a single report.",
        "inputSchema": {
            "type": "object",
            "properties": {"css": {"type": "string"}},
            "required": ["css"],
        },
    },
]


def _parse_rules(css: str) -> list[dict[str, Any]]:
    cleaned = _COMMENT_RE.sub("", css)
    rules: list[dict[str, Any]] = []
    for match in _RULE_RE.finditer(cleaned):
        selector = " ".join(match.group(1).split())
        if not selector or selector.startswith("@"):
            continue
        decls = {dm.group(1).strip().lower(): dm.group(2).strip().lower() for dm in _DECL_RE.finditer(match.group(2))}
        rules.append({"selector": selector, "decls": decls})
    return rules


def _extract_scroll_rules(args: dict[str, Any]) -> dict[str, Any]:
    css = args.get("css")
    if not isinstance(css, str):
        raise ValueError("css must be a string")
    rules = _parse_rules(css)
    matched: list[dict[str, Any]] = []
    for r in rules:
        d = r["decls"]
        is_sticky = d.get("position", "").replace("!important", "").strip() == "sticky"
        has_scroll = bool(set(d.keys()) & _SCROLL_PROPS)
        if is_sticky or has_scroll:
            matched.append({"selector": r["selector"], "declarations": d, "is_sticky": is_sticky})
    return {
        "rule_count": len(rules),
        "scroll_rule_count": len(matched),
        "rules": matched,
    }


def _audit_scroll_snap(args: dict[str, Any]) -> dict[str, Any]:
    css = args.get("css")
    if not isinstance(css, str):
        raise ValueError("css must be a string")
    rules = _parse_rules(css)
    findings: list[dict[str, Any]] = []
    penalty = 0

    snap_containers = [r for r in rules if "scroll-snap-type" in r["decls"] and r["decls"]["scroll-snap-type"] != "none"]
    snap_children = [r for r in rules if "scroll-snap-align" in r["decls"] and r["decls"]["scroll-snap-align"] != "none"]
    has_sticky_header = any(r["decls"].get("position") == "sticky" and "top" in r["decls"] for r in rules)
    has_scroll_padding_top = any(
        ("scroll-padding-top" in r["decls"] or "scroll-padding" in r["decls"]) for r in rules
    )

    for c in snap_containers:
        sel = c["selector"]
        d = c["decls"]
        snap_val = d["scroll-snap-type"]
        overflow_vals = " ".join(d.get(p, "") for p in ("overflow", "overflow-x", "overflow-y"))
        has_scroll_overflow = any(tok in overflow_vals for tok in ("auto", "scroll"))
        if not has_scroll_overflow and sel not in {"html", "body", ":root"}:
            findings.append({"code": "snap_missing_overflow_scroll", "severity": "high", "selector": sel, "message": "scroll-snap-type container lacks overflow: auto/scroll so snapping will not trigger."})
            penalty += 18
        if "mandatory" in snap_val and sel in {"html", "body", ":root"}:
            findings.append({"code": "root_mandatory_snap_hazard", "severity": "high", "selector": sel, "message": "mandatory scroll-snap on document root traps variable-height content; prefer proximity."})
            penalty += 20
        elif "mandatory" in snap_val and not any(p in d for p in ("scroll-padding", "scroll-padding-top", "scroll-padding-left")):
            findings.append({"code": "mandatory_snap_without_padding", "severity": "low", "selector": sel, "message": "Consider scroll-padding on mandatory snap containers to keep edges clear of overlays."})
            penalty += 5
        if "y" in snap_val.split() or "block" in snap_val.split() or "both" in snap_val.split():
            if has_sticky_header and not has_scroll_padding_top:
                findings.append({"code": "missing_scroll_padding_top", "severity": "medium", "selector": sel, "message": "Sticky top element detected with vertical snap container but no scroll-padding-top."})
                penalty += 10

    if snap_containers and not snap_children:
        findings.append({"code": "snap_container_without_align_children", "severity": "medium", "message": "Found scroll-snap-type container(s) but no child rule declaring scroll-snap-align."})
        penalty += 12

    for ch in snap_children:
        if ch["decls"].get("scroll-snap-stop") == "always" and ch["decls"].get("scroll-snap-align") == "none":
            findings.append({"code": "snap_stop_without_align", "severity": "low", "selector": ch["selector"], "message": "scroll-snap-stop: always has no effect without scroll-snap-align."})
            penalty += 4

    return {
        "snap_container_count": len(snap_containers),
        "snap_child_count": len(snap_children),
        "score": max(0, 100 - penalty),
        "finding_count": len(findings),
        "findings": findings,
    }


def _audit_sticky_traps(args: dict[str, Any]) -> dict[str, Any]:
    css = args.get("css")
    if not isinstance(css, str):
        raise ValueError("css must be a string")
    rules = _parse_rules(css)
    findings: list[dict[str, Any]] = []
    penalty = 0

    sticky_rules = [r for r in rules if r["decls"].get("position", "").replace("!important", "").strip() == "sticky"]
    overflow_hidden_rules = [
        r for r in rules if r["decls"].get("overflow") == "hidden" or r["decls"].get("overflow-y") == "hidden"
    ]
    has_scroll_margin = any("scroll-margin-top" in r["decls"] or "scroll-padding-top" in r["decls"] for r in rules)

    for st in sticky_rules:
        sel = st["selector"]
        d = st["decls"]
        if not any(edge in d for edge in ("top", "bottom", "left", "right", "inset", "inset-block-start")):
            findings.append({"code": "sticky_missing_offset", "severity": "high", "selector": sel, "message": "position: sticky has no effect without an inset offset (e.g., top: 0)."})
            penalty += 18
        if d.get("overflow") == "hidden":
            findings.append({"code": "sticky_self_overflow_hidden", "severity": "low", "selector": sel, "message": "Check that overflow: hidden on sticky element does not clip shadows or dropdowns."})
            penalty += 4

    if sticky_rules and overflow_hidden_rules:
        non_sticky_hidden = [r["selector"] for r in overflow_hidden_rules if r not in sticky_rules]
        if non_sticky_hidden:
            findings.append(
                {
                    "code": "sticky_ancestor_overflow_hidden_risk",
                    "severity": "medium",
                    "selectors": non_sticky_hidden,
                    "message": "overflow: hidden detected alongside position: sticky; verify no ancestor clips sticky behavior (prefer overflow: clip).",
                }
            )
            penalty += 10

    if sticky_rules and not has_scroll_margin:
        findings.append({"code": "sticky_missing_scroll_padding_top", "severity": "low", "message": "Sticky element present without scroll-padding-top or scroll-margin-top for anchor jump clearance."})
        penalty += 5

    return {
        "sticky_rule_count": len(sticky_rules),
        "overflow_hidden_count": len(overflow_hidden_rules),
        "score": max(0, 100 - penalty),
        "finding_count": len(findings),
        "findings": findings,
    }


def _audit_overscroll_behavior(args: dict[str, Any]) -> dict[str, Any]:
    css = args.get("css")
    if not isinstance(css, str):
        raise ValueError("css must be a string")
    rules = _parse_rules(css)
    findings: list[dict[str, Any]] = []
    penalty = 0

    for r in rules:
        sel = r["selector"]
        d = r["decls"]
        overflow_str = " ".join(d.get(p, "") for p in ("overflow", "overflow-x", "overflow-y"))
        is_scrollable = any(tok in overflow_str for tok in ("auto", "scroll"))
        is_overlay_like = bool(re.search(r"modal|drawer|sheet|dialog|popover|sidebar|panel", sel, re.IGNORECASE))
        has_overscroll = any(p in d for p in ("overscroll-behavior", "overscroll-behavior-x", "overscroll-behavior-y"))

        if is_scrollable and is_overlay_like and not has_overscroll:
            findings.append({"code": "missing_overscroll_contain", "severity": "medium", "selector": sel, "message": f"Scrollable overlay '{sel}' lacks overscroll-behavior: contain, causing scroll chaining into page body."})
            penalty += 12
        if "-webkit-overflow-scrolling" in d:
            findings.append({"code": "legacy_webkit_overflow_scrolling", "severity": "low", "selector": sel, "message": "-webkit-overflow-scrolling: touch is legacy on modern iOS; verify necessity."})
            penalty += 3
        if d.get("scroll-behavior") == "smooth" and sel in {"html", "body", ":root"}:
            findings.append({"code": "global_smooth_scroll_note", "severity": "info", "selector": sel, "message": "Pair html { scroll-behavior: smooth; } with @media (prefers-reduced-motion: reduce)."})
            penalty += 3

    return {
        "score": max(0, 100 - penalty),
        "finding_count": len(findings),
        "findings": findings,
    }


def _scroll_snap_summary(args: dict[str, Any]) -> dict[str, Any]:
    snap = _audit_scroll_snap(args)
    sticky = _audit_sticky_traps(args)
    over = _audit_overscroll_behavior(args)
    overall = round((snap["score"] * 0.4) + (sticky["score"] * 0.35) + (over["score"] * 0.25))
    recommendations: list[str] = []
    codes = {f["code"] for f in snap["findings"]} | {f["code"] for f in sticky["findings"]} | {f["code"] for f in over["findings"]}
    if "sticky_ancestor_overflow_hidden_risk" in codes:
        recommendations.append("Replace overflow: hidden with overflow: clip on ancestors of position: sticky elements.")
    if "missing_scroll_padding_top" in codes or "sticky_missing_scroll_padding_top" in codes:
        recommendations.append("Add scroll-padding-top matching sticky header height so anchors and snap targets are never occluded.")
    if "missing_overscroll_contain" in codes:
        recommendations.append("Set overscroll-behavior: contain on scrollable modals, drawers, and sidebars.")
    if "snap_missing_overflow_scroll" in codes:
        recommendations.append("Pair scroll-snap-type with overflow-x/overflow-y: auto or scroll.")
    return {
        "overall_score": overall,
        "scroll_snap": snap,
        "sticky": sticky,
        "overscroll": over,
        "recommendations": recommendations,
    }


_HANDLERS = {
    "extract_scroll_rules": _extract_scroll_rules,
    "audit_scroll_snap": _audit_scroll_snap,
    "audit_sticky_traps": _audit_sticky_traps,
    "audit_overscroll_behavior": _audit_overscroll_behavior,
    "scroll_snap_summary": _scroll_snap_summary,
}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    handler = _HANDLERS.get(tool_name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    args = {} if arguments is None else arguments
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be a JSON object"}
    try:
        result = handler(args)
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Offline CSS Scroll-Snap and Sticky auditor.")
    parser.add_argument("--list-tools", action="store_true", help="List available tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments.")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        print(json.dumps({"ok": False, "error": "Provide --list-tools or --tool <name>"}))
        return 1
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON for --args: {exc}"}))
        return 1
    resp = handle_tool(ns.tool, parsed_args)
    print(json.dumps(resp, ensure_ascii=False, indent=2))
    return 0 if resp.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
