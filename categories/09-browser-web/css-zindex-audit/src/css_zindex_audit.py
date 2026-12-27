"""Offline CSS stacking-context and z-index conflict analyzer."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-css-zindex-audit"

_COMMENT_RE = re.compile(r"/\*.*?\*/", re.DOTALL)
_RULE_RE = re.compile(r"([^{}@][^{}]*?)\{([^{}]*)\}", re.DOTALL)
_DECL_RE = re.compile(r"([a-zA-Z-]+)\s*:\s*([^;]+)")
_INT_RE = re.compile(r"^-?\d+$")

_POSITIONED_VALUES = {"relative", "absolute", "fixed", "sticky"}
_DEFAULT_SCALE = [
    ("base", 0),
    ("raised", 10),
    ("sticky", 20),
    ("dropdown", 30),
    ("overlay", 40),
    ("modal", 50),
    ("popover", 60),
    ("toast", 70),
    ("tooltip", 80),
]

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_zindex_rules",
        "description": "Extract CSS selectors with z-index declarations, position values, and stacking-context triggers.",
        "inputSchema": {
            "type": "object",
            "properties": {"css": {"type": "string"}},
            "required": ["css"],
        },
    },
    {
        "name": "audit_zindex_conflicts",
        "description": "Detect magic high z-index values, negative layers, collisions, and z-index without positioning.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string"},
                "magic_threshold": {"type": "integer"},
            },
            "required": ["css"],
        },
    },
    {
        "name": "detect_stacking_traps",
        "description": "Find CSS rules creating new stacking contexts via transform, opacity, filter, isolation, or contain.",
        "inputSchema": {
            "type": "object",
            "properties": {"css": {"type": "string"}},
            "required": ["css"],
        },
    },
    {
        "name": "propose_zindex_scale",
        "description": "Map detected numeric z-index values onto a clean semantic CSS custom-property tier scale.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string"},
                "prefix": {"type": "string"},
            },
            "required": ["css"],
        },
    },
    {
        "name": "zindex_audit_summary",
        "description": "Combine z-index conflict checks, stacking-context traps, and scale recommendations into one report.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string"},
                "magic_threshold": {"type": "integer"},
            },
            "required": ["css"],
        },
    },
]


def _parse_decls(block: str) -> dict[str, str]:
    decls: dict[str, str] = {}
    for match in _DECL_RE.finditer(block):
        decls[match.group(1).strip().lower()] = match.group(2).strip()
    return decls


def _clean_z_value(raw: str) -> tuple[int | None, str]:
    val = raw.replace("!important", "").strip().lower()
    if _INT_RE.match(val):
        return int(val), "integer"
    if val == "auto":
        return None, "auto"
    if val.startswith("var("):
        return None, "var"
    if val.startswith("calc("):
        return None, "calc"
    return None, "other"


def _stacking_triggers(decls: dict[str, str]) -> list[dict[str, str]]:
    triggers: list[dict[str, str]] = []
    pos = decls.get("position", "").replace("!important", "").strip().lower()
    z_raw = decls.get("z-index", "")
    z_num, _ = _clean_z_value(z_raw) if z_raw else (None, "none")

    if pos in {"fixed", "sticky"}:
        triggers.append({"property": "position", "value": pos, "reason": "fixed/sticky always creates a stacking context"})
    if pos in {"relative", "absolute"} and z_num is not None:
        triggers.append({"property": "position+z-index", "value": f"{pos}/{z_num}", "reason": "positioned element with non-auto z-index"})

    opacity_raw = decls.get("opacity", "").replace("!important", "").strip()
    if opacity_raw and re.fullmatch(r"\d+(?:\.\d+)?|\.\d+", opacity_raw):
        if float(opacity_raw) < 1.0:
            triggers.append({"property": "opacity", "value": opacity_raw, "reason": "opacity < 1 creates a new stacking context"})

    for prop in ("transform", "filter", "backdrop-filter", "clip-path", "perspective"):
        val = decls.get(prop, "").replace("!important", "").strip().lower()
        if val and val not in {"none", "initial", "unset"}:
            triggers.append({"property": prop, "value": val, "reason": f"{prop} != none creates a new stacking context"})

    isolation = decls.get("isolation", "").replace("!important", "").strip().lower()
    if isolation == "isolate":
        triggers.append({"property": "isolation", "value": "isolate", "reason": "isolation: isolate explicitly creates a stacking context"})

    contain = decls.get("contain", "").replace("!important", "").strip().lower()
    if any(tok in contain.split() for tok in {"layout", "paint", "strict", "content"}):
        triggers.append({"property": "contain", "value": contain, "reason": "contain layout/paint isolates child stacking"})

    mix = decls.get("mix-blend-mode", "").replace("!important", "").strip().lower()
    if mix and mix != "normal":
        triggers.append({"property": "mix-blend-mode", "value": mix, "reason": "non-normal mix-blend-mode creates a stacking context"})

    will_change = decls.get("will-change", "").replace("!important", "").strip().lower()
    if will_change:
        wc_tokens = {tok.strip() for tok in will_change.split(",")}
        if wc_tokens & {"transform", "opacity", "filter", "backdrop-filter", "perspective"}:
            triggers.append({"property": "will-change", "value": will_change, "reason": "will-change promotes a stacking context"})

    return triggers


def _parse_rules(css: str) -> list[dict[str, Any]]:
    cleaned = _COMMENT_RE.sub("", css)
    rules: list[dict[str, Any]] = []
    for match in _RULE_RE.finditer(cleaned):
        selector = " ".join(match.group(1).split())
        if not selector or selector.startswith("@"):
            continue
        decls = _parse_decls(match.group(2))
        triggers = _stacking_triggers(decls)
        z_raw = decls.get("z-index")
        z_int, z_kind = _clean_z_value(z_raw) if z_raw is not None else (None, "none")
        pos = decls.get("position", "").replace("!important", "").strip().lower() or None
        rules.append(
            {
                "selector": selector,
                "position": pos,
                "has_z_index": z_raw is not None,
                "z_index_raw": z_raw,
                "z_index": z_int,
                "z_kind": z_kind,
                "has_important": bool(z_raw and "!important" in z_raw.lower()),
                "stacking_triggers": triggers,
                "creates_stacking_context": bool(triggers),
            }
        )
    return rules


def _extract_zindex_rules(args: dict[str, Any]) -> dict[str, Any]:
    css = args.get("css")
    if not isinstance(css, str):
        raise ValueError("css must be a string")
    rules = _parse_rules(css)
    z_rules = [r for r in rules if r["has_z_index"]]
    numeric = sorted({r["z_index"] for r in z_rules if r["z_index"] is not None})
    return {
        "rule_count": len(rules),
        "zindex_rule_count": len(z_rules),
        "stacking_context_count": sum(1 for r in rules if r["creates_stacking_context"]),
        "unique_numeric_values": numeric,
        "rules": z_rules,
    }


def _audit_zindex_conflicts(args: dict[str, Any]) -> dict[str, Any]:
    css = args.get("css")
    if not isinstance(css, str):
        raise ValueError("css must be a string")
    magic_threshold = args.get("magic_threshold", 999)
    if not isinstance(magic_threshold, int) or magic_threshold <= 0:
        raise ValueError("magic_threshold must be a positive integer")

    rules = _parse_rules(css)
    findings: list[dict[str, Any]] = []
    penalty = 0
    by_value: dict[int, list[str]] = {}

    for rule in rules:
        if not rule["has_z_index"]:
            continue
        sel = rule["selector"]
        z_val = rule["z_index"]
        if rule["has_important"]:
            findings.append({"code": "important_zindex", "severity": "high", "selector": sel, "message": "Avoid !important on z-index; fix stacking order instead."})
            penalty += 15
        if z_val is not None:
            by_value.setdefault(z_val, []).append(sel)
            if z_val >= magic_threshold:
                sev = "high" if z_val >= 9999 else "medium"
                findings.append({"code": "magic_high_zindex", "severity": sev, "selector": sel, "value": z_val, "message": f"Magic high z-index ({z_val}) signals uncontrolled layer escalation."})
                penalty += 15 if sev == "high" else 10
            elif z_val < 0:
                findings.append({"code": "negative_zindex", "severity": "low", "selector": sel, "value": z_val, "message": f"Negative z-index ({z_val}) can drop element behind its stacking-context background."})
                penalty += 4
            if rule["position"] not in _POSITIONED_VALUES and not rule["creates_stacking_context"]:
                findings.append({"code": "zindex_without_position", "severity": "medium", "selector": sel, "value": z_val, "message": "z-index declared without positioned layout (unless element is a flex/grid child)."})
                penalty += 6
        elif rule["z_kind"] == "other":
            findings.append({"code": "non_standard_zindex", "severity": "low", "selector": sel, "raw": rule["z_index_raw"], "message": "Unrecognized z-index expression."})
            penalty += 3

    for z_val, sels in sorted(by_value.items()):
        if len(sels) >= 2 and z_val >= 100:
            findings.append({"code": "duplicate_high_zindex", "severity": "medium", "value": z_val, "selectors": sels, "message": f"Multiple selectors share high z-index {z_val}; DOM order decides winner."})
            penalty += 8

    score = max(0, 100 - penalty)
    return {
        "zindex_rule_count": sum(1 for r in rules if r["has_z_index"]),
        "magic_threshold": magic_threshold,
        "conflict_count": len(findings),
        "score": score,
        "findings": findings,
    }


def _detect_stacking_traps(args: dict[str, Any]) -> dict[str, Any]:
    css = args.get("css")
    if not isinstance(css, str):
        raise ValueError("css must be a string")
    rules = _parse_rules(css)
    traps: list[dict[str, Any]] = []
    implicit_props = {"opacity", "transform", "filter", "backdrop-filter", "contain", "will-change", "mix-blend-mode"}
    for rule in rules:
        implicit = [t for t in rule["stacking_triggers"] if t["property"] in implicit_props]
        explicit_isolation = any(t["property"] == "isolation" for t in rule["stacking_triggers"])
        if implicit or explicit_isolation:
            traps.append(
                {
                    "selector": rule["selector"],
                    "z_index": rule["z_index"],
                    "explicit_isolation": explicit_isolation,
                    "triggers": rule["stacking_triggers"],
                    "risk": "medium" if implicit else "low",
                }
            )
    return {
        "stacking_trap_count": len(traps),
        "traps": traps,
    }


def _propose_zindex_scale(args: dict[str, Any]) -> dict[str, Any]:
    css = args.get("css")
    if not isinstance(css, str):
        raise ValueError("css must be a string")
    prefix = str(args.get("prefix", "z")).strip().strip("-") or "z"
    rules = _parse_rules(css)
    observed = sorted({r["z_index"] for r in rules if r["z_index"] is not None})
    tier_map: dict[int, str] = {}
    for idx, val in enumerate(observed):
        if val < 0:
            tier_map[val] = f"var(--{prefix}-below)"
        elif idx < len(_DEFAULT_SCALE):
            tier_map[val] = f"var(--{prefix}-{_DEFAULT_SCALE[idx][0]})"
        else:
            tier_map[val] = f"var(--{prefix}-top-{idx - len(_DEFAULT_SCALE) + 1})"

    lines = [":root {"]
    if any(v < 0 for v in observed):
        lines.append(f"  --{prefix}-below: -1;")
    for name, value in _DEFAULT_SCALE:
        lines.append(f"  --{prefix}-{name}: {value};")
    lines.append("}")

    selector_plan = [
        {"selector": r["selector"], "current": r["z_index"], "suggested": tier_map[r["z_index"]]}
        for r in rules
        if r["z_index"] is not None
    ]
    return {
        "observed_values": observed,
        "tier_count": len(_DEFAULT_SCALE),
        "root_css": "\n".join(lines),
        "value_map": {str(k): v for k, v in tier_map.items()},
        "selector_plan": selector_plan,
    }


def _zindex_audit_summary(args: dict[str, Any]) -> dict[str, Any]:
    css = args.get("css")
    if not isinstance(css, str):
        raise ValueError("css must be a string")
    magic_threshold = args.get("magic_threshold", 999)
    conflicts = _audit_zindex_conflicts({"css": css, "magic_threshold": magic_threshold})
    traps = _detect_stacking_traps({"css": css})
    scale = _propose_zindex_scale({"css": css})
    trap_penalty = min(25, sum(5 for t in traps["traps"] if t["risk"] == "medium"))
    overall = max(0, round((conflicts["score"] * 0.8) + ((100 - trap_penalty) * 0.2)))

    recommendations: list[str] = []
    codes = {f["code"] for f in conflicts["findings"]}
    if "magic_high_zindex" in codes or "duplicate_high_zindex" in codes:
        recommendations.append("Replace ad-hoc high z-index numbers with centralized --z-* tier custom properties.")
    if "important_zindex" in codes:
        recommendations.append("Remove !important from z-index rules and render portals/modals at document root.")
    if traps["stacking_trap_count"] > 0:
        recommendations.append("Audit parents with transform/opacity/filter so child overlays are not trapped below siblings.")
    if "zindex_without_position" in codes:
        recommendations.append("Add position: relative (or confirm flex/grid context) wherever z-index is declared.")

    return {
        "overall_score": overall,
        "conflict_audit": conflicts,
        "stacking_traps": traps,
        "proposed_scale": scale,
        "recommendations": recommendations,
    }


_HANDLERS = {
    "extract_zindex_rules": _extract_zindex_rules,
    "audit_zindex_conflicts": _audit_zindex_conflicts,
    "detect_stacking_traps": _detect_stacking_traps,
    "propose_zindex_scale": _propose_zindex_scale,
    "zindex_audit_summary": _zindex_audit_summary,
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
    parser = argparse.ArgumentParser(description="Offline CSS stacking-context and z-index auditor.")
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
