"""Pure-stdlib CSS fallback font metric-override and CLS risk calculator."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-css-font-metric"

# Representative OpenType OS/2 and hhea normalized ratios (relative to unitsPerEm)
FALLBACK_PROFILES: dict[str, dict[str, Any]] = {
    "Arial": {
        "units_per_em": 2048,
        "ascent": 1854,
        "descent": -434,
        "line_gap": 67,
        "avg_width": 904,
        "x_height": 1062,
        "category": "sans-serif",
    },
    "Helvetica": {
        "units_per_em": 2048,
        "ascent": 1577,
        "descent": -471,
        "line_gap": 0,
        "avg_width": 950,
        "x_height": 1071,
        "category": "sans-serif",
    },
    "Times New Roman": {
        "units_per_em": 2048,
        "ascent": 1825,
        "descent": -443,
        "line_gap": 87,
        "avg_width": 819,
        "x_height": 916,
        "category": "serif",
    },
    "Georgia": {
        "units_per_em": 2048,
        "ascent": 1878,
        "descent": -449,
        "line_gap": 0,
        "avg_width": 950,
        "x_height": 986,
        "category": "serif",
    },
    "Courier New": {
        "units_per_em": 2048,
        "ascent": 1705,
        "descent": -615,
        "line_gap": 0,
        "avg_width": 1229,
        "x_height": 866,
        "category": "monospace",
    },
    "Inter": {
        "units_per_em": 2048,
        "ascent": 1984,
        "descent": -494,
        "line_gap": 0,
        "avg_width": 968,
        "x_height": 1118,
        "category": "sans-serif",
    },
    "Roboto": {
        "units_per_em": 2048,
        "ascent": 1900,
        "descent": -500,
        "line_gap": 0,
        "avg_width": 918,
        "x_height": 1082,
        "category": "sans-serif",
    },
    "Noto Sans": {
        "units_per_em": 1000,
        "ascent": 1069,
        "descent": -293,
        "line_gap": 0,
        "avg_width": 478,
        "x_height": 536,
        "category": "sans-serif",
    },
    "PingFang SC": {
        "units_per_em": 1000,
        "ascent": 1060,
        "descent": -340,
        "line_gap": 0,
        "avg_width": 1000,
        "x_height": 540,
        "category": "sans-serif",
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "calc_font_overrides",
        "description": "Calculate CSS size-adjust, ascent-override, descent-override, and line-gap-override for a fallback font.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "target_name": {"type": "string", "default": "Inter"},
                "fallback_name": {"type": "string", "default": "Arial"},
                "target_metrics": {"type": "object", "description": "Optional custom OpenType metrics dict."},
                "fallback_metrics": {"type": "object", "description": "Optional custom fallback metrics dict."},
            },
        },
    },
    {
        "name": "list_fallback_profiles",
        "description": "List built-in font metric profiles normalized against unitsPerEm.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "category": {"type": "string", "description": "Optional filter: sans-serif, serif, or monospace."},
            },
        },
    },
    {
        "name": "estimate_cls_risk",
        "description": "Estimate vertical line-height and horizontal width shift before and after metric overrides.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "target_name": {"type": "string", "default": "Inter"},
                "fallback_name": {"type": "string", "default": "Arial"},
                "target_metrics": {"type": "object"},
                "fallback_metrics": {"type": "object"},
            },
        },
    },
    {
        "name": "generate_font_stack_css",
        "description": "Generate complete @font-face override rules and CSS custom-property font stacks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "target_name": {"type": "string", "default": "Inter"},
                "fallbacks": {"type": "array", "items": {"type": "string"}, "default": ["Arial", "Helvetica"]},
                "generic_family": {"type": "string", "default": "sans-serif"},
                "css_var": {"type": "string", "default": "--font-sans"},
            },
        },
    },
]


def _normalize_metrics(raw: dict[str, Any], label: str) -> dict[str, float]:
    if not isinstance(raw, dict):
        raise ValueError(f"{label} metrics must be an object.")
    upm = float(raw.get("units_per_em", 1000.0))
    if upm <= 0:
        raise ValueError(f"{label} units_per_em must be > 0.")
    ascent = float(raw["ascent"])
    descent = abs(float(raw["descent"]))
    line_gap = max(0.0, float(raw.get("line_gap", 0.0)))
    avg_width = float(raw.get("avg_width", upm * 0.45))
    x_height = float(raw.get("x_height", upm * 0.50))
    if ascent <= 0 or avg_width <= 0:
        raise ValueError(f"{label} ascent and avg_width must be > 0.")
    total_height = ascent + descent + line_gap
    return {
        "units_per_em": upm,
        "ascent_ratio": ascent / upm,
        "descent_ratio": descent / upm,
        "line_gap_ratio": line_gap / upm,
        "total_height_ratio": total_height / upm,
        "avg_width_ratio": avg_width / upm,
        "x_height_ratio": x_height / upm,
    }


def _resolve_metrics(name: str, custom: dict[str, Any] | None, role: str) -> dict[str, float]:
    if custom is not None:
        return _normalize_metrics(custom, role)
    for key, profile in FALLBACK_PROFILES.items():
        if key.lower() == name.strip().lower():
            return _normalize_metrics(profile, key)
    raise ValueError(f"Unknown {role} font profile: {name!r}. Provide {role}_metrics explicitly.")


def _safe_family_slug(name: str) -> str:
    return re.sub(r"[^a-zA-Z0-9]+", "-", name.strip()).strip("-") or "Font"


def _fmt_pct(ratio: float) -> str:
    return f"{round(ratio * 100.0, 2):.2f}%"


def list_fallback_profiles(category: str | None = None) -> dict[str, Any]:
    """Return built-in font profiles with normalized ratios."""
    cat_filter = category.strip().lower() if isinstance(category, str) and category.strip() else None
    items: list[dict[str, Any]] = []
    for name, raw in FALLBACK_PROFILES.items():
        if cat_filter and raw["category"] != cat_filter:
            continue
        norm = _normalize_metrics(raw, name)
        items.append({
            "name": name,
            "category": raw["category"],
            "ascent_pct": _fmt_pct(norm["ascent_ratio"]),
            "descent_pct": _fmt_pct(norm["descent_ratio"]),
            "line_gap_pct": _fmt_pct(norm["line_gap_ratio"]),
            "line_height_ratio": round(norm["total_height_ratio"], 4),
            "avg_width_ratio": round(norm["avg_width_ratio"], 4),
        })
    return {"count": len(items), "profiles": items}


def calc_font_overrides(
    target_name: str = "Inter",
    fallback_name: str = "Arial",
    target_metrics: dict[str, Any] | None = None,
    fallback_metrics: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Compute exact CSS override descriptors so fallback metrics match target webfont metrics."""
    if not isinstance(target_name, str) or not target_name.strip():
        raise ValueError("target_name must be a non-empty string.")
    if not isinstance(fallback_name, str) or not fallback_name.strip():
        raise ValueError("fallback_name must be a non-empty string.")
    target = _resolve_metrics(target_name, target_metrics, "target")
    fallback = _resolve_metrics(fallback_name, fallback_metrics, "fallback")

    size_adjust = target["avg_width_ratio"] / fallback["avg_width_ratio"]
    ascent_override = target["ascent_ratio"] / size_adjust
    descent_override = target["descent_ratio"] / size_adjust
    line_gap_override = target["line_gap_ratio"] / size_adjust

    alias = f"{_safe_family_slug(target_name)} Fallback"
    font_face = (
        "@font-face {\n"
        f'  font-family: "{alias}";\n'
        f'  src: local("{fallback_name}");\n'
        f"  size-adjust: {_fmt_pct(size_adjust)};\n"
        f"  ascent-override: {_fmt_pct(ascent_override)};\n"
        f"  descent-override: {_fmt_pct(descent_override)};\n"
        f"  line-gap-override: {_fmt_pct(line_gap_override)};\n"
        "}"
    )
    return {
        "plugin_id": PLUGIN_ID,
        "target_name": target_name,
        "fallback_name": fallback_name,
        "alias_family": alias,
        "overrides": {
            "size_adjust": round(size_adjust * 100.0, 2),
            "ascent_override": round(ascent_override * 100.0, 2),
            "descent_override": round(descent_override * 100.0, 2),
            "line_gap_override": round(line_gap_override * 100.0, 2),
        },
        "formatted": {
            "size-adjust": _fmt_pct(size_adjust),
            "ascent-override": _fmt_pct(ascent_override),
            "descent-override": _fmt_pct(descent_override),
            "line-gap-override": _fmt_pct(line_gap_override),
        },
        "font_face_css": font_face,
    }


def estimate_cls_risk(
    target_name: str = "Inter",
    fallback_name: str = "Arial",
    target_metrics: dict[str, Any] | None = None,
    fallback_metrics: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Compare target vs fallback metrics before and after metric-override compensation."""
    target = _resolve_metrics(target_name, target_metrics, "target")
    fallback = _resolve_metrics(fallback_name, fallback_metrics, "fallback")
    calc = calc_font_overrides(target_name, fallback_name, target_metrics, fallback_metrics)

    raw_width_delta = abs(target["avg_width_ratio"] - fallback["avg_width_ratio"]) / target["avg_width_ratio"]
    raw_height_delta = abs(target["total_height_ratio"] - fallback["total_height_ratio"]) / target["total_height_ratio"]
    raw_composite = raw_width_delta * 0.65 + raw_height_delta * 0.35

    scale = calc["overrides"]["size_adjust"] / 100.0
    post_width = fallback["avg_width_ratio"] * scale
    post_height = (
        calc["overrides"]["ascent_override"]
        + calc["overrides"]["descent_override"]
        + calc["overrides"]["line_gap_override"]
    ) / 100.0 * scale
    post_width_delta = abs(target["avg_width_ratio"] - post_width) / target["avg_width_ratio"]
    post_height_delta = abs(target["total_height_ratio"] - post_height) / target["total_height_ratio"]
    post_composite = post_width_delta * 0.65 + post_height_delta * 0.35

    if raw_composite >= 0.12:
        risk_before = "high"
    elif raw_composite >= 0.05:
        risk_before = "medium"
    else:
        risk_before = "low"

    return {
        "target_name": target_name,
        "fallback_name": fallback_name,
        "before": {
            "width_delta_pct": round(raw_width_delta * 100.0, 2),
            "line_height_delta_pct": round(raw_height_delta * 100.0, 2),
            "risk_level": risk_before,
        },
        "after": {
            "width_delta_pct": round(post_width_delta * 100.0, 3),
            "line_height_delta_pct": round(post_height_delta * 100.0, 3),
            "risk_level": "low" if post_composite < 0.01 else "medium",
        },
        "reduction_pct": round(max(0.0, (1.0 - post_composite / max(raw_composite, 1e-6)) * 100.0), 1),
    }


def generate_font_stack_css(
    target_name: str = "Inter",
    fallbacks: list[str] | None = None,
    generic_family: str = "sans-serif",
    css_var: str = "--font-sans",
) -> dict[str, Any]:
    """Emit @font-face override blocks for multiple fallbacks plus a CSS stack variable."""
    fb_list = list(fallbacks) if fallbacks is not None else ["Arial", "Helvetica"]
    if not fb_list:
        raise ValueError("fallbacks must be a non-empty list of font names.")
    var_name = css_var.strip()
    if not re.fullmatch(r"--[a-zA-Z0-9_-]+", var_name):
        raise ValueError(f"Invalid CSS custom property name: {css_var!r}")

    blocks: list[str] = []
    stack_entries: list[str] = [f'"{target_name}"']
    for fb_name in fb_list:
        alias = f"{_safe_family_slug(target_name)} Fallback {len(blocks) + 1}"
        info = calc_font_overrides(target_name=target_name, fallback_name=fb_name)
        css_block = info["font_face_css"].replace(info["alias_family"], alias, 1)
        blocks.append(css_block)
        stack_entries.append(f'"{alias}"')
    stack_entries.append(generic_family.strip() or "sans-serif")
    stack_value = ", ".join(stack_entries)
    root_css = f":root {{\n  {var_name}: {stack_value};\n}}"
    return {
        "target_name": target_name,
        "css_var": var_name,
        "stack_value": stack_value,
        "fallback_count": len(fb_list),
        "css": "\n\n".join(blocks + [root_css]),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for css-font-metric."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "calc_font_overrides":
        return calc_font_overrides(
            target_name=args.get("target_name", "Inter"),
            fallback_name=args.get("fallback_name", "Arial"),
            target_metrics=args.get("target_metrics"),
            fallback_metrics=args.get("fallback_metrics"),
        )
    if name == "list_fallback_profiles":
        return list_fallback_profiles(category=args.get("category"))
    if name == "estimate_cls_risk":
        return estimate_cls_risk(
            target_name=args.get("target_name", "Inter"),
            fallback_name=args.get("fallback_name", "Arial"),
            target_metrics=args.get("target_metrics"),
            fallback_metrics=args.get("fallback_metrics"),
        )
    if name == "generate_font_stack_css":
        return generate_font_stack_css(
            target_name=args.get("target_name", "Inter"),
            fallbacks=args.get("fallbacks"),
            generic_family=args.get("generic_family", "sans-serif"),
            css_var=args.get("css_var", "--font-sans"),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="CSS fallback font metric-override calculator CLI")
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
