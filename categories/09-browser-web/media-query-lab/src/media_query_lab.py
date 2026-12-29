"""Pure-stdlib CSS @media query parser, breakpoint auditor, and viewport simulator."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-media-query-lab"

_COMMENT_RE = re.compile(r"/\*.*?\*/", re.DOTALL)
_FEATURE_RE = re.compile(r"\(\s*([a-zA-Z\-]+)\s*:\s*([^)]+)\s*\)")
_LEN_RE = re.compile(r"^(\d+(?:\.\d+)?)(px|em|rem)$", re.IGNORECASE)
_DEFAULT_VIEWPORTS: list[dict[str, Any]] = [
    {"name": "mobile", "width": 375, "height": 812},
    {"name": "phablet", "width": 480, "height": 854},
    {"name": "tablet", "width": 768, "height": 1024},
    {"name": "laptop", "width": 1280, "height": 800},
    {"name": "desktop", "width": 1440, "height": 900},
    {"name": "wide", "width": 1920, "height": 1080},
]
_DEFAULT_SCALE: list[tuple[str, int]] = [
    ("sm", 640),
    ("md", 768),
    ("lg", 1024),
    ("xl", 1280),
    ("2xl", 1536),
]

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_media_queries",
        "description": "Extract @media blocks, normalized pixel width ranges, and media features from raw CSS.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string"},
                "root_font_px": {"type": "number"},
            },
            "required": ["css"],
        },
    },
    {
        "name": "audit_breakpoints",
        "description": "Audit CSS breakpoints for mixed mobile/desktop-first rules, gaps, duplicates, and a11y media features.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string"},
                "root_font_px": {"type": "number"},
            },
            "required": ["css"],
        },
    },
    {
        "name": "simulate_viewports",
        "description": "Simulate which @media blocks activate across mobile, tablet, desktop, and custom viewports.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string"},
                "viewports": {"type": "array", "items": {"type": "object"}},
                "color_scheme": {"type": "string", "enum": ["light", "dark"]},
                "reduced_motion": {"type": "boolean"},
            },
            "required": ["css"],
        },
    },
    {
        "name": "detect_responsive_conflicts",
        "description": "Detect CSS selector properties declared in multiple overlapping @media blocks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string"},
                "root_font_px": {"type": "number"},
            },
            "required": ["css"],
        },
    },
    {
        "name": "suggest_breakpoint_scale",
        "description": "Generate a clean mobile-first @media CSS scaffold from named breakpoint widths.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "unit": {"type": "string", "enum": ["px", "rem"]},
                "root_font_px": {"type": "number"},
                "breakpoints": {"type": "object"},
            },
        },
    },
]


def _read_balanced_braces(text: str, start: int) -> tuple[str, int]:
    depth = 0
    quote: str | None = None
    i = start
    n = len(text)
    while i < n:
        ch = text[i]
        if quote:
            if ch == quote:
                quote = None
        elif ch in ('"', "'"):
            quote = ch
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return text[start + 1 : i], i + 1
        i += 1
    raise ValueError("Unclosed '{' in CSS stylesheet")


def _to_px(raw: str, root_font_px: float) -> tuple[float | None, str | None]:
    m = _LEN_RE.match(raw.strip())
    if not m:
        return None, None
    val = float(m.group(1))
    unit = m.group(2).lower()
    if unit == "px":
        return val, unit
    return round(val * root_font_px, 2), unit


def _parse_inner_rules(body: str) -> list[dict[str, Any]]:
    rules: list[dict[str, Any]] = []
    i = 0
    n = len(body)
    while i < n:
        bo = body.find("{", i)
        if bo == -1:
            break
        sel = body[i:bo].strip()
        if not sel:
            i = bo + 1
            continue
        inner, i = _read_balanced_braces(body, bo)
        props: dict[str, str] = {}
        for stmt in inner.split(";"):
            if ":" not in stmt:
                continue
            k, v = stmt.split(":", 1)
            pk = k.strip().lower()
            if pk:
                props[pk] = v.strip()
        for single_sel in [s.strip() for s in sel.split(",") if s.strip()]:
            rules.append({"selector": single_sel, "properties": props})
    return rules


def extract_media_queries(css: str, root_font_px: float = 16.0) -> dict[str, Any]:
    """Extract all @media blocks and parse features and pixel width ranges."""
    if not isinstance(css, str):
        raise ValueError("css must be a string")
    cleaned = _COMMENT_RE.sub("", css)
    blocks: list[dict[str, Any]] = []
    units_seen: set[str] = set()
    idx = 0
    cursor = 0
    low = cleaned.lower()

    while True:
        pos = low.find("@media", cursor)
        if pos == -1:
            break
        bo = cleaned.find("{", pos)
        if bo == -1:
            break
        query = cleaned[pos + 6 : bo].strip()
        body, cursor = _read_balanced_braces(cleaned, bo)
        features: list[dict[str, Any]] = []
        min_w: float | None = None
        max_w: float | None = None
        min_h: float | None = None
        max_h: float | None = None

        for fname, fval in _FEATURE_RE.findall(query):
            lf = fname.lower()
            lv = fval.strip()
            px_val, unit = _to_px(lv, root_font_px)
            if unit:
                units_seen.add(unit)
            if lf == "min-width" and px_val is not None:
                min_w = max(min_w, px_val) if min_w is not None else px_val
            elif lf == "max-width" and px_val is not None:
                max_w = min(max_w, px_val) if max_w is not None else px_val
            elif lf == "min-height" and px_val is not None:
                min_h = max(min_h, px_val) if min_h is not None else px_val
            elif lf == "max-height" and px_val is not None:
                max_h = min(max_h, px_val) if max_h is not None else px_val
            features.append({"feature": lf, "raw_value": lv, "px_value": px_val})

        rules = _parse_inner_rules(body)
        blocks.append({
            "index": idx,
            "query": query,
            "min_width_px": min_w,
            "max_width_px": max_w,
            "min_height_px": min_h,
            "max_height_px": max_h,
            "features": features,
            "rule_count": len(rules),
            "rules": rules,
        })
        idx += 1

    return {
        "media_count": len(blocks),
        "units_used": sorted(units_seen),
        "blocks": blocks,
    }


def _ranges_overlap(a: dict[str, Any], b: dict[str, Any]) -> bool:
    a_lo = a["min_width_px"] if a["min_width_px"] is not None else 0.0
    a_hi = a["max_width_px"] if a["max_width_px"] is not None else float("inf")
    b_lo = b["min_width_px"] if b["min_width_px"] is not None else 0.0
    b_hi = b["max_width_px"] if b["max_width_px"] is not None else float("inf")
    return max(a_lo, b_lo) <= min(a_hi, b_hi)


def audit_breakpoints(css: str, root_font_px: float = 16.0) -> dict[str, Any]:
    """Audit CSS @media breakpoints for cascade consistency and accessibility features."""
    extracted = extract_media_queries(css, root_font_px=root_font_px)
    blocks = extracted["blocks"]
    issues: list[dict[str, str]] = []
    min_only = 0
    max_only = 0
    has_dark = False
    has_reduced = False
    query_counts: Counter[str] = Counter()
    max_vals: set[float] = set()
    min_vals: set[float] = set()

    for b in blocks:
        query_counts[b["query"].lower()] += 1
        if b["min_width_px"] is not None and b["max_width_px"] is None:
            min_only += 1
            min_vals.add(b["min_width_px"])
        elif b["max_width_px"] is not None and b["min_width_px"] is None:
            max_only += 1
            max_vals.add(b["max_width_px"])
        elif b["min_width_px"] is not None and b["max_width_px"] is not None:
            min_vals.add(b["min_width_px"])
            max_vals.add(b["max_width_px"])
            if b["min_width_px"] > b["max_width_px"]:
                issues.append({"severity": "error", "code": "impossible_width_range", "message": f"@media '{b['query']}' has min-width > max-width"})
        for f in b["features"]:
            if f["feature"] == "prefers-color-scheme":
                has_dark = True
            if f["feature"] == "prefers-reduced-motion":
                has_reduced = True

    if min_only > 0 and max_only > 0:
        strategy = "mixed"
        issues.append({"severity": "warning", "code": "mixed_strategy", "message": f"Mixes mobile-first ({min_only} min-width) and desktop-first ({max_only} max-width) queries"})
    elif min_only > 0:
        strategy = "mobile_first"
    elif max_only > 0:
        strategy = "desktop_first"
    else:
        strategy = "feature_only"

    for q, cnt in sorted(query_counts.items()):
        if cnt > 1:
            issues.append({"severity": "warning", "code": "duplicate_media_query", "message": f"Duplicate @media query '{q}' appears {cnt} times"})

    if len(extracted["units_used"]) > 1:
        issues.append({"severity": "warning", "code": "mixed_units", "message": f"Breakpoint units mixed across stylesheet: {extracted['units_used']}"})

    for mx in sorted(max_vals):
        for mn in sorted(min_vals):
            if 0.0 < (mn - mx) <= 2.0:
                issues.append({"severity": "info", "code": "fractional_gap", "message": f"Potential {round(mn - mx, 2)}px gap between max-width:{mx}px and min-width:{mn}px"})

    if blocks and not has_reduced:
        issues.append({"severity": "info", "code": "missing_reduced_motion", "message": "Consider adding @media (prefers-reduced-motion: reduce) for accessibility"})

    weights = {"error": 20, "warning": 10, "info": 3}
    score = max(0, 100 - sum(weights.get(i["severity"], 5) for i in issues))
    return {
        "media_count": len(blocks),
        "strategy": strategy,
        "has_color_scheme": has_dark,
        "has_reduced_motion": has_reduced,
        "score": score,
        "issue_count": len(issues),
        "issues": issues,
    }


def _block_matches_viewport(block: dict[str, Any], width: float, height: float, color_scheme: str, reduced_motion: bool) -> bool:
    if block["min_width_px"] is not None and width < block["min_width_px"]:
        return False
    if block["max_width_px"] is not None and width > block["max_width_px"]:
        return False
    if block["min_height_px"] is not None and height < block["min_height_px"]:
        return False
    if block["max_height_px"] is not None and height > block["max_height_px"]:
        return False
    for f in block["features"]:
        fname = f["feature"]
        val = f["raw_value"].lower()
        if fname == "orientation":
            orient = "landscape" if width >= height else "portrait"
            if val != orient:
                return False
        elif fname == "prefers-color-scheme" and val != color_scheme.lower():
            return False
        elif fname == "prefers-reduced-motion":
            want = "reduce" if reduced_motion else "no-preference"
            if val != want:
                return False
    return True


def simulate_viewports(
    css: str,
    viewports: list[dict[str, Any]] | None = None,
    color_scheme: str = "light",
    reduced_motion: bool = False,
) -> dict[str, Any]:
    """Simulate active @media queries across a viewport matrix."""
    extracted = extract_media_queries(css)
    vps = viewports if isinstance(viewports, list) and viewports else _DEFAULT_VIEWPORTS
    matrix: list[dict[str, Any]] = []
    for vp in vps:
        w = float(vp["width"])
        h = float(vp["height"])
        name = str(vp.get("name", f"{int(w)}x{int(h)}"))
        active = [
            b["query"]
            for b in extracted["blocks"]
            if _block_matches_viewport(b, w, h, color_scheme, reduced_motion)
        ]
        matrix.append({
            "viewport": name,
            "width": int(w),
            "height": int(h),
            "active_count": len(active),
            "active_queries": active,
        })
    return {
        "color_scheme": color_scheme,
        "reduced_motion": reduced_motion,
        "media_count": extracted["media_count"],
        "matrix": matrix,
    }


def detect_responsive_conflicts(css: str, root_font_px: float = 16.0) -> dict[str, Any]:
    """Identify CSS properties overridden across overlapping @media blocks."""
    extracted = extract_media_queries(css, root_font_px=root_font_px)
    blocks = extracted["blocks"]
    prop_hits: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)

    for b in blocks:
        for rule in b["rules"]:
            for prop, val in rule["properties"].items():
                prop_hits[(rule["selector"], prop)].append({"block": b, "value": val})

    conflicts: list[dict[str, Any]] = []
    for (sel, prop), entries in sorted(prop_hits.items()):
        if len(entries) < 2:
            continue
        for i in range(len(entries)):
            for j in range(i + 1, len(entries)):
                ba = entries[i]["block"]
                bb = entries[j]["block"]
                if ba["index"] != bb["index"] and _ranges_overlap(ba, bb) and entries[i]["value"] != entries[j]["value"]:
                    conflicts.append({
                        "selector": sel,
                        "property": prop,
                        "query_a": ba["query"],
                        "value_a": entries[i]["value"],
                        "query_b": bb["query"],
                        "value_b": entries[j]["value"],
                    })
    return {
        "conflict_count": len(conflicts),
        "conflicts": conflicts,
    }


def suggest_breakpoint_scale(
    unit: str = "rem",
    root_font_px: float = 16.0,
    breakpoints: dict[str, int] | None = None,
) -> dict[str, Any]:
    """Generate a mobile-first CSS @media breakpoint scaffold."""
    if unit not in ("px", "rem"):
        raise ValueError("unit must be 'px' or 'rem'")
    pairs = sorted((str(k), int(v)) for k, v in breakpoints.items()) if isinstance(breakpoints, dict) and breakpoints else _DEFAULT_SCALE
    pairs.sort(key=lambda kv: kv[1])
    snippets: list[str] = []
    table: list[dict[str, Any]] = []
    for name, px in pairs:
        val_str = f"{px}px" if unit == "px" else f"{round(px / root_font_px, 4):g}rem"
        snippets.append(f"/* {name}: {px}px */\n@media (min-width: {val_str}) {{\n  .container {{ max-width: {px}px; }}\n}}")
        table.append({"name": name, "px": px, "formatted": val_str})
    return {
        "strategy": "mobile_first",
        "unit": unit,
        "breakpoints": table,
        "css_scaffold": "\n\n".join(snippets) + "\n",
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "extract_media_queries":
            res = extract_media_queries(args["css"], root_font_px=float(args.get("root_font_px", 16.0)))
        elif tool_name == "audit_breakpoints":
            res = audit_breakpoints(args["css"], root_font_px=float(args.get("root_font_px", 16.0)))
        elif tool_name == "simulate_viewports":
            res = simulate_viewports(
                args["css"],
                viewports=args.get("viewports"),
                color_scheme=str(args.get("color_scheme", "light")),
                reduced_motion=bool(args.get("reduced_motion", False)),
            )
        elif tool_name == "detect_responsive_conflicts":
            res = detect_responsive_conflicts(args["css"], root_font_px=float(args.get("root_font_px", 16.0)))
        elif tool_name == "suggest_breakpoint_scale":
            res = suggest_breakpoint_scale(
                unit=str(args.get("unit", "rem")),
                root_font_px=float(args.get("root_font_px", 16.0)),
                breakpoints=args.get("breakpoints"),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline CSS media query lab")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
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
