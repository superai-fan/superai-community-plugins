"""Pure-stdlib CSS @keyframes and transition GPU-compositing performance linter."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-css-anim-perf-qa"

_COMMENT_RE = re.compile(r"/\*.*?\*/", re.DOTALL)
_DUR_RE = re.compile(r"(\d+(?:\.\d+)?)(ms|s)\b", re.IGNORECASE)
_BLUR_RE = re.compile(r"blur\(\s*(\d+(?:\.\d+)?)px\s*\)", re.IGNORECASE)

_COMPOSITOR_PROPS: frozenset[str] = frozenset({
    "transform", "translate", "rotate", "scale", "opacity", "clip-path",
})
_LAYOUT_PROPS: dict[str, str] = {
    "width": "Use transform: scaleX(...) with transform-origin.",
    "height": "Use transform: scaleY(...) or max-height sparingly with FLIP technique.",
    "top": "Use transform: translateY(...).",
    "bottom": "Use transform: translateY(...).",
    "left": "Use transform: translateX(...).",
    "right": "Use transform: translateX(...).",
    "margin": "Use transform: translate(...) instead of animating margin.",
    "margin-top": "Use transform: translateY(...).",
    "margin-left": "Use transform: translateX(...).",
    "padding": "Animate transform scale or inner wrapper opacity.",
    "font-size": "Use transform: scale(...) for smooth zoom effects.",
    "border-width": "Use transform or pseudo-element opacity.",
    "flex-basis": "Use transform: translate/scale with FLIP transitions.",
}
_PAINT_PROPS: dict[str, str] = {
    "box-shadow": "Fade opacity on a pre-rendered ::after pseudo-element carrying the shadow.",
    "background": "Cross-fade layered pseudo-element opacity.",
    "background-color": "Acceptable for brief micro-interactions; prefer opacity layers on huge surfaces.",
    "filter": "Keep blur radii small or animate opacity on a pre-blurred layer.",
    "color": "Acceptable for small text hover states; avoid animating large trees.",
    "border-color": "Prefer opacity or lightweight outline transitions on large grids.",
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_animations",
        "description": "Extract @keyframes blocks, transitions, animations, and will-change rules from raw CSS.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string"},
            },
            "required": ["css"],
        },
    },
    {
        "name": "classify_animated_property",
        "description": "Classify a CSS property into compositor, paint, or layout cost tier with advice.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "property": {"type": "string"},
            },
            "required": ["property"],
        },
    },
    {
        "name": "audit_animation_perf",
        "description": "Audit CSS keyframes and transitions for layout thrashing, transition:all, duration, blur, and reduced-motion.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string"},
                "max_ui_duration_ms": {"type": "number"},
            },
            "required": ["css"],
        },
    },
    {
        "name": "suggest_gpu_rewrites",
        "description": "Return GPU-friendly transform/opacity alternatives for all flagged animated properties in CSS.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string"},
            },
            "required": ["css"],
        },
    },
    {
        "name": "generate_reduced_motion_css",
        "description": "Generate an accessible @media (prefers-reduced-motion: reduce) CSS fallback block.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "aggressive": {"type": "boolean"},
            },
        },
    },
]


def _read_balanced(text: str, start: int) -> tuple[str, int]:
    depth = 0
    i = start
    n = len(text)
    while i < n:
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                return text[start + 1 : i], i + 1
        i += 1
    raise ValueError("Unclosed '{' in CSS")


def _parse_decls(body: str) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    for stmt in body.split(";"):
        if ":" in stmt:
            k, v = stmt.split(":", 1)
            pk = k.strip().lower()
            if pk:
                out.append((pk, v.strip()))
    return out


def _max_duration_ms(value: str) -> float:
    best = 0.0
    for num_s, unit in _DUR_RE.findall(value):
        val = float(num_s)
        ms = val if unit.lower() == "ms" else val * 1000.0
        if ms > best:
            best = ms
    return best


def classify_animated_property(property: str) -> dict[str, Any]:
    """Classify a CSS property by browser rendering pipeline cost."""
    p = property.strip().lower()
    if p in _COMPOSITOR_PROPS:
        return {"property": p, "tier": "compositor", "gpu_friendly": True, "advice": "Runs cleanly on the compositor thread."}
    if p in _LAYOUT_PROPS:
        return {"property": p, "tier": "layout", "gpu_friendly": False, "advice": _LAYOUT_PROPS[p]}
    if p in _PAINT_PROPS:
        return {"property": p, "tier": "paint", "gpu_friendly": False, "advice": _PAINT_PROPS[p]}
    if p == "all":
        return {"property": p, "tier": "layout", "gpu_friendly": False, "advice": "Avoid 'transition: all'; list explicit compositor properties like transform and opacity."}
    return {"property": p, "tier": "unknown", "gpu_friendly": False, "advice": "Verify whether this property triggers paint or layout in target browsers."}


def extract_animations(css: str) -> dict[str, Any]:
    """Extract @keyframes, transition, animation, and will-change rules from CSS."""
    if not isinstance(css, str):
        raise ValueError("css must be a string")
    cleaned = _COMMENT_RE.sub("", css)
    has_reduced_motion = "prefers-reduced-motion" in cleaned.lower()
    keyframes: list[dict[str, Any]] = []
    transitions: list[dict[str, Any]] = []
    animations: list[dict[str, Any]] = []
    will_change: list[dict[str, str]] = []

    def _walk(text: str) -> None:
        i = 0
        n = len(text)
        while i < n:
            bo = text.find("{", i)
            if bo == -1:
                break
            header = text[i:bo].strip()
            body, i = _read_balanced(text, bo)
            hlow = header.lower()
            if hlow.startswith("@keyframes") or hlow.startswith("@-webkit-keyframes"):
                kf_name = header.split(None, 1)[1].strip() if len(header.split(None, 1)) > 1 else "unnamed"
                props: set[str] = set()
                blur_px: list[float] = []
                k_i = 0
                while k_i < len(body):
                    kbo = body.find("{", k_i)
                    if kbo == -1:
                        break
                    kbody, k_i = _read_balanced(body, kbo)
                    for prop, val in _parse_decls(kbody):
                        props.add(prop)
                        for bm in _BLUR_RE.findall(val):
                            blur_px.append(float(bm))
                keyframes.append({"name": kf_name, "properties": sorted(props), "max_blur_px": max(blur_px) if blur_px else 0.0})
            elif hlow.startswith("@media"):
                _walk(body)
            else:
                for prop, val in _parse_decls(body):
                    if prop == "transition":
                        transitions.append({"selector": header, "value": val, "max_duration_ms": _max_duration_ms(val)})
                    elif prop == "transition-property":
                        transitions.append({"selector": header, "value": val, "max_duration_ms": 0.0})
                    elif prop == "animation":
                        animations.append({"selector": header, "value": val, "max_duration_ms": _max_duration_ms(val)})
                    elif prop == "will-change":
                        will_change.append({"selector": header, "value": val})

    _walk(cleaned)
    return {
        "has_reduced_motion": has_reduced_motion,
        "keyframe_count": len(keyframes),
        "transition_count": len(transitions),
        "animation_count": len(animations),
        "will_change_count": len(will_change),
        "keyframes": keyframes,
        "transitions": transitions,
        "animations": animations,
        "will_change": will_change,
    }


def audit_animation_perf(css: str, max_ui_duration_ms: float = 1000.0) -> dict[str, Any]:
    """Audit CSS animations and transitions for compositing performance and accessibility."""
    ext = extract_animations(css)
    findings: list[dict[str, str]] = []

    for kf in ext["keyframes"]:
        if kf["max_blur_px"] >= 16.0:
            findings.append({"severity": "warning", "code": "heavy_blur_filter", "target": kf["name"], "message": f"@keyframes '{kf['name']}' animates blur({kf['max_blur_px']}px)"})
        for prop in kf["properties"]:
            cls = classify_animated_property(prop)
            if cls["tier"] == "layout":
                findings.append({"severity": "error", "code": "layout_thrash_keyframe", "target": f"{kf['name']}:{prop}", "message": f"Animating '{prop}' triggers expensive layout reflow. {cls['advice']}"})
            elif cls["tier"] == "paint":
                findings.append({"severity": "warning", "code": "paint_heavy_keyframe", "target": f"{kf['name']}:{prop}", "message": f"Animating '{prop}' triggers repaint. {cls['advice']}"})

    for tr in ext["transitions"]:
        vlow = tr["value"].lower()
        if re.search(r"\ball\b", vlow):
            findings.append({"severity": "error", "code": "transition_all", "target": tr["selector"], "message": "Avoid 'transition: all'; animate only explicit GPU-friendly properties"})
        else:
            for item in vlow.split(","):
                first_tok = item.strip().split()[0] if item.strip() else ""
                if first_tok and not _DUR_RE.match(first_tok):
                    cls = classify_animated_property(first_tok)
                    if cls["tier"] == "layout":
                        findings.append({"severity": "error", "code": "layout_thrash_transition", "target": f"{tr['selector']}:{first_tok}", "message": cls["advice"]})
        if tr["max_duration_ms"] > max_ui_duration_ms:
            findings.append({"severity": "warning", "code": "long_ui_transition", "target": tr["selector"], "message": f"Transition duration {tr['max_duration_ms']}ms exceeds {max_ui_duration_ms}ms UI cap"})

    for wc in ext["will_change"]:
        props = [x.strip() for x in wc["value"].split(",") if x.strip()]
        if wc["selector"].strip() == "*" or "all" in [p.lower() for p in props] or len(props) > 3:
            findings.append({"severity": "warning", "code": "overbroad_will_change", "target": wc["selector"], "message": "Overbroad will-change wastes GPU memory layers"})

    has_motion = bool(ext["keyframes"] or ext["transitions"] or ext["animations"])
    if has_motion and not ext["has_reduced_motion"]:
        findings.append({"severity": "warning", "code": "missing_reduced_motion", "message": "Add @media (prefers-reduced-motion: reduce) fallback", "target": "stylesheet"})

    weights = {"error": 18, "warning": 8}
    score = max(0, 100 - sum(weights.get(f["severity"], 5) for f in findings))
    grade = "A" if score >= 90 else "B" if score >= 75 else "C" if score >= 60 else "D" if score >= 40 else "F"
    return {
        "score": score,
        "grade": grade,
        "finding_count": len(findings),
        "has_reduced_motion": ext["has_reduced_motion"],
        "findings": findings,
    }


def suggest_gpu_rewrites(css: str) -> dict[str, Any]:
    """Return GPU-friendly rewrite advice for flagged properties in CSS."""
    audit = audit_animation_perf(css)
    rewrites: list[dict[str, str]] = []
    seen: set[str] = set()
    for f in audit["findings"]:
        if f["code"] in ("layout_thrash_keyframe", "paint_heavy_keyframe", "layout_thrash_transition", "transition_all"):
            key = f["target"]
            if key not in seen:
                seen.add(key)
                rewrites.append({"target": key, "code": f["code"], "suggestion": f["message"]})
    return {
        "rewrite_count": len(rewrites),
        "rewrites": rewrites,
    }


def generate_reduced_motion_css(aggressive: bool = False) -> dict[str, Any]:
    """Generate a clean @media (prefers-reduced-motion: reduce) CSS snippet."""
    dur = "0.01ms" if aggressive else "120ms"
    css = (
        "@media (prefers-reduced-motion: reduce) {\n"
        "  *, *::before, *::after {\n"
        f"    animation-duration: {dur} !important;\n"
        "    animation-iteration-count: 1 !important;\n"
        f"    transition-duration: {dur} !important;\n"
        "    scroll-behavior: auto !important;\n"
        "  }\n"
        "}\n"
    )
    return {"aggressive": aggressive, "css": css}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "extract_animations":
            res = extract_animations(args["css"])
        elif tool_name == "classify_animated_property":
            res = classify_animated_property(args["property"])
        elif tool_name == "audit_animation_perf":
            res = audit_animation_perf(args["css"], max_ui_duration_ms=float(args.get("max_ui_duration_ms", 1000.0)))
        elif tool_name == "suggest_gpu_rewrites":
            res = suggest_gpu_rewrites(args["css"])
        elif tool_name == "generate_reduced_motion_css":
            res = generate_reduced_motion_css(aggressive=bool(args.get("aggressive", False)))
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline CSS animation perf auditor")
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
