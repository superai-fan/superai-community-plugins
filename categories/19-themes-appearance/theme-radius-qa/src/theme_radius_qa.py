"""Pure-stdlib CSS border-radius scale & optical concentric-nesting auditor."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-theme-radius-qa"

DEFAULT_SCALE_PX = [0.0, 2.0, 4.0, 6.0, 8.0, 12.0, 16.0, 24.0, 9999.0]

_RADIUS_PROPS = frozenset({
    "border-radius",
    "border-top-left-radius",
    "border-top-right-radius",
    "border-bottom-right-radius",
    "border-bottom-left-radius",
})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_css_radii",
        "description": "Audit CSS border-radius declarations against a token scale for off-scale magic values and unit mixing.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string", "description": "Raw CSS stylesheet text."},
                "allowed_scale_px": {"type": "array", "items": {"type": "number"}},
                "base_rem_px": {"type": "number", "default": 16.0},
            },
            "required": ["css"],
        },
    },
    {
        "name": "check_concentric_nesting",
        "description": "Validate optical concentric nesting math: outer_radius = inner_radius + padding.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "outer_px": {"type": "number"},
                "inner_px": {"type": "number"},
                "padding_px": {"type": "number"},
                "tolerance_px": {"type": "number", "default": 1.0},
            },
            "required": ["outer_px", "inner_px", "padding_px"],
        },
    },
    {
        "name": "snap_radii_to_scale",
        "description": "Snap off-scale CSS border-radius values to the nearest allowed scale step.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {"type": "string"},
                "allowed_scale_px": {"type": "array", "items": {"type": "number"}},
                "base_rem_px": {"type": "number", "default": 16.0},
            },
            "required": ["css"],
        },
    },
    {
        "name": "generate_radius_tokens",
        "description": "Generate CSS custom properties and JSON tokens for a canonical radius scale and concentric pairs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "scale_px": {"type": "array", "items": {"type": "number"}},
                "prefix": {"type": "string", "default": "radius"},
            },
        },
    },
]


def _strip_comments(css: str) -> str:
    return re.sub(r"/\*.*?\*/", "", css, flags=re.DOTALL)


def _normalize_scale(scale_px: list[float] | None) -> list[float]:
    raw = DEFAULT_SCALE_PX if scale_px is None else [float(v) for v in scale_px]
    if not raw or any(v < 0 for v in raw):
        raise ValueError("allowed_scale_px must be a non-empty list of non-negative numbers.")
    return sorted(set(raw))


def _nearest_step(px: float, scale: list[float]) -> float:
    return min(scale, key=lambda s: abs(s - px))


def _extract_radius_rules(css: str) -> list[dict[str, str]]:
    cleaned = _strip_comments(css)
    records: list[dict[str, str]] = []
    for block_m in re.finditer(r"([^{}]+)\{([^{}]*)\}", cleaned):
        selector = re.sub(r"\s+", " ", block_m.group(1)).strip()
        body = block_m.group(2)
        for decl in body.split(";"):
            if ":" not in decl:
                continue
            prop, val = decl.split(":", 1)
            p_clean = prop.strip().lower()
            v_clean = val.strip()
            if p_clean in _RADIUS_PROPS and v_clean:
                records.append({"selector": selector, "property": p_clean, "value": v_clean})
    return records


def audit_css_radii(
    css: str,
    allowed_scale_px: list[float] | None = None,
    base_rem_px: float = 16.0,
) -> dict[str, Any]:
    """Audit CSS border-radius rules for off-scale magic values, unit mixing, and oversized card corners."""
    if not isinstance(css, str) or not css.strip():
        raise ValueError("Parameter 'css' must be a non-empty string.")
    if base_rem_px <= 0:
        raise ValueError("base_rem_px must be > 0.")
    scale = _normalize_scale(allowed_scale_px)
    rules = _extract_radius_rules(css)

    findings: list[dict[str, Any]] = []
    units_seen: set[str] = set()
    values_seen_px: set[float] = set()

    for rec in rules:
        val_low = rec["value"].lower()
        if val_low.startswith("var(") or val_low in {"inherit", "initial", "unset"}:
            continue
        matches = re.findall(r"(\d+(?:\.\d+)?)(px|rem|em|%)", val_low)
        for num_s, unit in matches:
            if unit == "%":
                continue
            units_seen.add(unit)
            px = float(num_s) * base_rem_px if unit in {"rem", "em"} else float(num_s)
            px_r = round(px, 2)
            values_seen_px.add(px_r)
            nearest = _nearest_step(px_r, scale)
            if abs(nearest - px_r) > 0.25:
                findings.append({
                    "severity": "warning",
                    "code": "off_scale_radius",
                    "selector": rec["selector"],
                    "property": rec["property"],
                    "value": f"{num_s}{unit}",
                    "suggested_px": nearest,
                    "message": (
                        f"'{rec['selector']}' uses {num_s}{unit} ({px_r:g}px), "
                        f"off scale {scale}; nearest step is {nearest:g}px."
                    ),
                })
            sel_low = rec["selector"].lower()
            if any(h in sel_low for h in ("card", "panel", "modal", "dialog")) and 32.0 <= px_r < 999.0:
                findings.append({
                    "severity": "info",
                    "code": "oversized_card_radius",
                    "selector": rec["selector"],
                    "value": f"{num_s}{unit}",
                    "message": f"Container '{rec['selector']}' has large radius {px_r:g}px; confirm optical balance.",
                })

    if len(units_seen) > 1:
        findings.append({
            "severity": "warning",
            "code": "mixed_radius_units",
            "selector": "*",
            "units": sorted(units_seen),
            "message": f"Stylesheet mixes border-radius units: {sorted(units_seen)}.",
        })

    # Detect near-duplicate radii (e.g. 7px and 8px)
    sorted_vals = sorted(v for v in values_seen_px if 0 < v < 999.0)
    for idx in range(1, len(sorted_vals)):
        prev, curr = sorted_vals[idx - 1], sorted_vals[idx]
        if 0 < curr - prev <= 1.5:
            findings.append({
                "severity": "info",
                "code": "near_duplicate_radius",
                "values_px": [prev, curr],
                "message": f"Near-duplicate radii {prev:g}px and {curr:g}px should be consolidated.",
            })

    penalties = {"error": 20, "warning": 10, "info": 4}
    score = max(0, 100 - sum(penalties.get(f["severity"], 0) for f in findings))
    return {
        "plugin_id": PLUGIN_ID,
        "score": score,
        "declaration_count": len(rules),
        "unique_values_px": sorted(values_seen_px),
        "units": sorted(units_seen),
        "passed": not any(f["severity"] == "error" for f in findings) and score >= 70,
        "findings": findings,
    }


def check_concentric_nesting(
    outer_px: float,
    inner_px: float,
    padding_px: float,
    tolerance_px: float = 1.0,
) -> dict[str, Any]:
    """Validate optical concentric corner math: outer_radius = inner_radius + padding."""
    if outer_px < 0 or inner_px < 0 or padding_px < 0:
        raise ValueError("outer_px, inner_px, and padding_px must be >= 0.")
    if tolerance_px < 0:
        raise ValueError("tolerance_px must be >= 0.")
    ideal_inner = max(0.0, outer_px - padding_px)
    ideal_outer = inner_px + padding_px
    diff = round(abs(outer_px - ideal_outer), 2)
    matched = diff <= tolerance_px
    return {
        "outer_px": outer_px,
        "inner_px": inner_px,
        "padding_px": padding_px,
        "expected_inner_px": round(ideal_inner, 2),
        "expected_outer_px": round(ideal_outer, 2),
        "error_px": diff,
        "concentric": matched,
        "recommendation": (
            "Corners are optically concentric."
            if matched
            else f"Set inner radius to {ideal_inner:g}px (or outer radius to {ideal_outer:g}px)."
        ),
    }


def snap_radii_to_scale(
    css: str,
    allowed_scale_px: list[float] | None = None,
    base_rem_px: float = 16.0,
) -> dict[str, Any]:
    """Rewrite off-scale px/rem border-radius tokens to the nearest allowed scale value."""
    if not isinstance(css, str) or not css.strip():
        raise ValueError("Parameter 'css' must be a non-empty string.")
    if base_rem_px <= 0:
        raise ValueError("base_rem_px must be > 0.")
    scale = _normalize_scale(allowed_scale_px)
    snapped_count = 0

    def _replace_decl(match: re.Match[str]) -> str:
        nonlocal snapped_count
        prop = match.group(1)
        sep = match.group(2)
        val = match.group(3)
        if prop.strip().lower() not in _RADIUS_PROPS:
            return match.group(0)

        def _snap_tok(tm: re.Match[str]) -> str:
            nonlocal snapped_count
            num = float(tm.group(1))
            unit = tm.group(2).lower()
            px = num * base_rem_px if unit in {"rem", "em"} else num
            nearest = _nearest_step(px, scale)
            if abs(nearest - px) > 0.25:
                snapped_count += 1
                return f"{nearest:g}px"
            return tm.group(0)

        new_val = re.sub(r"(\d+(?:\.\d+)?)(px|rem|em)\b", _snap_tok, val, flags=re.IGNORECASE)
        return f"{prop}{sep}{new_val}"

    patched = re.sub(r"([a-zA-Z-]+)(\s*[:]\s*)([^;{}]+)", _replace_decl, css)
    return {
        "snapped_count": snapped_count,
        "scale_px": scale,
        "patched_css": patched,
    }


def generate_radius_tokens(
    scale_px: list[float] | None = None,
    prefix: str = "radius",
) -> dict[str, Any]:
    """Generate CSS custom properties and JSON tokens for a canonical radius scale."""
    scale = _normalize_scale(scale_px)
    safe_prefix = re.sub(r"[^a-zA-Z0-9_-]+", "-", prefix.strip()).strip("-").lower() or "radius"
    labels = ["none", "2xs", "xs", "sm", "md", "lg", "xl", "2xl", "full"]
    tokens: dict[str, dict[str, str]] = {}
    css_lines = [":root {"]
    for idx, px in enumerate(scale):
        if px == 0:
            key = "none"
        elif px >= 999:
            key = "full"
        else:
            key = labels[idx] if idx < len(labels) else f"step-{idx}"
        val = f"{px:g}px"
        tokens[key] = {"$value": val, "$type": "radius"}
        css_lines.append(f"  --{safe_prefix}-{key}: {val};")
    css_lines.append("}")
    return {
        "prefix": safe_prefix,
        "count": len(tokens),
        "tokens": {safe_prefix: tokens},
        "css": "\n".join(css_lines),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for theme-radius-qa."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "audit_css_radii":
        return audit_css_radii(
            css=args["css"],
            allowed_scale_px=args.get("allowed_scale_px"),
            base_rem_px=float(args.get("base_rem_px", 16.0)),
        )
    if name == "check_concentric_nesting":
        return check_concentric_nesting(
            outer_px=float(args["outer_px"]),
            inner_px=float(args["inner_px"]),
            padding_px=float(args["padding_px"]),
            tolerance_px=float(args.get("tolerance_px", 1.0)),
        )
    if name == "snap_radii_to_scale":
        return snap_radii_to_scale(
            css=args["css"],
            allowed_scale_px=args.get("allowed_scale_px"),
            base_rem_px=float(args.get("base_rem_px", 16.0)),
        )
    if name == "generate_radius_tokens":
        return generate_radius_tokens(
            scale_px=args.get("scale_px"),
            prefix=args.get("prefix", "radius"),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="CSS border-radius & optical corner auditor CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP TOOL_SPEC JSON and exit.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments.")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    try:
        parsed_args = json.loads(ns.args)
        result = handle_tool_call(ns.tool, parsed_args)
    except (KeyError, ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
