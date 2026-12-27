"""Offline CSS Flexbox anti-pattern and mobile-viewport linter."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-css-custom-audit"

_COMMENT_RE = re.compile(r"/\*.*?\*/", re.DOTALL)
_RULE_RE = re.compile(r"([^{}@][^{}]*?)\{([^{}]*)\}", re.DOTALL)
_DECL_RE = re.compile(r"([a-zA-Z-]+)\s*:\s*([^;]+)")
_PX_RE = re.compile(r"^\s*(\d+(?:\.\d+)?)px\s*$", re.IGNORECASE)
_VH_RE = re.compile(r"\b100vh\b", re.IGNORECASE)
_VW_RE = re.compile(r"\b100vw\b", re.IGNORECASE)
_MODERN_VH_RE = re.compile(r"\b100(?:d|s|l)vh\b", re.IGNORECASE)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_flex_rules",
        "description": "Extract CSS Flexbox containers, flex items, and sizing properties from a stylesheet.",
        "inputSchema": {
            "type": "object",
            "properties": {"css": {"type": "string"}},
            "required": ["css"],
        },
    },
    {
        "name": "audit_flex_antipatterns",
        "description": "Flag missing min-width: 0 on flex: 1 items, flex-shrink collapses, and nowrap container traps.",
        "inputSchema": {
            "type": "object",
            "properties": {"css": {"type": "string"}},
            "required": ["css"],
        },
    },
    {
        "name": "audit_mobile_viewport",
        "description": "Detect 100vh mobile browser caveats, 100vw scrollbar overflow, and wide rigid px widths.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string"},
                "viewport_width_px": {"type": "integer"},
            },
            "required": ["css"],
        },
    },
    {
        "name": "suggest_viewport_fixes",
        "description": "Generate suggested CSS replacement snippets for detected Flexbox and mobile-viewport issues.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string"},
                "viewport_width_px": {"type": "integer"},
            },
            "required": ["css"],
        },
    },
    {
        "name": "css_layout_summary",
        "description": "Combine Flexbox anti-pattern and mobile-viewport audits into an overall readiness score and report.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string"},
                "viewport_width_px": {"type": "integer"},
            },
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
        decls: dict[str, str] = {}
        raw_decls: list[tuple[str, str]] = []
        for dm in _DECL_RE.finditer(match.group(2)):
            prop = dm.group(1).strip().lower()
            val = dm.group(2).strip()
            decls[prop] = val
            raw_decls.append((prop, val))
        display = decls.get("display", "").lower()
        is_flex_container = display in {"flex", "inline-flex"}
        is_flex_item = any(p in decls for p in ("flex", "flex-grow", "flex-shrink", "flex-basis"))
        rules.append(
            {
                "selector": selector,
                "decls": decls,
                "raw_decls": raw_decls,
                "is_flex_container": is_flex_container,
                "is_flex_item": is_flex_item,
            }
        )
    return rules


def _parse_px(val: str | None) -> float | None:
    if not val:
        return None
    m = _PX_RE.match(val.replace("!important", ""))
    return float(m.group(1)) if m else None


def _is_zero_len(val: str | None) -> bool:
    if not val:
        return False
    cleaned = val.replace("!important", "").strip().lower()
    return cleaned in {"0", "0px", "0rem", "0em", "0%"}


def _extract_flex_rules(args: dict[str, Any]) -> dict[str, Any]:
    css = args.get("css")
    if not isinstance(css, str):
        raise ValueError("css must be a string")
    rules = _parse_rules(css)
    containers = [
        {
            "selector": r["selector"],
            "flex_direction": r["decls"].get("flex-direction", "row"),
            "flex_wrap": r["decls"].get("flex-wrap", "nowrap"),
            "gap": r["decls"].get("gap"),
        }
        for r in rules
        if r["is_flex_container"]
    ]
    items = [
        {
            "selector": r["selector"],
            "flex": r["decls"].get("flex"),
            "flex_grow": r["decls"].get("flex-grow"),
            "flex_shrink": r["decls"].get("flex-shrink"),
            "min_width": r["decls"].get("min-width"),
            "min_height": r["decls"].get("min-height"),
        }
        for r in rules
        if r["is_flex_item"]
    ]
    return {
        "rule_count": len(rules),
        "flex_container_count": len(containers),
        "flex_item_count": len(items),
        "containers": containers,
        "items": items,
    }


def _audit_flex_antipatterns(args: dict[str, Any]) -> dict[str, Any]:
    css = args.get("css")
    if not isinstance(css, str):
        raise ValueError("css must be a string")
    rules = _parse_rules(css)
    findings: list[dict[str, Any]] = []
    penalty = 0

    for rule in rules:
        sel = rule["selector"]
        d = rule["decls"]
        if rule["is_flex_item"]:
            flex_val = d.get("flex", "").lower().strip()
            grow_val = d.get("flex-grow", "").strip()
            is_growing = grow_val not in {"", "0"} or flex_val.startswith("1") or flex_val.startswith("2") or flex_val == "auto"
            has_min_w_zero = _is_zero_len(d.get("min-width"))
            has_min_h_zero = _is_zero_len(d.get("min-height"))
            if is_growing and not has_min_w_zero and not has_min_h_zero:
                findings.append(
                    {
                        "code": "missing_min_width_zero",
                        "severity": "medium",
                        "selector": sel,
                        "message": "Growing flex item lacks min-width: 0 (or min-height: 0 in column flex), risking content overflow.",
                    }
                )
                penalty += 10
            if d.get("flex-shrink", "").strip() in {"1", ""} and ("width" in d or "flex-basis" in d):
                w_px = _parse_px(d.get("width")) or _parse_px(d.get("flex-basis"))
                if w_px is not None and w_px >= 120 and "min-width" not in d and d.get("flex-shrink", "").strip() != "0":
                    findings.append(
                        {
                            "code": "flex_shrink_collapse_risk",
                            "severity": "low",
                            "selector": sel,
                            "width_px": w_px,
                            "message": f"Flex item with fixed {int(w_px)}px basis/width may collapse without flex-shrink: 0 or min-width.",
                        }
                    )
                    penalty += 5
            if d.get("overflow", "").lower() in {"hidden", "clip"} and is_growing and not has_min_w_zero:
                findings.append(
                    {
                        "code": "flex_truncate_without_min_zero",
                        "severity": "medium",
                        "selector": sel,
                        "message": "overflow: hidden on flex item often fails to truncate without min-width: 0.",
                    }
                )
                penalty += 8

        if rule["is_flex_container"]:
            direction = d.get("flex-direction", "row").lower()
            wrap = d.get("flex-wrap", "nowrap").lower()
            w_px = _parse_px(d.get("width"))
            if direction.startswith("row") and wrap == "nowrap" and "gap" in d and "overflow-x" not in d:
                findings.append(
                    {
                        "code": "flex_row_nowrap_no_scroll",
                        "severity": "low",
                        "selector": sel,
                        "message": "Flex row uses implicit nowrap with gap and no overflow-x guard; verify narrow viewports.",
                    }
                )
                penalty += 4
            if w_px is not None and w_px > 360 and wrap == "nowrap":
                findings.append(
                    {
                        "code": "rigid_flex_container_width",
                        "severity": "medium",
                        "selector": sel,
                        "width_px": w_px,
                        "message": f"Non-wrapping flex container has rigid width {int(w_px)}px.",
                    }
                )
                penalty += 10

    score = max(0, 100 - penalty)
    return {
        "finding_count": len(findings),
        "score": score,
        "findings": findings,
    }


def _audit_mobile_viewport(args: dict[str, Any]) -> dict[str, Any]:
    css = args.get("css")
    if not isinstance(css, str):
        raise ValueError("css must be a string")
    vp_width = args.get("viewport_width_px", 375)
    if not isinstance(vp_width, int) or vp_width <= 0:
        raise ValueError("viewport_width_px must be a positive integer")

    rules = _parse_rules(css)
    findings: list[dict[str, Any]] = []
    penalty = 0

    for rule in rules:
        sel = rule["selector"]
        d = rule["decls"]
        for prop in ("height", "min-height", "max-height"):
            vals = [v for p, v in rule["raw_decls"] if p == prop]
            has_100vh = any(_VH_RE.search(v) for v in vals)
            has_modern = any(_MODERN_VH_RE.search(v) for v in vals)
            if has_100vh and not has_modern:
                findings.append(
                    {
                        "code": "mobile_100vh_caveat",
                        "severity": "medium",
                        "selector": sel,
                        "property": prop,
                        "message": f"{prop}: 100vh can clip behind mobile browser UI; add 100dvh or 100svh fallback.",
                    }
                )
                penalty += 10

        for prop in ("width", "min-width"):
            val = d.get(prop)
            if val and _VW_RE.search(val):
                findings.append(
                    {
                        "code": "horizontal_100vw_overflow",
                        "severity": "medium",
                        "selector": sel,
                        "property": prop,
                        "message": f"{prop}: 100vw includes scrollbar width and can cause horizontal overflow.",
                    }
                )
                penalty += 9
            px = _parse_px(val)
            if px is not None and px > vp_width:
                findings.append(
                    {
                        "code": "fixed_px_overflow_trap",
                        "severity": "high",
                        "selector": sel,
                        "property": prop,
                        "width_px": px,
                        "viewport_width_px": vp_width,
                        "message": f"{prop}: {int(px)}px exceeds mobile viewport ({vp_width}px); use max-width: 100% or fluid units.",
                    }
                )
                penalty += 15

        if d.get("overflow", "").lower() == "overlay":
            findings.append(
                {
                    "code": "deprecated_overflow_overlay",
                    "severity": "low",
                    "selector": sel,
                    "message": "overflow: overlay is deprecated; use overflow: auto.",
                }
            )
            penalty += 4

    score = max(0, 100 - penalty)
    return {
        "viewport_width_px": vp_width,
        "finding_count": len(findings),
        "score": score,
        "findings": findings,
    }


def _suggest_viewport_fixes(args: dict[str, Any]) -> dict[str, Any]:
    flex = _audit_flex_antipatterns(args)
    mobile = _audit_mobile_viewport(args)
    patches: list[dict[str, str]] = []
    for f in flex["findings"]:
        if f["code"] in {"missing_min_width_zero", "flex_truncate_without_min_zero"}:
            patches.append({"selector": f["selector"], "code": f["code"], "suggestion": f"{f['selector']} {{ min-width: 0; }}"})
        elif f["code"] == "flex_shrink_collapse_risk":
            patches.append({"selector": f["selector"], "code": f["code"], "suggestion": f"{f['selector']} {{ flex-shrink: 0; }}"})
        elif f["code"] == "rigid_flex_container_width":
            patches.append({"selector": f["selector"], "code": f["code"], "suggestion": f"{f['selector']} {{ flex-wrap: wrap; max-width: 100%; }}"})
    for f in mobile["findings"]:
        if f["code"] == "mobile_100vh_caveat":
            patches.append({"selector": f["selector"], "code": f["code"], "suggestion": f"{f['selector']} {{ {f['property']}: 100vh; {f['property']}: 100dvh; }}"})
        elif f["code"] == "horizontal_100vw_overflow":
            patches.append({"selector": f["selector"], "code": f["code"], "suggestion": f"{f['selector']} {{ {f['property']}: 100%; }}"})
        elif f["code"] == "fixed_px_overflow_trap":
            patches.append({"selector": f["selector"], "code": f["code"], "suggestion": f"{f['selector']} {{ width: 100%; max-width: {int(f['width_px'])}px; }}"})
    return {"patch_count": len(patches), "patches": patches}


def _css_layout_summary(args: dict[str, Any]) -> dict[str, Any]:
    flex = _audit_flex_antipatterns(args)
    mobile = _audit_mobile_viewport(args)
    fixes = _suggest_viewport_fixes(args)
    overall = round((flex["score"] * 0.5) + (mobile["score"] * 0.5))
    return {
        "overall_score": overall,
        "flex_audit": flex,
        "mobile_audit": mobile,
        "patches": fixes["patches"],
    }


_HANDLERS = {
    "extract_flex_rules": _extract_flex_rules,
    "audit_flex_antipatterns": _audit_flex_antipatterns,
    "audit_mobile_viewport": _audit_mobile_viewport,
    "suggest_viewport_fixes": _suggest_viewport_fixes,
    "css_layout_summary": _css_layout_summary,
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
    parser = argparse.ArgumentParser(description="Offline CSS Flexbox and mobile-viewport linter.")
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
