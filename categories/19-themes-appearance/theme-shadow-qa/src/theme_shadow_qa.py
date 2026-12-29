"""Pure-stdlib dark/light UI elevation contrast, border separation, and box-shadow auditor."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-theme-shadow-qa"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_elevation_theme",
        "description": "Audit light/dark UI elevation specs for invisible dark shadows, weak surface separation, and harsh opacity.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "levels": {"type": "array", "items": {"type": "object"}},
                "mode": {"type": "string", "enum": ["light", "dark"], "default": "dark"},
                "parent_bg": {"type": "string", "default": "#0f172a"},
            },
            "required": ["levels"],
        },
    },
    {
        "name": "check_surface_separation",
        "description": "Measure relative luminance delta and contrast ratio between a card surface and parent backdrop.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "surface": {"type": "string"},
                "parent_bg": {"type": "string"},
                "mode": {"type": "string", "enum": ["light", "dark"], "default": "dark"},
            },
            "required": ["surface", "parent_bg"],
        },
    },
    {
        "name": "parse_shadow_layers",
        "description": "Parse single or comma-separated CSS box-shadow values into structured layer metrics.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "shadow": {"type": "string"},
            },
            "required": ["shadow"],
        },
    },
    {
        "name": "recommend_dark_elevation",
        "description": "Generate layered dark-mode surface tint hexes and hairline border tokens.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "base_hex": {"type": "string", "default": "#0f172a"},
                "levels": {"type": "integer", "default": 4},
            },
        },
    },
]


def _validate_hex(color: str) -> str:
    cleaned = str(color).strip().lower()
    if re.fullmatch(r"#[0-9a-f]{3}", cleaned):
        return f"#{cleaned[1]*2}{cleaned[2]*2}{cleaned[3]*2}"
    if re.fullmatch(r"#[0-9a-f]{6}", cleaned):
        return cleaned
    raise ValueError(f"Invalid hex color: {color!r}")


def _hex_to_rgb(color: str) -> tuple[int, int, int]:
    norm = _validate_hex(color)
    return (int(norm[1:3], 16), int(norm[3:5], 16), int(norm[5:7], 16))


def _rgb_to_hex(rgb: tuple[int, int, int]) -> str:
    return f"#{max(0, min(255, rgb[0])):02x}{max(0, min(255, rgb[1])):02x}{max(0, min(255, rgb[2])):02x}"


def _relative_luminance(rgb: tuple[int, int, int]) -> float:
    lin = [(c / 255.0) / 12.92 if c / 255.0 <= 0.03928 else (((c / 255.0) + 0.055) / 1.055) ** 2.4 for c in rgb]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def _contrast_ratio(hex_a: str, hex_b: str) -> float:
    la = _relative_luminance(_hex_to_rgb(hex_a))
    lb = _relative_luminance(_hex_to_rgb(hex_b))
    hi, lo = max(la, lb), min(la, lb)
    return round((hi + 0.05) / (lo + 0.05), 2)


def _split_shadow_layers(shadow: str) -> list[str]:
    layers: list[str] = []
    cur: list[str] = []
    depth = 0
    for ch in shadow:
        if ch == "(":
            depth += 1
        elif ch == ")" and depth > 0:
            depth -= 1
        if ch == "," and depth == 0:
            seg = "".join(cur).strip()
            if seg:
                layers.append(seg)
            cur = []
        else:
            cur.append(ch)
    tail = "".join(cur).strip()
    if tail:
        layers.append(tail)
    return layers


def parse_shadow_layers(shadow: str) -> dict[str, Any]:
    """Parse CSS box-shadow string into structured layer dicts."""
    if not isinstance(shadow, str):
        raise ValueError("shadow must be a string.")
    cleaned = shadow.strip()
    if not cleaned or cleaned.lower() == "none":
        return {"layer_count": 0, "is_none": True, "layers": []}

    layers: list[dict[str, Any]] = []
    for raw_layer in _split_shadow_layers(cleaned):
        inset = bool(re.search(r"\binset\b", raw_layer, flags=re.IGNORECASE))
        rgba_m = re.search(
            r"rgba?\(\s*(\d+(?:\.\d+)?)\s*,\s*(\d+(?:\.\d+)?)\s*,\s*(\d+(?:\.\d+)?)(?:\s*,\s*(\d+(?:\.\d+)?))?\s*\)",
            raw_layer,
            flags=re.IGNORECASE,
        )
        hex_m = re.search(r"#([0-9a-fA-F]{3}|[0-9a-fA-F]{6})\b", raw_layer)
        alpha = 1.0
        color_hex = "#000000"
        if rgba_m:
            r, g, b = (int(round(float(rgba_m.group(i)))) for i in (1, 2, 3))
            color_hex = _rgb_to_hex((r, g, b))
            alpha = float(rgba_m.group(4)) if rgba_m.group(4) is not None else 1.0
        elif hex_m:
            color_hex = _validate_hex(hex_m.group(0))
        color_lum = _relative_luminance(_hex_to_rgb(color_hex))

        # Remove color token before reading length values
        stripped = re.sub(r"rgba?\([^)]*\)|#[0-9a-fA-F]{3,6}|\binset\b", "", raw_layer, flags=re.IGNORECASE)
        nums = [float(n) for n in re.findall(r"(-?\d+(?:\.\d+)?)(?:px)?", stripped)]
        layers.append({
            "raw": raw_layer,
            "inset": inset,
            "offset_x": nums[0] if len(nums) >= 1 else 0.0,
            "offset_y": nums[1] if len(nums) >= 2 else 0.0,
            "blur": nums[2] if len(nums) >= 3 else 0.0,
            "spread": nums[3] if len(nums) >= 4 else 0.0,
            "color": color_hex,
            "alpha": round(alpha, 3),
            "color_luminance": round(color_lum, 4),
        })
    return {"layer_count": len(layers), "is_none": False, "layers": layers}


def check_surface_separation(surface: str, parent_bg: str, mode: str = "dark") -> dict[str, Any]:
    """Measure separation between elevated card surface and parent background."""
    if mode not in {"light", "dark"}:
        raise ValueError("mode must be 'light' or 'dark'.")
    s_hex = _validate_hex(surface)
    p_hex = _validate_hex(parent_bg)
    s_lum = _relative_luminance(_hex_to_rgb(s_hex))
    p_lum = _relative_luminance(_hex_to_rgb(p_hex))
    delta = round(s_lum - p_lum, 4)
    ratio = _contrast_ratio(s_hex, p_hex)
    abs_delta = abs(delta)
    if abs_delta >= 0.04 or ratio >= 1.25:
        clarity = "clear"
    elif abs_delta >= 0.012 or ratio >= 1.08:
        clarity = "subtle"
    else:
        clarity = "flat"
    return {
        "surface": s_hex,
        "parent_bg": p_hex,
        "mode": mode,
        "surface_luminance": round(s_lum, 4),
        "parent_luminance": round(p_lum, 4),
        "luminance_delta": delta,
        "contrast_ratio": ratio,
        "clarity": clarity,
    }


def audit_elevation_theme(
    levels: list[dict[str, Any]],
    mode: str = "dark",
    parent_bg: str = "#0f172a",
) -> dict[str, Any]:
    """Audit a list of UI elevation specs for shadow visibility, border support, and surface separation."""
    if mode not in {"light", "dark"}:
        raise ValueError("mode must be 'light' or 'dark'.")
    if not isinstance(levels, list) or not levels:
        raise ValueError("levels must be a non-empty list.")
    base_bg = _validate_hex(parent_bg)
    findings: list[dict[str, Any]] = []
    results: list[dict[str, Any]] = []

    for idx, spec in enumerate(levels):
        if not isinstance(spec, dict):
            raise ValueError(f"Level spec at index {idx} must be an object.")
        name = str(spec.get("name", f"level-{idx + 1}")).strip()
        surf = _validate_hex(spec.get("surface", base_bg))
        backdrop = _validate_hex(spec.get("parent_bg", base_bg))
        shadow = str(spec.get("shadow", "none"))
        border = spec.get("border_color")
        border_hex = _validate_hex(border) if isinstance(border, str) and border.strip().lower() not in {"", "none"} else None

        sep = check_surface_separation(surf, backdrop, mode=mode)
        sh = parse_shadow_layers(shadow)
        border_ratio = _contrast_ratio(border_hex, backdrop) if border_hex else 0.0

        level_issues: list[str] = []
        if mode == "dark":
            has_dark_shadow = any(l["color_luminance"] < 0.05 and not l["inset"] for l in sh["layers"])
            has_border = border_hex is not None and border_ratio >= 1.35
            if has_dark_shadow and not has_border and sep["clarity"] == "flat":
                msg = f"'{name}' relies on invisible dark-on-dark shadow with flat surface and no crisp border."
                findings.append({"severity": "error", "code": "invisible_dark_shadow", "level": name, "message": msg})
                level_issues.append("invisible_dark_shadow")
            elif not has_border and sep["clarity"] == "flat":
                msg = f"'{name}' has no visible border and almost zero luminance step against {backdrop}."
                findings.append({"severity": "warning", "code": "weak_dark_separation", "level": name, "message": msg})
                level_issues.append("weak_dark_separation")
            if border_hex and border_ratio < 1.25:
                msg = f"'{name}' border {border_hex} vs {backdrop} contrast {border_ratio}:1 is too faint."
                findings.append({"severity": "warning", "code": "faint_dark_border", "level": name, "message": msg})
                level_issues.append("faint_dark_border")
        else:
            for layer in sh["layers"]:
                if layer["alpha"] > 0.35 and layer["color_luminance"] < 0.05:
                    msg = f"'{name}' light-mode shadow opacity {layer['alpha']} is overly harsh (> 0.35)."
                    findings.append({"severity": "warning", "code": "harsh_light_shadow", "level": name, "message": msg})
                    level_issues.append("harsh_light_shadow")
            if sep["clarity"] == "flat" and sh["is_none"] and border_hex is None:
                msg = f"'{name}' is indistinguishable from background (no shadow, border, or surface delta)."
                findings.append({"severity": "warning", "code": "flat_light_card", "level": name, "message": msg})
                level_issues.append("flat_light_card")

        results.append({
            "name": name,
            "surface": surf,
            "border_color": border_hex,
            "border_contrast": border_ratio,
            "separation": sep["clarity"],
            "shadow_layers": sh["layer_count"],
            "issues": level_issues,
        })

    penalties = {"error": 22, "warning": 10}
    score = max(0, 100 - sum(penalties.get(f["severity"], 0) for f in findings))
    return {
        "plugin_id": PLUGIN_ID,
        "mode": mode,
        "score": score,
        "passed": not any(f["severity"] == "error" for f in findings),
        "level_count": len(results),
        "levels": results,
        "findings": findings,
    }


def recommend_dark_elevation(base_hex: str = "#0f172a", levels: int = 4) -> dict[str, Any]:
    """Generate dark-mode elevation tints paired with visible hairline border tokens."""
    if levels < 1 or levels > 6:
        raise ValueError("levels must be between 1 and 6.")
    br, bg, bb = _hex_to_rgb(_validate_hex(base_hex))
    out: list[dict[str, Any]] = []
    for idx in range(levels):
        step = idx + 1
        mix = min(0.24, 0.045 * step)
        sr = int(round(br + (255 - br) * mix))
        sg = int(round(bg + (255 - bg) * mix))
        sb = int(round(bb + (255 - bb) * mix))
        surf_hex = _rgb_to_hex((sr, sg, sb))
        b_mix = min(0.36, 0.14 + 0.045 * step)
        border_hex = _rgb_to_hex((
            int(round(br + (255 - br) * b_mix)),
            int(round(bg + (255 - bg) * b_mix)),
            int(round(bb + (255 - bb) * b_mix)),
        ))
        out.append({
            "name": f"elev-{step}",
            "surface": surf_hex,
            "border_color": border_hex,
            "shadow": f"0 1px 0 0 rgba(255, 255, 255, {round(0.03 + 0.015 * step, 3)}) inset, 0 {step * 2}px {step * 6}px rgba(0, 0, 0, 0.32)",
            "contrast_vs_base": _contrast_ratio(surf_hex, _validate_hex(base_hex)),
            "border_contrast_vs_base": _contrast_ratio(border_hex, _validate_hex(base_hex)),
        })
    return {
        "base_hex": _validate_hex(base_hex),
        "level_count": len(out),
        "levels": out,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for theme-shadow-qa."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "audit_elevation_theme":
        return audit_elevation_theme(
            levels=args["levels"],
            mode=args.get("mode", "dark"),
            parent_bg=args.get("parent_bg", "#0f172a"),
        )
    if name == "check_surface_separation":
        return check_surface_separation(
            surface=args["surface"],
            parent_bg=args["parent_bg"],
            mode=args.get("mode", "dark"),
        )
    if name == "parse_shadow_layers":
        return parse_shadow_layers(shadow=args["shadow"])
    if name == "recommend_dark_elevation":
        return recommend_dark_elevation(
            base_hex=args.get("base_hex", "#0f172a"),
            levels=int(args.get("levels", 4)),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Dark/light elevation contrast & shadow QA CLI")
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
