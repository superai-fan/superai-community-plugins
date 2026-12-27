"""Pure-stdlib responsive grid, spacing rhythm, fluid clamp(), and CSS Grid/Tailwind calculator."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-design-grid-calc"

DEFAULT_BREAKPOINTS: list[dict[str, Any]] = [
    {"name": "xs", "viewport": 360, "columns": 4, "gutter": 16, "margin": 16, "max_content": 328},
    {"name": "sm", "viewport": 640, "columns": 8, "gutter": 16, "margin": 24, "max_content": 592},
    {"name": "md", "viewport": 768, "columns": 8, "gutter": 20, "margin": 32, "max_content": 704},
    {"name": "lg", "viewport": 1024, "columns": 12, "gutter": 24, "margin": 32, "max_content": 960},
    {"name": "xl", "viewport": 1280, "columns": 12, "gutter": 24, "margin": 40, "max_content": 1200},
    {"name": "2xl", "viewport": 1440, "columns": 16, "gutter": 24, "margin": 48, "max_content": 1344},
]

_TW_SPACING_MAP: dict[float, str] = {
    0: "0",
    4: "1",
    8: "2",
    12: "3",
    16: "4",
    20: "5",
    24: "6",
    28: "7",
    32: "8",
    36: "9",
    40: "10",
    44: "11",
    48: "12",
    56: "14",
    64: "16",
    80: "20",
    96: "24",
    112: "28",
    128: "32",
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_grid_matrix",
        "description": "Compute column widths, gutters, margins, and multi-span widths across breakpoints.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "breakpoints": {"type": "array", "items": {"type": "object"}},
                "columns": {"type": "integer", "enum": [4, 8, 12, 16]},
                "gutter": {"type": "number", "minimum": 0},
                "margin": {"type": "number", "minimum": 0},
                "max_content": {"type": "number", "minimum": 100},
            },
        },
    },
    {
        "name": "generate_fluid_clamp",
        "description": "Compute exact linear-interpolated CSS clamp() tokens between min and max viewports.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tokens": {"type": "object", "description": "Map of token name -> [min_px, max_px]."},
                "min_vw": {"type": "number", "default": 360},
                "max_vw": {"type": "number", "default": 1440},
                "root_px": {"type": "number", "default": 16},
            },
            "required": ["tokens"],
        },
    },
    {
        "name": "build_spacing_scale",
        "description": "Build a 4px or 8px spacing rhythm scale with CSS variables and off-grid snapping audit.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "base_px": {"type": "integer", "enum": [4, 8], "default": 8},
                "steps": {"type": "array", "items": {"type": "number"}},
                "root_px": {"type": "number", "default": 16},
                "audit_values": {"type": "array", "items": {"type": "number"}, "default": []},
            },
        },
    },
    {
        "name": "emit_grid_css",
        "description": "Emit responsive CSS Grid rules and matching Tailwind utility class mappings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "prefix": {"type": "string", "default": "ui"},
                "columns": {"type": "integer", "enum": [4, 8, 12, 16], "default": 12},
                "gutter": {"type": "number", "default": 24},
                "margin": {"type": "number", "default": 32},
                "max_content": {"type": "number", "default": 1280},
                "breakpoints": {"type": "array", "items": {"type": "object"}},
            },
        },
    },
]


def _fmt_num(val: float, decimals: int = 4) -> str:
    rounded = round(val, decimals)
    if abs(rounded) < 1e-9:
        rounded = 0.0
    text = f"{rounded:.{decimals}f}".rstrip("0").rstrip(".")
    return text or "0"


def _calc_breakpoint_row(bp: dict[str, Any]) -> dict[str, Any]:
    name = str(bp.get("name", "custom"))
    viewport = float(bp.get("viewport", 1280))
    columns = int(bp.get("columns", 12))
    gutter = float(bp.get("gutter", 24))
    margin = float(bp.get("margin", 32))
    if columns <= 0:
        raise ValueError(f"Breakpoint '{name}' columns must be positive")
    if gutter < 0 or margin < 0:
        raise ValueError(f"Breakpoint '{name}' gutter and margin must be non-negative")
    available = viewport - 2.0 * margin
    max_content = float(bp.get("max_content", available))
    content_width = min(available, max_content) if max_content > 0 else available
    if content_width <= 0:
        raise ValueError(f"Breakpoint '{name}' margins exceed viewport width")
    total_gutters = gutter * (columns - 1)
    if total_gutters >= content_width:
        raise ValueError(f"Breakpoint '{name}' gutters exceed content width")
    col_width = (content_width - total_gutters) / columns

    spans: dict[str, float] = {}
    for span in (1, 2, 3, 4, 6, 8, columns):
        if 1 <= span <= columns:
            spans[f"span_{span}"] = round(span * col_width + (span - 1) * gutter, 2)

    return {
        "name": name,
        "viewport_px": round(viewport, 2),
        "columns": columns,
        "gutter_px": round(gutter, 2),
        "margin_px": round(margin, 2),
        "content_width_px": round(content_width, 2),
        "total_gutter_px": round(total_gutters, 2),
        "column_width_px": round(col_width, 2),
        "col_to_gutter_ratio": round(col_width / gutter, 2) if gutter > 0 else None,
        "spans_px": spans,
        "subgrid_compatible": (columns % 2 == 0 and columns % 4 == 0),
    }


def compute_grid_matrix(
    breakpoints: list[dict[str, Any]] | None = None,
    columns: int | None = None,
    gutter: float | None = None,
    margin: float | None = None,
    max_content: float | None = None,
) -> dict[str, Any]:
    """Calculate responsive grid geometry across breakpoints."""
    source = breakpoints if breakpoints is not None else DEFAULT_BREAKPOINTS
    if not isinstance(source, list) or not source:
        raise ValueError("breakpoints must be a non-empty list")

    rows: list[dict[str, Any]] = []
    for raw in source:
        bp = dict(raw)
        if columns is not None:
            bp["columns"] = columns
        if gutter is not None:
            bp["gutter"] = gutter
        if margin is not None:
            bp["margin"] = margin
        if max_content is not None:
            bp["max_content"] = max_content
        rows.append(_calc_breakpoint_row(bp))

    warnings: list[str] = []
    for row in rows:
        if row["column_width_px"] < 40:
            warnings.append(f"Breakpoint '{row['name']}' has narrow columns ({row['column_width_px']}px < 40px).")
        if row["col_to_gutter_ratio"] is not None and row["col_to_gutter_ratio"] < 1.5:
            warnings.append(
                f"Breakpoint '{row['name']}' gutter feels heavy relative to column (ratio {row['col_to_gutter_ratio']})."
            )

    return {
        "breakpoint_count": len(rows),
        "matrix": rows,
        "warnings": warnings,
    }


def generate_fluid_clamp(
    tokens: dict[str, Any],
    min_vw: float = 360.0,
    max_vw: float = 1440.0,
    root_px: float = 16.0,
) -> dict[str, Any]:
    """Compute exact CSS clamp() formulas and sampled viewport evaluations."""
    if not isinstance(tokens, dict) or not tokens:
        raise ValueError("tokens must be a non-empty object mapping names to [min_px, max_px]")
    if max_vw <= min_vw:
        raise ValueError("max_vw must be greater than min_vw")
    if root_px <= 0:
        raise ValueError("root_px must be positive")

    sample_vws = sorted({min_vw, round(min_vw + (max_vw - min_vw) * 0.25), round((min_vw + max_vw) / 2), round(min_vw + (max_vw - min_vw) * 0.75), max_vw})
    results: dict[str, dict[str, Any]] = {}
    css_lines = [":root {"]

    for name, pair in tokens.items():
        if not isinstance(pair, (list, tuple)) or len(pair) != 2:
            raise ValueError(f"Token '{name}' must be a [min_px, max_px] pair")
        min_px = float(pair[0])
        max_px = float(pair[1])
        low_px = min(min_px, max_px)
        high_px = max(min_px, max_px)

        slope = (max_px - min_px) / (max_vw - min_vw)
        intercept_px = min_px - slope * min_vw
        slope_vw = slope * 100.0
        intercept_rem = intercept_px / root_px
        low_rem = low_px / root_px
        high_rem = high_px / root_px

        sign = "+" if intercept_rem >= 0 else "-"
        preferred = f"{_fmt_num(slope_vw)}vw {sign} {_fmt_num(abs(intercept_rem))}rem"
        clamp_expr = f"clamp({_fmt_num(low_rem)}rem, {preferred}, {_fmt_num(high_rem)}rem)"

        samples: dict[str, float] = {}
        for vw in sample_vws:
            interp = min_px + slope * (vw - min_vw)
            clamped = max(low_px, min(high_px, interp))
            samples[f"{int(vw)}px"] = round(clamped, 2)

        safe_name = str(name).strip().lstrip("-")
        css_lines.append(f"  --{safe_name}: {clamp_expr};")
        results[safe_name] = {
            "min_px": round(min_px, 2),
            "max_px": round(max_px, 2),
            "clamp": clamp_expr,
            "slope_vw": round(slope_vw, 4),
            "intercept_rem": round(intercept_rem, 4),
            "samples_px": samples,
            "inverted": max_px < min_px,
        }

    css_lines.append("}")
    return {
        "min_vw": min_vw,
        "max_vw": max_vw,
        "root_px": root_px,
        "tokens": results,
        "css": "\n".join(css_lines),
    }


def _nearest_tw_token(px: float) -> str:
    nearest = min(_TW_SPACING_MAP.keys(), key=lambda k: abs(k - px))
    if abs(nearest - px) < 0.01:
        return _TW_SPACING_MAP[nearest]
    return f"[{_fmt_num(px, 1)}px]"


def build_spacing_scale(
    base_px: int = 8,
    steps: list[float] | None = None,
    root_px: float = 16.0,
    audit_values: list[float] | None = None,
) -> dict[str, Any]:
    """Build a 4px or 8px spacing rhythm scale and audit arbitrary pixel values."""
    if base_px not in (4, 8):
        raise ValueError("base_px must be 4 or 8")
    if root_px <= 0:
        raise ValueError("root_px must be positive")
    default_steps = (
        [0, 0.5, 1, 1.5, 2, 3, 4, 5, 6, 8, 10, 12, 16]
        if base_px == 8
        else [0, 1, 2, 3, 4, 5, 6, 8, 10, 12, 16, 20, 24, 32]
    )
    active_steps = steps if steps is not None else default_steps
    tokens: list[dict[str, Any]] = []
    css_lines = [":root {"]
    for idx, mult in enumerate(active_steps):
        px = float(mult) * base_px
        token_name = f"space-{idx}"
        css_lines.append(f"  --{token_name}: {_fmt_num(px / root_px)}rem; /* {_fmt_num(px, 1)}px */")
        tokens.append(
            {
                "name": token_name,
                "multiplier": mult,
                "px": round(px, 2),
                "rem": round(px / root_px, 4),
                "tailwind": _nearest_tw_token(px),
            }
        )
    css_lines.append("}")

    audit_results: list[dict[str, Any]] = []
    off_grid_count = 0
    for val in audit_values or []:
        fval = float(val)
        remainder = fval % base_px
        on_grid = abs(remainder) < 1e-6 or abs(remainder - base_px) < 1e-6
        snapped = round(fval / base_px) * base_px
        if not on_grid:
            off_grid_count += 1
        audit_results.append(
            {
                "input_px": round(fval, 2),
                "on_grid": on_grid,
                "snapped_px": round(float(snapped), 2),
                "delta_px": round(float(snapped) - fval, 2),
                "tailwind": _nearest_tw_token(float(snapped)),
            }
        )

    return {
        "base_px": base_px,
        "root_px": root_px,
        "token_count": len(tokens),
        "tokens": tokens,
        "css": "\n".join(css_lines),
        "audit": {
            "checked": len(audit_results),
            "off_grid_count": off_grid_count,
            "items": audit_results,
        },
    }


def _tailwind_gutter_class(px: float) -> str:
    tok = _nearest_tw_token(px)
    return f"gap-{tok}"


def emit_grid_css(
    prefix: str = "ui",
    columns: int = 12,
    gutter: float = 24.0,
    margin: float = 32.0,
    max_content: float = 1280.0,
    breakpoints: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Emit responsive CSS Grid rules and Tailwind utility class mappings."""
    if columns not in (4, 8, 12, 16):
        raise ValueError("columns must be one of 4, 8, 12, 16")
    safe_prefix = "".join(ch for ch in prefix if ch.isalnum() or ch in "-_").strip("-_") or "ui"
    matrix = compute_grid_matrix(breakpoints=breakpoints)
    rows = matrix["matrix"]

    lines = [
        f".{safe_prefix}-container {{",
        "  width: 100%;",
        f"  max-width: {_fmt_num(max_content, 1)}px;",
        "  margin-inline: auto;",
        f"  padding-inline: {_fmt_num(margin, 1)}px;",
        "  box-sizing: border-box;",
        "}",
        f".{safe_prefix}-grid {{",
        "  display: grid;",
        f"  grid-template-columns: repeat({columns}, minmax(0, 1fr));",
        f"  gap: {_fmt_num(gutter, 1)}px;",
        "}",
    ]

    tw_classes = ["grid", f"max-w-[{_fmt_num(max_content, 0)}px]", "mx-auto"]
    for row in rows:
        bp_name = row["name"]
        vp = int(row["viewport_px"])
        bp_cols = row["columns"]
        bp_gap = row["gutter_px"]
        bp_margin = row["margin_px"]
        lines.append(f"@media (min-width: {vp}px) {{")
        lines.append(f"  .{safe_prefix}-container {{ padding-inline: {_fmt_num(bp_margin, 1)}px; }}")
        lines.append(
            f"  .{safe_prefix}-grid {{ grid-template-columns: repeat({bp_cols}, minmax(0, 1fr)); "
            f"gap: {_fmt_num(bp_gap, 1)}px; }}"
        )
        lines.append("}")
        tw_prefix = "" if bp_name == "xs" else f"{bp_name}:"
        tw_classes.append(f"{tw_prefix}grid-cols-{bp_cols}")
        tw_classes.append(f"{tw_prefix}{_tailwind_gutter_class(bp_gap)}")
        tw_classes.append(f"{tw_prefix}px-{_nearest_tw_token(bp_margin)}")

    for span in (2, 3, 4, 6, 8, 12):
        if span <= columns:
            lines.append(f".{safe_prefix}-span-{span} {{ grid-column: span {span} / span {span}; }}")

    return {
        "prefix": safe_prefix,
        "columns": columns,
        "css": "\n".join(lines),
        "tailwind_classes": " ".join(tw_classes),
        "breakpoint_summary": [
            {"name": r["name"], "min_width_px": r["viewport_px"], "columns": r["columns"], "gutter_px": r["gutter_px"]}
            for r in rows
        ],
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for superai-design-grid-calc."""
    args = arguments or {}
    if name == "compute_grid_matrix":
        return compute_grid_matrix(
            breakpoints=args.get("breakpoints"),
            columns=int(args["columns"]) if "columns" in args and args["columns"] is not None else None,
            gutter=float(args["gutter"]) if "gutter" in args and args["gutter"] is not None else None,
            margin=float(args["margin"]) if "margin" in args and args["margin"] is not None else None,
            max_content=float(args["max_content"]) if "max_content" in args and args["max_content"] is not None else None,
        )
    if name == "generate_fluid_clamp":
        if "tokens" not in args:
            raise ValueError("Missing required argument: tokens")
        return generate_fluid_clamp(
            args["tokens"],
            min_vw=float(args.get("min_vw", 360)),
            max_vw=float(args.get("max_vw", 1440)),
            root_px=float(args.get("root_px", 16)),
        )
    if name == "build_spacing_scale":
        return build_spacing_scale(
            base_px=int(args.get("base_px", 8)),
            steps=args.get("steps"),
            root_px=float(args.get("root_px", 16)),
            audit_values=args.get("audit_values"),
        )
    if name == "emit_grid_css":
        return emit_grid_css(
            prefix=str(args.get("prefix", "ui")),
            columns=int(args.get("columns", 12)),
            gutter=float(args.get("gutter", 24)),
            margin=float(args.get("margin", 32)),
            max_content=float(args.get("max_content", 1280)),
            breakpoints=args.get("breakpoints"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Responsive Grid & Spacing Rhythm Calculator")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specification as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide either --list-tools or --tool <name>")
    args = json.loads(parsed.args)
    if not isinstance(args, dict):
        parser.error("--args must decode to a JSON object")
    result = handle_tool_call(parsed.tool, args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
