"""Pure-stdlib fluid typography and spacing CSS clamp() generator and auditor."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-css-clamp-scale"

_TYPE_STEPS: list[tuple[str, int]] = [
    ("xs", -2),
    ("sm", -1),
    ("base", 0),
    ("lg", 1),
    ("xl", 2),
    ("2xl", 3),
    ("3xl", 4),
    ("4xl", 5),
]
_CLAMP_RE = re.compile(
    r"clamp\(\s*([+-]?\d+(?:\.\d+)?)(rem|px)\s*,\s*(.+?)\s*,\s*([+-]?\d+(?:\.\d+)?)(rem|px)\s*\)",
    re.IGNORECASE,
)
_PREF_TERM_RE = re.compile(r"([+-]?\s*\d+(?:\.\d+)?)\s*(rem|px|vw)", re.IGNORECASE)
_DEFAULT_VIEWPORTS: tuple[int, ...] = (320, 375, 640, 768, 1024, 1280, 1440, 1920)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "generate_clamp",
        "description": "Compute a fluid CSS clamp(min, preferred, max) expression from min/max sizes and viewport widths.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "min_px": {"type": "number"},
                "max_px": {"type": "number"},
                "min_vp": {"type": "number"},
                "max_vp": {"type": "number"},
                "root_font_px": {"type": "number"},
            },
            "required": ["min_px", "max_px"],
        },
    },
    {
        "name": "generate_modular_type_scale",
        "description": "Generate a fluid modular typography scale (xs..4xl) and :root CSS custom-property tokens.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "min_base_px": {"type": "number"},
                "max_base_px": {"type": "number"},
                "min_ratio": {"type": "number"},
                "max_ratio": {"type": "number"},
                "min_vp": {"type": "number"},
                "max_vp": {"type": "number"},
                "root_font_px": {"type": "number"},
                "prefix": {"type": "string"},
            },
        },
    },
    {
        "name": "generate_spacing_scale",
        "description": "Generate a fluid CSS spacing custom-property ladder using clamp().",
        "inputSchema": {
            "type": "object",
            "properties": {
                "multipliers": {"type": "array", "items": {"type": "number"}},
                "min_base_px": {"type": "number"},
                "max_base_px": {"type": "number"},
                "min_vp": {"type": "number"},
                "max_vp": {"type": "number"},
                "root_font_px": {"type": "number"},
                "prefix": {"type": "string"},
            },
        },
    },
    {
        "name": "audit_clamp_accessibility",
        "description": "Audit a CSS clamp() formula for WCAG 1.4.4 200% zoom safety and valid min/max bounds.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "expression": {"type": "string"},
                "root_font_px": {"type": "number"},
            },
            "required": ["expression"],
        },
    },
    {
        "name": "sample_clamp_viewports",
        "description": "Evaluate rendered pixel sizes for a CSS clamp() formula across viewport widths.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "expression": {"type": "string"},
                "viewports": {"type": "array", "items": {"type": "number"}},
                "root_font_px": {"type": "number"},
            },
            "required": ["expression"],
        },
    },
]


def _fmt_num(val: float, digits: int = 4) -> str:
    text = f"{val:.{digits}f}".rstrip("0").rstrip(".")
    return "0" if text == "-0" else text


def _to_px(num: float, unit: str, root_font_px: float) -> float:
    u = unit.lower()
    if u == "px":
        return num
    if u == "rem":
        return num * root_font_px
    raise ValueError(f"Unsupported unit: {unit}")


def generate_clamp(
    min_px: float,
    max_px: float,
    min_vp: float = 375.0,
    max_vp: float = 1280.0,
    root_font_px: float = 16.0,
) -> dict[str, Any]:
    """Compute a linear fluid CSS clamp() expression."""
    if min_vp >= max_vp:
        raise ValueError("min_vp must be strictly less than max_vp")
    if root_font_px <= 0:
        raise ValueError("root_font_px must be positive")
    if min_px <= 0 or max_px <= 0:
        raise ValueError("min_px and max_px must be positive")

    low_px, high_px = (min_px, max_px) if min_px <= max_px else (max_px, min_px)
    min_rem = min_px / root_font_px
    max_rem = max_px / root_font_px
    slope = (max_rem - min_rem) / ((max_vp - min_vp) / root_font_px)
    y_intercept = min_rem - slope * (min_vp / root_font_px)
    vw_coeff = slope * 100.0

    sign = "+" if vw_coeff >= 0 else "-"
    preferred = f"{_fmt_num(y_intercept)}rem {sign} {_fmt_num(abs(vw_coeff))}vw"
    expr = f"clamp({_fmt_num(low_px / root_font_px)}rem, {preferred}, {_fmt_num(high_px / root_font_px)}rem)"
    zoom_ratio = round(high_px / low_px, 2)
    wcag_safe = zoom_ratio <= 2.5

    return {
        "clamp": expr,
        "min_px": round(low_px, 2),
        "max_px": round(high_px, 2),
        "min_rem": round(low_px / root_font_px, 4),
        "max_rem": round(high_px / root_font_px, 4),
        "vw_slope": round(vw_coeff, 4),
        "rem_intercept": round(y_intercept, 4),
        "max_to_min_ratio": zoom_ratio,
        "wcag_zoom_safe": wcag_safe,
    }


def generate_modular_type_scale(
    min_base_px: float = 16.0,
    max_base_px: float = 18.0,
    min_ratio: float = 1.2,
    max_ratio: float = 1.25,
    min_vp: float = 375.0,
    max_vp: float = 1280.0,
    root_font_px: float = 16.0,
    prefix: str = "text",
) -> dict[str, Any]:
    """Generate a modular fluid typography scale and :root CSS snippet."""
    if min_ratio <= 1.0 or max_ratio <= 1.0:
        raise ValueError("Scale ratios must be > 1.0")
    tokens: dict[str, dict[str, Any]] = {}
    css_lines = [":root {"]
    for step_name, power in _TYPE_STEPS:
        lo = min_base_px * (min_ratio ** power)
        hi = max_base_px * (max_ratio ** power)
        spec = generate_clamp(lo, hi, min_vp=min_vp, max_vp=max_vp, root_font_px=root_font_px)
        var_name = f"--{prefix}-{step_name}"
        tokens[var_name] = spec
        css_lines.append(f"  {var_name}: {spec['clamp']};")
    css_lines.append("}")
    return {
        "token_count": len(tokens),
        "tokens": tokens,
        "css": "\n".join(css_lines) + "\n",
    }


def generate_spacing_scale(
    multipliers: list[float] | None = None,
    min_base_px: float = 16.0,
    max_base_px: float = 20.0,
    min_vp: float = 375.0,
    max_vp: float = 1280.0,
    root_font_px: float = 16.0,
    prefix: str = "space",
) -> dict[str, Any]:
    """Generate a fluid spacing token scale using CSS clamp()."""
    mults = multipliers if isinstance(multipliers, list) and multipliers else [0.5, 0.75, 1.0, 1.5, 2.0, 3.0, 4.0]
    tokens: dict[str, dict[str, Any]] = {}
    css_lines = [":root {"]
    for idx, m in enumerate(mults, start=1):
        mf = float(m)
        if mf <= 0:
            raise ValueError("multipliers must all be positive")
        spec = generate_clamp(min_base_px * mf, max_base_px * mf, min_vp=min_vp, max_vp=max_vp, root_font_px=root_font_px)
        var_name = f"--{prefix}-{idx}"
        tokens[var_name] = spec
        css_lines.append(f"  {var_name}: {spec['clamp']};")
    css_lines.append("}")
    return {
        "token_count": len(tokens),
        "tokens": tokens,
        "css": "\n".join(css_lines) + "\n",
    }


def _parse_clamp(expression: str, root_font_px: float) -> dict[str, float]:
    m = _CLAMP_RE.search(expression.strip())
    if not m:
        raise ValueError(f"Could not parse CSS clamp() expression: '{expression}'")
    min_px = _to_px(float(m.group(1)), m.group(2), root_font_px)
    max_px = _to_px(float(m.group(4)), m.group(5), root_font_px)
    pref_str = m.group(3).replace(" ", "")
    pref_rem_px = 0.0
    pref_vw = 0.0
    for val_s, unit in _PREF_TERM_RE.findall(pref_str):
        val = float(val_s)
        ul = unit.lower()
        if ul == "rem":
            pref_rem_px += val * root_font_px
        elif ul == "px":
            pref_rem_px += val
        elif ul == "vw":
            pref_vw += val
    return {
        "min_px": min_px,
        "max_px": max_px,
        "pref_const_px": pref_rem_px,
        "pref_vw": pref_vw,
        "min_unit_is_rem": 1.0 if m.group(2).lower() == "rem" else 0.0,
        "max_unit_is_rem": 1.0 if m.group(5).lower() == "rem" else 0.0,
    }


def audit_clamp_accessibility(expression: str, root_font_px: float = 16.0) -> dict[str, Any]:
    """Audit a clamp() expression for WCAG 200% zoom safety and bound validity."""
    parsed = _parse_clamp(expression, root_font_px)
    findings: list[dict[str, str]] = []
    if parsed["min_px"] > parsed["max_px"]:
        findings.append({"severity": "error", "code": "inverted_bounds", "message": "clamp() min bound exceeds max bound"})
    if parsed["min_px"] > 0 and parsed["max_px"] > parsed["min_px"] * 2.5:
        findings.append({"severity": "warning", "code": "zoom_ratio_high", "message": "Max/min ratio > 2.5x may restrict WCAG 200% zoom scaling"})
    if parsed["pref_const_px"] <= 0.0 and parsed["pref_vw"] > 0.0:
        findings.append({"severity": "error", "code": "pure_vw_preferred", "message": "Pure vw preferred value ignores browser font-size preferences; mix in rem"})
    if parsed["min_unit_is_rem"] == 0.0 or parsed["max_unit_is_rem"] == 0.0:
        findings.append({"severity": "info", "code": "px_bounds", "message": "Prefer rem bounds over px so user root font-size changes scale properly"})

    weights = {"error": 25, "warning": 12, "info": 4}
    score = max(0, 100 - sum(weights.get(f["severity"], 5) for f in findings))
    return {
        "wcag_safe": not any(f["severity"] in ("error", "warning") for f in findings),
        "score": score,
        "parsed": {
            "min_px": round(parsed["min_px"], 2),
            "max_px": round(parsed["max_px"], 2),
            "pref_const_px": round(parsed["pref_const_px"], 2),
            "pref_vw": round(parsed["pref_vw"], 4),
        },
        "findings": findings,
    }


def sample_clamp_viewports(
    expression: str,
    viewports: list[float] | None = None,
    root_font_px: float = 16.0,
) -> dict[str, Any]:
    """Evaluate computed pixel sizes of a clamp() expression across viewports."""
    parsed = _parse_clamp(expression, root_font_px)
    vps = [float(v) for v in (viewports or _DEFAULT_VIEWPORTS)]
    samples = []
    for vp in vps:
        pref = parsed["pref_const_px"] + (parsed["pref_vw"] / 100.0) * vp
        clamped = max(parsed["min_px"], min(pref, parsed["max_px"]))
        state = "min" if pref <= parsed["min_px"] else "max" if pref >= parsed["max_px"] else "fluid"
        samples.append({"viewport_px": int(round(vp)), "computed_px": round(clamped, 2), "state": state})
    return {
        "expression": expression,
        "samples": samples,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "generate_clamp":
            res = generate_clamp(
                min_px=float(args["min_px"]),
                max_px=float(args["max_px"]),
                min_vp=float(args.get("min_vp", 375.0)),
                max_vp=float(args.get("max_vp", 1280.0)),
                root_font_px=float(args.get("root_font_px", 16.0)),
            )
        elif tool_name == "generate_modular_type_scale":
            res = generate_modular_type_scale(
                min_base_px=float(args.get("min_base_px", 16.0)),
                max_base_px=float(args.get("max_base_px", 18.0)),
                min_ratio=float(args.get("min_ratio", 1.2)),
                max_ratio=float(args.get("max_ratio", 1.25)),
                min_vp=float(args.get("min_vp", 375.0)),
                max_vp=float(args.get("max_vp", 1280.0)),
                root_font_px=float(args.get("root_font_px", 16.0)),
                prefix=str(args.get("prefix", "text")),
            )
        elif tool_name == "generate_spacing_scale":
            res = generate_spacing_scale(
                multipliers=args.get("multipliers"),
                min_base_px=float(args.get("min_base_px", 16.0)),
                max_base_px=float(args.get("max_base_px", 20.0)),
                min_vp=float(args.get("min_vp", 375.0)),
                max_vp=float(args.get("max_vp", 1280.0)),
                root_font_px=float(args.get("root_font_px", 16.0)),
                prefix=str(args.get("prefix", "space")),
            )
        elif tool_name == "audit_clamp_accessibility":
            res = audit_clamp_accessibility(args["expression"], root_font_px=float(args.get("root_font_px", 16.0)))
        elif tool_name == "sample_clamp_viewports":
            res = sample_clamp_viewports(
                args["expression"],
                viewports=args.get("viewports"),
                root_font_px=float(args.get("root_font_px", 16.0)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline CSS clamp() scale generator")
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
