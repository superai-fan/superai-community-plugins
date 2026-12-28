"""UI Compact/Cozy/Spacious Density Token Kit.

Clean-room pure Python 3.12 stdlib generator for harmonized UI control heights,
padding, spacing gaps, font sizes, icon sizes, and table row heights across
compact, cozy, spacious, and touch density modes.
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-density-scale-kit"

# Scale multipliers relative to the cozy baseline (1.0).
DENSITY_MODES: dict[str, dict[str, Any]] = {
    "compact": {
        "label": "Compact / 紧凑",
        "scale": 0.82,
        "font_delta_px": -1.5,
        "radius_px": 4,
        "icon_base_px": 14,
        "min_target_px": 24,
        "summary": "Maximizes information density for tables, sidebars, and developer consoles.",
    },
    "cozy": {
        "label": "Cozy / 舒适",
        "scale": 1.00,
        "font_delta_px": 0.0,
        "radius_px": 6,
        "icon_base_px": 16,
        "min_target_px": 24,
        "summary": "Balanced default cadence for web applications and SaaS workspaces.",
    },
    "spacious": {
        "label": "Spacious / 宽松",
        "scale": 1.22,
        "font_delta_px": 1.0,
        "radius_px": 8,
        "icon_base_px": 18,
        "min_target_px": 32,
        "summary": "Open breathing room suited for editorial views, forms, and onboarding.",
    },
    "touch": {
        "label": "Touch / 触控",
        "scale": 1.38,
        "font_delta_px": 1.5,
        "radius_px": 10,
        "icon_base_px": 20,
        "min_target_px": 44,
        "summary": "Ergonomic mobile and tablet sizing ensuring >=44px primary hit areas.",
    },
}

BASE_METRICS_PX: dict[str, float] = {
    "control-height-sm": 28.0,
    "control-height-md": 36.0,
    "control-height-lg": 44.0,
    "table-row-height": 40.0,
    "table-header-height": 34.0,
    "padding-x-sm": 8.0,
    "padding-x-md": 12.0,
    "padding-x-lg": 16.0,
    "padding-y-sm": 4.0,
    "padding-y-md": 8.0,
    "padding-y-lg": 12.0,
    "gap-xs": 4.0,
    "gap-sm": 8.0,
    "gap-md": 12.0,
    "gap-lg": 16.0,
    "card-padding": 16.0,
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "build_density_profile",
        "description": "Compute harmonized control heights, padding, gaps, font sizes, icon sizes, and radii for a density mode.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "mode": {"type": "string", "enum": list(DENSITY_MODES.keys())},
                "base_font_px": {"type": "number", "description": "Cozy baseline body font size in px (default 14)."},
                "scale_override": {"type": "number", "description": "Optional custom multiplier (0.7-1.6)."},
            },
        },
    },
    {
        "name": "compare_density_modes",
        "description": "Compare generated UI metrics side by side across density modes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "modes": {"type": "array", "items": {"type": "string", "enum": list(DENSITY_MODES.keys())}},
                "base_font_px": {"type": "number"},
            },
        },
    },
    {
        "name": "audit_touch_targets",
        "description": "Check interactive control heights against WCAG 2.2 Target Size (24px AA / 44px touch AAA).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "mode": {"type": "string", "enum": list(DENSITY_MODES.keys())},
                "base_font_px": {"type": "number"},
                "require_touch_44": {"type": "boolean"},
            },
        },
    },
    {
        "name": "export_density_css",
        "description": "Export all 4 density modes as [data-density='...'] CSS custom properties or DTCG JSON.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "format": {"type": "string", "enum": ["css", "json"]},
                "prefix": {"type": "string", "description": "CSS variable prefix (default 'ui')."},
                "base_font_px": {"type": "number"},
            },
        },
    },
]


def _round_even(value: float, minimum: int = 2) -> int:
    rounded = int(round(value / 2.0) * 2)
    return max(minimum, rounded)


def build_density_profile(
    mode: str = "cozy",
    base_font_px: float = 14.0,
    scale_override: float | None = None,
) -> dict[str, Any]:
    """Generate harmonized pixel tokens for one UI density mode."""
    key = mode.strip().lower()
    if key not in DENSITY_MODES:
        raise ValueError(f"Unknown density mode: {mode!r}. Choose from {list(DENSITY_MODES)}.")
    if not (11.0 <= base_font_px <= 20.0):
        raise ValueError("base_font_px must be between 11.0 and 20.0.")
    cfg = DENSITY_MODES[key]
    factor = float(scale_override) if scale_override is not None else float(cfg["scale"])
    if not (0.7 <= factor <= 1.6):
        raise ValueError("scale_override must be between 0.7 and 1.6.")

    tokens_px: dict[str, int | float] = {}
    for name, base_val in BASE_METRICS_PX.items():
        computed = _round_even(base_val * factor, minimum=2)
        if key == "touch" and name in ("control-height-sm", "control-height-md", "table-row-height"):
            computed = max(computed, 44 if name != "control-height-sm" else 36)
        tokens_px[name] = computed

    # Guarantee small controls never fall below WCAG 2.2 AA 24px target height.
    if tokens_px["control-height-sm"] < 24:
        tokens_px["control-height-sm"] = 24

    font_body = round(max(12.0, base_font_px + float(cfg["font_delta_px"])), 1)
    font_sm = round(max(11.0, font_body - 2.0), 1)
    font_lg = round(font_body + 2.0, 1)
    tokens_px["font-size-sm"] = font_sm
    tokens_px["font-size-md"] = font_body
    tokens_px["font-size-lg"] = font_lg
    tokens_px["icon-size-sm"] = int(cfg["icon_base_px"]) - 2
    tokens_px["icon-size-md"] = int(cfg["icon_base_px"])
    tokens_px["icon-size-lg"] = int(cfg["icon_base_px"]) + 4
    tokens_px["radius"] = int(cfg["radius_px"])

    return {
        "mode": key,
        "label": cfg["label"],
        "scale_factor": factor,
        "summary": cfg["summary"],
        "tokens_px": tokens_px,
        "tokens_rem": {k: round(float(v) / 16.0, 4) for k, v in tokens_px.items()},
        "rows_per_720px_viewport": int(720 // int(tokens_px["table-row-height"])),
    }


def compare_density_modes(
    modes: list[str] | None = None,
    base_font_px: float = 14.0,
) -> dict[str, Any]:
    """Compare key control and spacing tokens across density modes."""
    chosen = modes if modes else list(DENSITY_MODES.keys())
    profiles = {m: build_density_profile(mode=m, base_font_px=base_font_px) for m in chosen}
    keys = ["control-height-sm", "control-height-md", "control-height-lg", "table-row-height", "card-padding", "font-size-md", "icon-size-md", "radius"]
    matrix: dict[str, dict[str, int | float]] = {
        k: {m: profiles[m]["tokens_px"][k] for m in chosen}
        for k in keys
    }
    return {
        "modes": chosen,
        "base_font_px": base_font_px,
        "rows_per_720px": {m: profiles[m]["rows_per_720px_viewport"] for m in chosen},
        "matrix_px": matrix,
    }


def audit_touch_targets(
    mode: str = "cozy",
    base_font_px: float = 14.0,
    require_touch_44: bool = False,
) -> dict[str, Any]:
    """Audit control and row heights against WCAG 2.2 Target Size guidelines."""
    profile = build_density_profile(mode=mode, base_font_px=base_font_px)
    toks = profile["tokens_px"]
    checks: list[dict[str, Any]] = []
    target_min = 44 if require_touch_44 else 24
    failed = 0

    for name in ("control-height-sm", "control-height-md", "control-height-lg", "table-row-height"):
        height = int(toks[name])
        aa_ok = height >= 24
        touch_ok = height >= 44
        passes = height >= target_min
        if not passes:
            failed += 1
        checks.append({
            "token": name,
            "height_px": height,
            "passes_wcag_aa_24": aa_ok,
            "passes_touch_44": touch_ok,
            "passes_requested": passes,
        })

    return {
        "mode": profile["mode"],
        "require_touch_44": require_touch_44,
        "target_min_px": target_min,
        "all_pass": failed == 0,
        "failed_count": failed,
        "checks": checks,
    }


def export_density_css(
    export_format: str = "css",
    prefix: str = "ui",
    base_font_px: float = 14.0,
) -> dict[str, Any]:
    """Export all density modes as CSS [data-density='...'] rules or DTCG JSON."""
    if export_format not in ("css", "json"):
        raise ValueError(f"Unsupported format: {export_format!r}. Choose 'css' or 'json'.")
    clean_prefix = prefix.strip().strip("-") or "ui"
    all_profiles = {m: build_density_profile(mode=m, base_font_px=base_font_px) for m in DENSITY_MODES}

    if export_format == "json":
        payload = {
            mode: {
                token: {"$type": "dimension", "$value": f"{val}px"}
                for token, val in prof["tokens_px"].items()
            }
            for mode, prof in all_profiles.items()
        }
        rendered = json.dumps(payload, indent=2)
    else:
        sections: list[str] = []
        for mode, prof in all_profiles.items():
            selector = ':root, [data-density="cozy"]' if mode == "cozy" else f'[data-density="{mode}"]'
            lines = [f"{selector} {{"]
            for token, val in prof["tokens_px"].items():
                lines.append(f"  --{clean_prefix}-{token}: {val}px;")
            lines.append("}")
            sections.append("\n".join(lines))
        rendered = "\n\n".join(sections)

    return {
        "format": export_format,
        "mode_count": len(all_profiles),
        "tokens_per_mode": len(all_profiles["cozy"]["tokens_px"]),
        "output": rendered,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocation by name."""
    args = arguments or {}
    try:
        if name == "build_density_profile":
            data = build_density_profile(
                mode=args.get("mode", "cozy"),
                base_font_px=float(args.get("base_font_px", 14.0)),
                scale_override=args.get("scale_override"),
            )
        elif name == "compare_density_modes":
            data = compare_density_modes(
                modes=args.get("modes"),
                base_font_px=float(args.get("base_font_px", 14.0)),
            )
        elif name == "audit_touch_targets":
            data = audit_touch_targets(
                mode=args.get("mode", "cozy"),
                base_font_px=float(args.get("base_font_px", 14.0)),
                require_touch_44=bool(args.get("require_touch_44", False)),
            )
        elif name == "export_density_css":
            data = export_density_css(
                export_format=args.get("format", "css"),
                prefix=args.get("prefix", "ui"),
                base_font_px=float(args.get("base_font_px", 14.0)),
            )
        else:
            return {"ok": False, "plugin": PLUGIN_ID, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin": PLUGIN_ID, "tool": name, "result": data}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="UI Compact/Cozy/Spacious Density Token Kit CLI")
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
