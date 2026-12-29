"""Baseline-Grid Vertical Rhythm Calculator.

Clean-room pure Python 3.12 stdlib calculator snapping heading, body, and
caption font sizes, line-heights, and margins to strict 4px or 8px baseline
grids, auditing off-grid drift, and emitting CSS tokens plus debug overlays.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-type-rhythm-grid"

# Default role specifications: (size_multiplier_of_body, min_leading_ratio, margin_top_units, margin_bottom_units)
ROLE_SPECS: dict[str, tuple[float, float, int, int]] = {
    "caption": (0.75, 1.33, 0, 1),
    "sm": (0.875, 1.42, 0, 1),
    "body": (1.0, 1.5, 0, 2),
    "h4": (1.125, 1.35, 2, 1),
    "h3": (1.25, 1.3, 3, 1),
    "h2": (1.5, 1.25, 4, 1),
    "h1": (2.0, 1.15, 4, 2),
    "display": (2.5, 1.1, 4, 2),
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "snap_to_baseline",
        "description": "Snap a single font size, line-height, and vertical margins onto a 4px or 8px baseline grid.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "font_size_px": {"type": "number"},
                "baseline_px": {"type": "integer", "enum": [4, 8]},
                "min_leading_ratio": {"type": "number", "description": "Minimum desired line-height ratio (default 1.35)."},
                "margin_top_px": {"type": "number"},
                "margin_bottom_px": {"type": "number"},
            },
            "required": ["font_size_px"],
        },
    },
    {
        "name": "build_rhythm_scale",
        "description": "Generate a complete baseline-snapped typography scale from caption through display.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "baseline_px": {"type": "integer", "enum": [4, 8]},
                "body_px": {"type": "number", "description": "Body font size in px (default 16)."},
            },
        },
    },
    {
        "name": "audit_rhythm_alignment",
        "description": "Audit a list of element box metrics for off-grid line-height or margin drift.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "baseline_px": {"type": "integer", "enum": [4, 8]},
                "elements": {
                    "type": "array",
                    "items": {"type": "object"},
                    "minItems": 1,
                    "description": "List of dicts ({name, line_height_px, margin_top_px, margin_bottom_px}).",
                },
            },
            "required": ["elements"],
        },
    },
    {
        "name": "export_rhythm_css",
        "description": "Export baseline-aligned CSS :root tokens, typography rules, and optional debug grid overlay.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "baseline_px": {"type": "integer", "enum": [4, 8]},
                "body_px": {"type": "number"},
                "prefix": {"type": "string", "description": "CSS variable prefix (default 'rhythm')."},
                "include_debug_grid": {"type": "boolean"},
            },
        },
    },
]


def _ceil_grid(value: float, unit: int) -> int:
    return int(math.ceil(max(0.0, value) / unit) * unit)


def _round_grid(value: float, unit: int) -> int:
    return int(round(max(0.0, value) / unit) * unit)


def snap_to_baseline(
    font_size_px: float,
    baseline_px: int = 4,
    min_leading_ratio: float = 1.35,
    margin_top_px: float = 0.0,
    margin_bottom_px: float = 0.0,
) -> dict[str, Any]:
    """Snap line-height and vertical margins to exact integer multiples of baseline_px."""
    if baseline_px not in (4, 8):
        raise ValueError("baseline_px must be 4 or 8.")
    if font_size_px <= 6.0 or font_size_px > 120.0:
        raise ValueError("font_size_px must be in (6, 120].")
    if min_leading_ratio < 1.0 or min_leading_ratio > 2.5:
        raise ValueError("min_leading_ratio must be in [1.0, 2.5].")
    if margin_top_px < 0.0 or margin_bottom_px < 0.0:
        raise ValueError("Margins must be non-negative.")

    raw_lh = font_size_px * min_leading_ratio
    snapped_lh = _ceil_grid(raw_lh, baseline_px)
    snapped_mt = _round_grid(margin_top_px, baseline_px)
    snapped_mb = _round_grid(margin_bottom_px, baseline_px)
    total_height = snapped_lh + snapped_mt + snapped_mb

    return {
        "font_size_px": round(font_size_px, 2),
        "baseline_px": baseline_px,
        "line_height_px": snapped_lh,
        "line_height_ratio": round(snapped_lh / font_size_px, 4),
        "margin_top_px": snapped_mt,
        "margin_bottom_px": snapped_mb,
        "total_vertical_px": total_height,
        "grid_units": total_height // baseline_px,
        "aligned": (total_height % baseline_px) == 0,
    }


def build_rhythm_scale(baseline_px: int = 4, body_px: float = 16.0) -> dict[str, Any]:
    """Generate a full vertical-rhythm typography scale snapped to baseline_px."""
    if baseline_px not in (4, 8):
        raise ValueError("baseline_px must be 4 or 8.")
    if not (12.0 <= body_px <= 24.0):
        raise ValueError("body_px must be between 12 and 24.")

    scale_entries: dict[str, dict[str, Any]] = {}
    for role, (mult, lead_ratio, mt_units, mb_units) in ROLE_SPECS.items():
        size = round(body_px * mult, 1)
        snapped = snap_to_baseline(
            font_size_px=size,
            baseline_px=baseline_px,
            min_leading_ratio=lead_ratio,
            margin_top_px=mt_units * baseline_px,
            margin_bottom_px=mb_units * baseline_px,
        )
        scale_entries[role] = snapped

    return {
        "baseline_px": baseline_px,
        "body_px": body_px,
        "role_count": len(scale_entries),
        "all_aligned": all(item["aligned"] for item in scale_entries.values()),
        "roles": scale_entries,
    }


def audit_rhythm_alignment(
    elements: list[dict[str, Any]],
    baseline_px: int = 4,
) -> dict[str, Any]:
    """Audit element line-heights and vertical margins for off-grid drift."""
    if baseline_px not in (4, 8):
        raise ValueError("baseline_px must be 4 or 8.")
    if not isinstance(elements, list) or not elements:
        raise ValueError("elements must be a non-empty list.")

    results: list[dict[str, Any]] = []
    misaligned_count = 0
    for idx, elem in enumerate(elements):
        name = str(elem.get("name", f"element_{idx}"))
        drifts: dict[str, float] = {}
        for field in ("line_height_px", "margin_top_px", "margin_bottom_px"):
            if field not in elem:
                continue
            val = float(elem[field])
            rem = val % baseline_px
            if rem > 1e-6 and (baseline_px - rem) > 1e-6:
                drifts[field] = round(min(rem, baseline_px - rem), 2)
        ok = len(drifts) == 0
        if not ok:
            misaligned_count += 1
        results.append({
            "name": name,
            "aligned": ok,
            "drifts_px": drifts,
            "suggested_line_height_px": _ceil_grid(float(elem["line_height_px"]), baseline_px) if "line_height_px" in elem else None,
        })

    return {
        "baseline_px": baseline_px,
        "element_count": len(results),
        "misaligned_count": misaligned_count,
        "all_aligned": misaligned_count == 0,
        "elements": results,
    }


def export_rhythm_css(
    baseline_px: int = 4,
    body_px: float = 16.0,
    prefix: str = "rhythm",
    include_debug_grid: bool = False,
) -> dict[str, Any]:
    """Export baseline-snapped CSS custom properties, prose styles, and optional debug overlay."""
    scale = build_rhythm_scale(baseline_px=baseline_px, body_px=body_px)
    clean_prefix = prefix.strip().strip("-") or "rhythm"
    lines = [":root {", f"  --{clean_prefix}-unit: {baseline_px}px;"]
    for role, info in scale["roles"].items():
        lines.append(f"  --{clean_prefix}-{role}-size: {info['font_size_px']:g}px;")
        lines.append(f"  --{clean_prefix}-{role}-lh: {info['line_height_px']}px;")
    lines.append("}")
    lines.append("")
    for role in ("body", "h1", "h2", "h3", "h4"):
        info = scale["roles"][role]
        sel = "p" if role == "body" else role
        lines.extend([
            f".prose {sel} {{",
            f"  font-size: var(--{clean_prefix}-{role}-size);",
            f"  line-height: var(--{clean_prefix}-{role}-lh);",
            f"  margin-top: {info['margin_top_px']}px;",
            f"  margin-bottom: {info['margin_bottom_px']}px;",
            "}",
        ])

    if include_debug_grid:
        lines.extend([
            "",
            ".baseline-debug {",
            "  background-image: linear-gradient(to bottom, rgba(37, 99, 235, 0.14) 1px, transparent 1px);",
            f"  background-size: 100% {baseline_px}px;",
            "}",
        ])

    return {
        "baseline_px": baseline_px,
        "include_debug_grid": include_debug_grid,
        "css": "\n".join(lines),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocation by name."""
    args = arguments or {}
    try:
        if name == "snap_to_baseline":
            data = snap_to_baseline(
                font_size_px=float(args["font_size_px"]),
                baseline_px=int(args.get("baseline_px", 4)),
                min_leading_ratio=float(args.get("min_leading_ratio", 1.35)),
                margin_top_px=float(args.get("margin_top_px", 0.0)),
                margin_bottom_px=float(args.get("margin_bottom_px", 0.0)),
            )
        elif name == "build_rhythm_scale":
            data = build_rhythm_scale(
                baseline_px=int(args.get("baseline_px", 4)),
                body_px=float(args.get("body_px", 16.0)),
            )
        elif name == "audit_rhythm_alignment":
            data = audit_rhythm_alignment(
                elements=args["elements"],
                baseline_px=int(args.get("baseline_px", 4)),
            )
        elif name == "export_rhythm_css":
            data = export_rhythm_css(
                baseline_px=int(args.get("baseline_px", 4)),
                body_px=float(args.get("body_px", 16.0)),
                prefix=args.get("prefix", "rhythm"),
                include_debug_grid=bool(args.get("include_debug_grid", False)),
            )
        else:
            return {"ok": False, "plugin": PLUGIN_ID, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin": PLUGIN_ID, "tool": name, "result": data}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Baseline-Grid Vertical Rhythm Calculator CLI")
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
