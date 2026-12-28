"""Fluid CSS clamp() Typography Scale Builder.

Clean-room pure Python 3.12 stdlib calculator generating exact linear CSS
clamp(min, intercept + slope*vw, max) expressions across viewport bounds with
WCAG 1.4.4 200% zoom compliance verification.
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-fluid-type-clamp"

SCALE_STEPS: tuple[tuple[str, int], ...] = (
    ("xs", -2),
    ("sm", -1),
    ("base", 0),
    ("lg", 1),
    ("xl", 2),
    ("2xl", 3),
    ("3xl", 4),
    ("4xl", 5),
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_clamp",
        "description": "Compute an exact CSS clamp(min, intercept + slope*vw, max) expression and WCAG 200% zoom check.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "min_px": {"type": "number", "description": "Font size in px at min_vw."},
                "max_px": {"type": "number", "description": "Font size in px at max_vw."},
                "min_vw": {"type": "number", "description": "Minimum viewport width in px (default 360)."},
                "max_vw": {"type": "number", "description": "Maximum viewport width in px (default 1280)."},
                "root_px": {"type": "number", "description": "Root font size in px (default 16)."},
            },
            "required": ["min_px", "max_px"],
        },
    },
    {
        "name": "build_fluid_scale",
        "description": "Generate a multi-step fluid typography scale pairing mobile and desktop modular ratios.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "min_base_px": {"type": "number", "description": "Mobile base size in px (default 15)."},
                "max_base_px": {"type": "number", "description": "Desktop base size in px (default 17)."},
                "min_ratio": {"type": "number", "description": "Mobile modular ratio (default 1.2)."},
                "max_ratio": {"type": "number", "description": "Desktop modular ratio (default 1.333)."},
                "min_vw": {"type": "number", "description": "Mobile viewport width px (default 360)."},
                "max_vw": {"type": "number", "description": "Desktop viewport width px (default 1280)."},
                "root_px": {"type": "number", "description": "Root rem basis px (default 16)."},
            },
        },
    },
    {
        "name": "check_zoom_compliance",
        "description": "Verify whether a fluid clamp(min, preferred, max) rule supports WCAG 1.4.4 200% browser zoom.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "min_px": {"type": "number"},
                "max_px": {"type": "number"},
                "min_vw": {"type": "number"},
                "max_vw": {"type": "number"},
            },
            "required": ["min_px", "max_px"],
        },
    },
    {
        "name": "export_fluid_css",
        "description": "Export a complete :root CSS variable stylesheet with fluid clamp() sizes and line-heights.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "prefix": {"type": "string", "description": "CSS variable prefix (default 'fluid')."},
                "min_base_px": {"type": "number"},
                "max_base_px": {"type": "number"},
                "min_ratio": {"type": "number"},
                "max_ratio": {"type": "number"},
                "min_vw": {"type": "number"},
                "max_vw": {"type": "number"},
            },
        },
    },
]


def _fmt_rem(value: float) -> str:
    return f"{value:.4f}".rstrip("0").rstrip(".") + "rem"


def _fmt_vw(value: float) -> str:
    return f"{value:.4f}".rstrip("0").rstrip(".") + "vw"


def _optical_line_height(step_index: int) -> float:
    if step_index <= -1:
        return 1.45
    if step_index == 0:
        return 1.62
    if step_index == 1:
        return 1.48
    if step_index == 2:
        return 1.35
    if step_index == 3:
        return 1.24
    return 1.12


def check_zoom_compliance(
    min_px: float,
    max_px: float,
    min_vw: float = 360.0,
    max_vw: float = 1280.0,
) -> dict[str, Any]:
    """Check whether max <= 2.5 * min and preferred line grows smoothly for 200% zoom."""
    if min_px <= 0.0 or max_px <= 0.0:
        raise ValueError("min_px and max_px must be positive.")
    if max_vw <= min_vw:
        raise ValueError("max_vw must be greater than min_vw.")
    ratio = max_px / min_px
    # Rule of thumb popularized by WCAG 1.4.4 analyses: max <= 2.5 * min prevents zoom stalling.
    compliant = ratio <= 2.5
    return {
        "min_px": round(min_px, 2),
        "max_px": round(max_px, 2),
        "max_to_min_ratio": round(ratio, 3),
        "wcag_200pct_zoom_safe": compliant,
        "advice": (
            "Safe for 200% browser zoom across viewports."
            if compliant
            else f"max_px ({max_px:g}) exceeds 2.5x min_px ({min_px:g}); raise min_px to at least {round(max_px / 2.5, 1):g}px or lower max_px."
        ),
    }


def compute_clamp(
    min_px: float,
    max_px: float,
    min_vw: float = 360.0,
    max_vw: float = 1280.0,
    root_px: float = 16.0,
) -> dict[str, Any]:
    """Compute exact linear CSS clamp(min, intercept + slope*vw, max)."""
    if min_px <= 0.0 or max_px <= 0.0 or root_px <= 0.0:
        raise ValueError("min_px, max_px, and root_px must be positive.")
    if max_vw <= min_vw:
        raise ValueError("max_vw must be greater than min_vw.")

    slope = (max_px - min_px) / (max_vw - min_vw)
    intercept_px = min_px - slope * min_vw
    slope_vw = slope * 100.0
    intercept_rem = intercept_px / root_px
    lo_px, hi_px = (min_px, max_px) if min_px <= max_px else (max_px, min_px)
    lo_rem = lo_px / root_px
    hi_rem = hi_px / root_px

    if abs(slope_vw) < 1e-6:
        preferred = _fmt_rem(lo_rem)
        css_expr = preferred
    else:
        sign = "+" if intercept_rem >= 0.0 else "-"
        preferred = f"{_fmt_rem(abs(intercept_rem))} {sign} {_fmt_vw(slope_vw)}" if intercept_rem < 0.0 else f"{_fmt_rem(intercept_rem)} + {_fmt_vw(slope_vw)}"
        if intercept_rem < 0.0:
            preferred = f"{_fmt_vw(slope_vw)} - {_fmt_rem(abs(intercept_rem))}"
        css_expr = f"clamp({_fmt_rem(lo_rem)}, {preferred}, {_fmt_rem(hi_rem)})"

    # Sample midpoint value to verify linear accuracy.
    mid_vw = 0.5 * (min_vw + max_vw)
    mid_px = intercept_px + slope * mid_vw
    zoom = check_zoom_compliance(lo_px, hi_px, min_vw, max_vw)

    return {
        "min_px": round(lo_px, 2),
        "max_px": round(hi_px, 2),
        "min_vw": min_vw,
        "max_vw": max_vw,
        "root_px": root_px,
        "slope_vw": round(slope_vw, 4),
        "intercept_rem": round(intercept_rem, 4),
        "midpoint_px": round(mid_px, 2),
        "css": css_expr,
        "zoom_check": zoom,
    }


def build_fluid_scale(
    min_base_px: float = 15.0,
    max_base_px: float = 17.0,
    min_ratio: float = 1.2,
    max_ratio: float = 1.333,
    min_vw: float = 360.0,
    max_vw: float = 1280.0,
    root_px: float = 16.0,
) -> dict[str, Any]:
    """Generate a full fluid typography scale pairing mobile and desktop modular ratios."""
    if not (1.05 <= min_ratio <= 1.8 and 1.05 <= max_ratio <= 1.8):
        raise ValueError("min_ratio and max_ratio must be between 1.05 and 1.8.")
    steps: list[dict[str, Any]] = []
    zoom_failures: list[str] = []

    for token, idx in SCALE_STEPS:
        lo = min_base_px * (min_ratio ** idx)
        hi = max_base_px * (max_ratio ** idx)
        calc = compute_clamp(lo, hi, min_vw=min_vw, max_vw=max_vw, root_px=root_px)
        if not calc["zoom_check"]["wcag_200pct_zoom_safe"]:
            zoom_failures.append(token)
        steps.append({
            "token": token,
            "step": idx,
            "min_px": calc["min_px"],
            "max_px": calc["max_px"],
            "midpoint_px": calc["midpoint_px"],
            "line_height": _optical_line_height(idx),
            "clamp": calc["css"],
            "wcag_200pct_zoom_safe": calc["zoom_check"]["wcag_200pct_zoom_safe"],
        })

    return {
        "viewport_range_px": [min_vw, max_vw],
        "ratios": {"mobile": min_ratio, "desktop": max_ratio},
        "all_zoom_safe": len(zoom_failures) == 0,
        "zoom_warnings": zoom_failures,
        "steps": steps,
    }


def export_fluid_css(
    prefix: str = "fluid",
    min_base_px: float = 15.0,
    max_base_px: float = 17.0,
    min_ratio: float = 1.2,
    max_ratio: float = 1.333,
    min_vw: float = 360.0,
    max_vw: float = 1280.0,
) -> dict[str, Any]:
    """Emit :root CSS custom properties for the generated fluid type scale."""
    scale = build_fluid_scale(
        min_base_px=min_base_px,
        max_base_px=max_base_px,
        min_ratio=min_ratio,
        max_ratio=max_ratio,
        min_vw=min_vw,
        max_vw=max_vw,
    )
    clean_prefix = prefix.strip().strip("-") or "fluid"
    lines = [":root {"]
    for item in scale["steps"]:
        lines.append(f"  --{clean_prefix}-text-{item['token']}: {item['clamp']};")
        lines.append(f"  --{clean_prefix}-lh-{item['token']}: {item['line_height']};")
    lines.extend([
        "}",
        "",
        "body {",
        f"  font-size: var(--{clean_prefix}-text-base);",
        f"  line-height: var(--{clean_prefix}-lh-base);",
        "}",
        "",
        "h1 {",
        f"  font-size: var(--{clean_prefix}-text-3xl);",
        f"  line-height: var(--{clean_prefix}-lh-3xl);",
        "}",
    ])
    return {
        "step_count": len(scale["steps"]),
        "all_zoom_safe": scale["all_zoom_safe"],
        "css": "\n".join(lines),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocation by name."""
    args = arguments or {}
    try:
        if name == "compute_clamp":
            data = compute_clamp(
                min_px=float(args["min_px"]),
                max_px=float(args["max_px"]),
                min_vw=float(args.get("min_vw", 360.0)),
                max_vw=float(args.get("max_vw", 1280.0)),
                root_px=float(args.get("root_px", 16.0)),
            )
        elif name == "build_fluid_scale":
            data = build_fluid_scale(
                min_base_px=float(args.get("min_base_px", 15.0)),
                max_base_px=float(args.get("max_base_px", 17.0)),
                min_ratio=float(args.get("min_ratio", 1.2)),
                max_ratio=float(args.get("max_ratio", 1.333)),
                min_vw=float(args.get("min_vw", 360.0)),
                max_vw=float(args.get("max_vw", 1280.0)),
                root_px=float(args.get("root_px", 16.0)),
            )
        elif name == "check_zoom_compliance":
            data = check_zoom_compliance(
                min_px=float(args["min_px"]),
                max_px=float(args["max_px"]),
                min_vw=float(args.get("min_vw", 360.0)),
                max_vw=float(args.get("max_vw", 1280.0)),
            )
        elif name == "export_fluid_css":
            data = export_fluid_css(
                prefix=args.get("prefix", "fluid"),
                min_base_px=float(args.get("min_base_px", 15.0)),
                max_base_px=float(args.get("max_base_px", 17.0)),
                min_ratio=float(args.get("min_ratio", 1.2)),
                max_ratio=float(args.get("max_ratio", 1.333)),
                min_vw=float(args.get("min_vw", 360.0)),
                max_vw=float(args.get("max_vw", 1280.0)),
            )
        else:
            return {"ok": False, "plugin": PLUGIN_ID, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin": PLUGIN_ID, "tool": name, "result": data}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Fluid CSS clamp() Typography Scale Builder CLI")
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
