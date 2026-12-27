"""CSS Animation GPU-Compositor Perf Auditor.

Clean-room pure Python 3.12 stdlib static auditor checking @keyframes,
transition, animation, and will-change rules for layout thrashing, paint-heavy
effects, missing prefers-reduced-motion overrides, and frame-budget risks.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-css-anim-budget"

COMPOSITOR_PROPS: frozenset[str] = frozenset({
    "transform", "opacity", "translate", "scale", "rotate", "clip-path",
})
PAINT_PROPS: frozenset[str] = frozenset({
    "color", "background", "background-color", "border-color", "box-shadow",
    "text-shadow", "filter", "backdrop-filter", "outline-color", "fill", "stroke",
})
LAYOUT_PROPS: frozenset[str] = frozenset({
    "top", "right", "bottom", "left", "width", "height", "min-width", "min-height",
    "max-width", "max-height", "margin", "margin-top", "margin-right", "margin-bottom",
    "margin-left", "padding", "padding-top", "padding-right", "padding-bottom",
    "padding-left", "font-size", "line-height", "gap", "border-width",
})

PROPERTY_ALTERNATIVES: dict[str, str] = {
    "top": "transform: translateY(...)",
    "bottom": "transform: translateY(...)",
    "left": "transform: translateX(...)",
    "right": "transform: translateX(...)",
    "width": "transform: scaleX(...) or grid-template-columns",
    "height": "transform: scaleY(...) or grid-template-rows: 0fr -> 1fr",
    "margin": "transform: translate(...)",
    "margin-left": "transform: translateX(...)",
    "margin-top": "transform: translateY(...)",
    "box-shadow": "animate opacity on a pseudo-element holding the shadow",
    "filter": "limit blur radius or swap pre-rendered layers via opacity",
    "backdrop-filter": "animate overlay opacity instead of blur radius",
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_animation_css",
        "description": "Audit CSS @keyframes, transition, and will-change rules for compositor efficiency and reduced-motion hygiene.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string", "description": "Raw CSS stylesheet text."},
            },
            "required": ["css"],
        },
    },
    {
        "name": "classify_css_property",
        "description": "Classify a CSS property by rendering cost (compositor/paint/layout) and suggest cheaper alternatives.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "property": {"type": "string"},
            },
            "required": ["property"],
        },
    },
    {
        "name": "suggest_reduced_motion_patch",
        "description": "Emit a standards-compliant @media (prefers-reduced-motion: reduce) CSS fallback override block.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "selectors": {"type": "array", "items": {"type": "string"}},
                "duration_ms": {"type": "integer", "description": "Fallback duration in ms (default 1)."},
            },
        },
    },
    {
        "name": "evaluate_frame_budget",
        "description": "Estimate animation frame-budget risk against 60fps (16.67ms) or 120fps (8.33ms) targets.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "target_fps": {"type": "integer", "enum": [30, 60, 120]},
                "layout_count": {"type": "integer"},
                "paint_count": {"type": "integer"},
                "compositor_count": {"type": "integer"},
            },
        },
    },
]


def _strip_comments(css: str) -> str:
    return re.sub(r"/\*.*?\*/", "", css, flags=re.S)


def classify_css_property(prop: str) -> dict[str, Any]:
    """Classify a single CSS property into compositor, paint, layout, or unknown."""
    clean = prop.strip().lower()
    if not clean:
        raise ValueError("property must be a non-empty string.")
    if clean in COMPOSITOR_PROPS:
        tier, cost_ms = "compositor", 0.3
    elif clean in LAYOUT_PROPS:
        tier, cost_ms = "layout", 4.5
    elif clean in PAINT_PROPS:
        tier, cost_ms = "paint", 2.0
    else:
        tier, cost_ms = "other", 1.0
    return {
        "property": clean,
        "tier": tier,
        "estimated_cost_ms": cost_ms,
        "gpu_friendly": tier == "compositor",
        "alternative": PROPERTY_ALTERNATIVES.get(clean),
    }


def _extract_keyframes_blocks(css: str) -> list[tuple[str, str]]:
    blocks: list[tuple[str, str]] = []
    for match in re.finditer(r"@keyframes\s+([a-zA-Z0-9_-]+)\s*\{", css):
        name = match.group(1)
        depth = 1
        pos = match.end()
        while pos < len(css) and depth > 0:
            if css[pos] == "{":
                depth += 1
            elif css[pos] == "}":
                depth -= 1
            pos += 1
        blocks.append((name, css[match.end() : pos - 1]))
    return blocks


def audit_animation_css(css: str) -> dict[str, Any]:
    """Inspect CSS animations and transitions for jank, layout thrashing, and accessibility gaps."""
    if not isinstance(css, str) or not css.strip():
        raise ValueError("css must be a non-empty string.")
    cleaned = _strip_comments(css)
    low = cleaned.lower()
    findings: list[dict[str, str]] = []
    layout_hits = 0
    paint_hits = 0
    compositor_hits = 0

    for kf_name, body in _extract_keyframes_blocks(cleaned):
        props = set(re.findall(r"([a-z-]+)\s*[:]", body.lower()))
        for prop in sorted(props):
            info = classify_css_property(prop)
            if info["tier"] == "layout":
                layout_hits += 1
                alt = f" Consider {info['alternative']}." if info["alternative"] else ""
                findings.append({
                    "code": "keyframe_layout_thrash",
                    "severity": "error",
                    "message": f"@keyframes {kf_name} animates layout property '{prop}'.{alt}",
                })
            elif info["tier"] == "paint":
                paint_hits += 1
                sev = "warning" if prop in ("box-shadow", "filter", "backdrop-filter") else "info"
                findings.append({
                    "code": "keyframe_paint_cost",
                    "severity": sev,
                    "message": f"@keyframes {kf_name} animates paint property '{prop}'.",
                })
            elif info["tier"] == "compositor":
                compositor_hits += 1

    for match in re.finditer(r"transition(?:-property)?[:]\s*([^;{}]+)", low):
        expr = match.group(1).strip()
        if expr == "all" or expr.startswith("all "):
            findings.append({
                "code": "transition_all",
                "severity": "warning",
                "message": "Avoid 'transition: all'; explicitly list compositor properties such as transform or opacity.",
            })
            paint_hits += 1
        else:
            for tok in re.split(r"[\s,]+", expr):
                if tok in LAYOUT_PROPS:
                    layout_hits += 1
                    findings.append({
                        "code": "transition_layout_prop",
                        "severity": "warning",
                        "message": f"Transition includes layout-triggering property '{tok}'.",
                    })
                elif tok in COMPOSITOR_PROPS:
                    compositor_hits += 1
                elif tok in PAINT_PROPS:
                    paint_hits += 1

    if "will-change" in low:
        wc_matches = re.findall(r"will-change[:]\s*([^;{}]+)", low)
        if len(wc_matches) > 5:
            findings.append({
                "code": "excessive_will_change",
                "severity": "warning",
                "message": f"Found {len(wc_matches)} will-change declarations; excessive layers inflate GPU memory.",
            })
        if any("auto" != val.strip() and "all" in val for val in wc_matches):
            findings.append({
                "code": "will_change_all",
                "severity": "warning",
                "message": "Avoid 'will-change: all'; scope promotion narrowly during active interactions.",
            })

    has_motion = bool(re.search(r"@keyframes|transition[:]|animation[:]", low))
    has_reduced = "prefers-reduced-motion" in low
    if has_motion and not has_reduced:
        findings.append({
            "code": "missing_reduced_motion",
            "severity": "warning",
            "message": "Missing @media (prefers-reduced-motion: reduce) fallback for motion styles.",
        })

    if re.search(r"animation(?:-iteration-count)?[:][^;{}]*\binfinite\b", low):
        findings.append({
            "code": "infinite_animation",
            "severity": "info",
            "message": "Infinite animations consume continuous battery/GPU cycles; pause when off-screen or reduced-motion.",
        })

    penalties = {"error": 22, "warning": 12, "info": 4}
    score = max(0, 100 - sum(penalties.get(item["severity"], 0) for item in findings))
    return {
        "score": score,
        "has_reduced_motion": has_reduced,
        "counts": {
            "layout_props": layout_hits,
            "paint_props": paint_hits,
            "compositor_props": compositor_hits,
        },
        "finding_count": len(findings),
        "findings": findings,
    }


def suggest_reduced_motion_patch(
    selectors: list[str] | None = None,
    duration_ms: int = 1,
) -> dict[str, Any]:
    """Generate a @media (prefers-reduced-motion: reduce) CSS fallback block."""
    if duration_ms < 0 or duration_ms > 50:
        raise ValueError("duration_ms must be between 0 and 50.")
    target_list = selectors if selectors else ["*, *::before, *::after"]
    joined = ", ".join(s.strip() for s in target_list if s.strip())
    css = "\n".join([
        "@media (prefers-reduced-motion: reduce) {",
        f"  {joined} {{",
        f"    animation-duration: {duration_ms}ms !important;",
        "    animation-iteration-count: 1 !important;",
        f"    transition-duration: {duration_ms}ms !important;",
        "    scroll-behavior: auto !important;",
        "  }",
        "}",
    ])
    return {"selectors": target_list, "duration_ms": duration_ms, "css": css}


def evaluate_frame_budget(
    target_fps: int = 60,
    layout_count: int = 0,
    paint_count: int = 0,
    compositor_count: int = 0,
) -> dict[str, Any]:
    """Estimate frame time consumption against 30/60/120fps targets."""
    if target_fps not in (30, 60, 120):
        raise ValueError("target_fps must be 30, 60, or 120.")
    budget_ms = 1000.0 / target_fps
    used_ms = max(0, layout_count) * 4.5 + max(0, paint_count) * 2.0 + max(0, compositor_count) * 0.3
    utilization = (used_ms / budget_ms) * 100.0
    status = "smooth" if utilization <= 60.0 else ("tight" if utilization <= 100.0 else "jank_risk")
    return {
        "target_fps": target_fps,
        "budget_ms": round(budget_ms, 2),
        "estimated_used_ms": round(used_ms, 2),
        "headroom_ms": round(budget_ms - used_ms, 2),
        "utilization_pct": round(utilization, 1),
        "status": status,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocation by name."""
    args = arguments or {}
    try:
        if name == "audit_animation_css":
            data = audit_animation_css(css=args["css"])
        elif name == "classify_css_property":
            data = classify_css_property(prop=args["property"])
        elif name == "suggest_reduced_motion_patch":
            data = suggest_reduced_motion_patch(
                selectors=args.get("selectors"),
                duration_ms=int(args.get("duration_ms", 1)),
            )
        elif name == "evaluate_frame_budget":
            data = evaluate_frame_budget(
                target_fps=int(args.get("target_fps", 60)),
                layout_count=int(args.get("layout_count", 0)),
                paint_count=int(args.get("paint_count", 0)),
                compositor_count=int(args.get("compositor_count", 0)),
            )
        else:
            return {"ok": False, "plugin": PLUGIN_ID, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin": PLUGIN_ID, "tool": name, "result": data}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="CSS Animation GPU-Compositor Perf Auditor CLI")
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
