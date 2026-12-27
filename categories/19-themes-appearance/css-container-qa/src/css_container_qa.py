"""CSS Container-Query & Breakpoint Auditor.

Clean-room pure Python 3.12 stdlib auditor for CSS @container and @media width
rules detecting missing container-type declarations, contradictory ranges,
overlapping or gapped breakpoints, and generating coverage maps.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-css-container-qa"

STANDARD_VIEWPORTS: tuple[int, ...] = (360, 480, 640, 768, 1024, 1280, 1440)
UNIT_PX: dict[str, float] = {"px": 1.0, "rem": 16.0, "em": 16.0}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_responsive_css",
        "description": "Audit CSS @container and @media rules for missing container-type, contradictions, and overlapping/gapped ranges.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string", "description": "Raw CSS stylesheet text."},
            },
            "required": ["css"],
        },
    },
    {
        "name": "extract_queries",
        "description": "Extract normalized @container and @media width ranges in pixels.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string"},
            },
            "required": ["css"],
        },
    },
    {
        "name": "audit_breakpoint_list",
        "description": "Audit a list of numeric pixel breakpoints for duplicates, overly close gaps, and tier coverage.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "breakpoints_px": {"type": "array", "items": {"type": "number"}, "minItems": 1},
            },
            "required": ["breakpoints_px"],
        },
    },
    {
        "name": "build_coverage_map",
        "description": "Show which @media/@container rules match standard sample viewport widths.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string"},
                "sample_widths_px": {"type": "array", "items": {"type": "integer"}},
            },
            "required": ["css"],
        },
    },
]


def _strip_comments(css: str) -> str:
    return re.sub(r"/\*.*?\*/", "", css, flags=re.S)


def _to_px(num_str: str, unit: str) -> float:
    return round(float(num_str) * UNIT_PX.get(unit.lower(), 1.0), 2)


def extract_queries(css: str) -> dict[str, Any]:
    """Extract normalized @container and @media min/max width intervals from CSS."""
    if not isinstance(css, str) or not css.strip():
        raise ValueError("css must be a non-empty string.")
    cleaned = _strip_comments(css)
    queries: list[dict[str, Any]] = []
    container_types = re.findall(r"container-type\s*[:]\s*([a-z-]+)", cleaned, flags=re.I)
    container_names = re.findall(r"container-name\s*[:]\s*([a-zA-Z0-9_-]+)", cleaned, flags=re.I)

    for match in re.finditer(r"@(media|container)\s+([^{]+)\{", cleaned, flags=re.I):
        kind = match.group(1).lower()
        cond = " ".join(match.group(2).split())
        name = None
        if kind == "container":
            name_match = re.match(r"^([a-zA-Z_-][a-zA-Z0-9_-]*)\s*\(", cond)
            if name_match:
                name = name_match.group(1)

        min_match = re.search(r"min-width\s*[:]\s*(\d+(?:\.\d+)?)(px|rem|em)", cond, flags=re.I)
        max_match = re.search(r"max-width\s*[:]\s*(\d+(?:\.\d+)?)(px|rem|em)", cond, flags=re.I)
        min_px = _to_px(min_match.group(1), min_match.group(2)) if min_match else None
        max_px = _to_px(max_match.group(1), max_match.group(2)) if max_match else None

        queries.append({
            "kind": kind,
            "container_name": name,
            "condition": cond,
            "min_px": min_px,
            "max_px": max_px,
            "contradictory": (min_px is not None and max_px is not None and min_px > max_px),
        })

    return {
        "container_types_declared": [c.lower() for c in container_types],
        "container_names_declared": container_names,
        "query_count": len(queries),
        "queries": queries,
    }


def _ranges_overlap(q1: dict[str, Any], q2: dict[str, Any]) -> bool:
    if q1["min_px"] is None and q1["max_px"] is None:
        return False
    if q2["min_px"] is None and q2["max_px"] is None:
        return False
    a_lo = 0.0 if q1["min_px"] is None else float(q1["min_px"])
    a_hi = 1e9 if q1["max_px"] is None else float(q1["max_px"])
    b_lo = 0.0 if q2["min_px"] is None else float(q2["min_px"])
    b_hi = 1e9 if q2["max_px"] is None else float(q2["max_px"])
    return max(a_lo, b_lo) <= min(a_hi, b_hi)


def audit_responsive_css(css: str) -> dict[str, Any]:
    """Audit @container and @media queries for structural and breakpoint issues."""
    extracted = extract_queries(css)
    queries = extracted["queries"]
    findings: list[dict[str, str]] = []

    has_container_query = any(q["kind"] == "container" for q in queries)
    has_container_type = len(extracted["container_types_declared"]) > 0
    if has_container_query and not has_container_type:
        findings.append({
            "code": "missing_container_type",
            "severity": "error",
            "message": "Found @container rule(s) without any 'container-type: inline-size|size' declaration.",
        })

    for q in queries:
        if q["kind"] == "container" and q["container_name"]:
            if q["container_name"] not in extracted["container_names_declared"]:
                findings.append({
                    "code": "undeclared_container_name",
                    "severity": "warning",
                    "message": f"@container references name '{q['container_name']}' not found in container-name declarations.",
                })
        if q["contradictory"]:
            findings.append({
                "code": "contradictory_range",
                "severity": "error",
                "message": f"@{q['kind']} ({q['condition']}) has min-width ({q['min_px']}px) > max-width ({q['max_px']}px).",
            })

    # Detect exact overlapping finite media/container ranges on identical scopes.
    finite = [q for q in queries if (q["min_px"] is not None or q["max_px"] is not None) and not q["contradictory"]]
    overlaps = 0
    for i in range(len(finite)):
        for j in range(i + 1, len(finite)):
            a, b = finite[i], finite[j]
            if a["kind"] != b["kind"] or a["container_name"] != b["container_name"]:
                continue
            if a["min_px"] == b["min_px"] and a["max_px"] == b["max_px"]:
                findings.append({
                    "code": "duplicate_query_range",
                    "severity": "info",
                    "message": f"Duplicate @{a['kind']} range: '{a['condition']}'.",
                })
            elif a["max_px"] is not None and b["min_px"] is not None and a["max_px"] == b["min_px"]:
                overlaps += 1
                findings.append({
                    "code": "boundary_collision",
                    "severity": "warning",
                    "message": f"Inclusive boundary collision at {a['max_px']}px between '{a['condition']}' and '{b['condition']}'.",
                })
            elif b["max_px"] is not None and a["min_px"] is not None and b["max_px"] == a["min_px"]:
                overlaps += 1
                findings.append({
                    "code": "boundary_collision",
                    "severity": "warning",
                    "message": f"Inclusive boundary collision at {b['max_px']}px between '{b['condition']}' and '{a['condition']}'.",
                })

    penalties = {"error": 25, "warning": 12, "info": 4}
    score = max(0, 100 - sum(penalties.get(item["severity"], 0) for item in findings))
    return {
        "score": score,
        "query_count": len(queries),
        "container_query_count": sum(1 for q in queries if q["kind"] == "container"),
        "media_query_count": sum(1 for q in queries if q["kind"] == "media"),
        "boundary_collisions": overlaps,
        "findings": findings,
    }


def audit_breakpoint_list(breakpoints_px: list[float]) -> dict[str, Any]:
    """Audit numeric breakpoint values for duplicates, tight spacing, and tier coverage."""
    if not isinstance(breakpoints_px, list) or not breakpoints_px:
        raise ValueError("breakpoints_px must be a non-empty list.")
    vals = [float(v) for v in breakpoints_px]
    if any(v <= 0 for v in vals):
        raise ValueError("All breakpoints must be positive numbers.")
    sorted_vals = sorted(vals)
    unique = sorted(set(vals))
    duplicates = sorted({v for v in vals if vals.count(v) > 1})
    tight_pairs: list[list[float]] = []
    large_gaps: list[list[float]] = []

    for i in range(len(unique) - 1):
        diff = unique[i + 1] - unique[i]
        if diff < 80.0:
            tight_pairs.append([unique[i], unique[i + 1]])
        elif diff > 560.0:
            large_gaps.append([unique[i], unique[i + 1]])

    return {
        "count": len(sorted_vals),
        "sorted_breakpoints": sorted_vals,
        "duplicates": duplicates,
        "tight_pairs": tight_pairs,
        "large_gaps": large_gaps,
        "has_mobile_tier": any(v <= 640 for v in unique),
        "has_desktop_tier": any(v >= 1024 for v in unique),
    }


def build_coverage_map(
    css: str,
    sample_widths_px: list[int] | None = None,
) -> dict[str, Any]:
    """Map standard sample viewport widths to matching @media/@container rules."""
    extracted = extract_queries(css)
    widths = sample_widths_px if sample_widths_px else list(STANDARD_VIEWPORTS)
    coverage: dict[str, list[str]] = {}
    for w in widths:
        matched: list[str] = []
        for q in extracted["queries"]:
            if q["contradictory"]:
                continue
            if q["min_px"] is None and q["max_px"] is None:
                continue
            lo_ok = True if q["min_px"] is None else w >= float(q["min_px"])
            hi_ok = True if q["max_px"] is None else w <= float(q["max_px"])
            if lo_ok and hi_ok:
                matched.append(f"@{q['kind']} {q['condition']}")
        coverage[f"{w}px"] = matched
    return {
        "sample_widths_px": widths,
        "coverage": coverage,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocation by name."""
    args = arguments or {}
    try:
        if name == "audit_responsive_css":
            data = audit_responsive_css(css=args["css"])
        elif name == "extract_queries":
            data = extract_queries(css=args["css"])
        elif name == "audit_breakpoint_list":
            data = audit_breakpoint_list(breakpoints_px=args["breakpoints_px"])
        elif name == "build_coverage_map":
            data = build_coverage_map(css=args["css"], sample_widths_px=args.get("sample_widths_px"))
        else:
            return {"ok": False, "plugin": PLUGIN_ID, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin": PLUGIN_ID, "tool": name, "result": data}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="CSS Container-Query & Breakpoint Auditor CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specification as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments.")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, indent=2, ensure_ascii=False))
        return 0
    if not parsed.tool:
        parser.error("Specify --list-tools or --tool <name>.")
    try:
        arguments = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}), file=sys.stderr)
        return 2
    if not isinstance(arguments, dict):
        print(json.dumps({"ok": False, "error": "--args must be a JSON object."}), file=sys.stderr)
        return 2

    response = handle_tool_call(parsed.tool, arguments)
    print(json.dumps(response, indent=2, ensure_ascii=False))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
