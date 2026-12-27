"""CVD Colorblindness & Palette Simulator.

Clean-room pure Python 3.12 stdlib implementation of linear-RGB Vienot CVD
simulation matrices (Protanopia, Deuteranopia, Tritanopia, Achromatopsia),
CIE Lab Delta-E separability checks, and palette remediation suggestions.
"""

from __future__ import annotations

import argparse
import colorsys
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-colorblind-sim-lab"

# Vienot (1999) / Machado-aligned linear-RGB 3x3 simulation matrices.
CVD_MATRICES: dict[str, tuple[tuple[float, float, float], ...]] = {
    "protanopia": (
        (0.152286, 1.052583, -0.204868),
        (0.114503, 0.786281, 0.099216),
        (-0.003882, -0.048116, 1.051998),
    ),
    "deuteranopia": (
        (0.367322, 0.860646, -0.227968),
        (0.280085, 0.672501, 0.047413),
        (-0.011820, 0.042940, 0.968881),
    ),
    "tritanopia": (
        (1.255528, -0.076749, -0.178779),
        (-0.078411, 0.930809, 0.147602),
        (0.004733, 0.691367, 0.303900),
    ),
    "achromatopsia": (
        (0.212656, 0.715158, 0.072186),
        (0.212656, 0.715158, 0.072186),
        (0.212656, 0.715158, 0.072186),
    ),
}

CVD_TYPES: tuple[str, ...] = ("protanopia", "deuteranopia", "tritanopia", "achromatopsia")

SAFE_PALETTES: dict[str, list[str]] = {
    "okabe_ito": ["#000000", "#e69f00", "#56b4e9", "#009e73", "#f0e442", "#0072b2", "#d55e00", "#cc79a7"],
    "cool_warm_high_contrast": ["#0f4c81", "#4da3ff", "#f59e0b", "#b91c1c", "#111827", "#cbd5e1"],
    "status_safe": ["#0072b2", "#009e73", "#e69f00", "#cc3311", "#6b7280"],
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "simulate_color",
        "description": "Simulate a hex color across Protanopia, Deuteranopia, Tritanopia, and Achromatopsia with severity interpolation.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "hex": {"type": "string", "description": "Input hex color (#RGB or #RRGGBB)."},
                "cvd_type": {"type": "string", "enum": [*CVD_TYPES, "all"]},
                "severity": {"type": "number", "description": "Deficiency severity from 0.0 (normal) to 1.0 (full dichromacy)."},
            },
            "required": ["hex"],
        },
    },
    {
        "name": "audit_palette_cvd",
        "description": "Check pairwise CIE Lab Delta-E separability across a palette under normal vision and all CVD simulations.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "colors": {
                    "type": "array",
                    "items": {"type": "string"},
                    "minItems": 2,
                    "description": "List of hex colors to check pairwise.",
                },
                "min_delta_e": {"type": "number", "description": "Minimum acceptable CIE76 Delta-E (default 12.0)."},
                "severity": {"type": "number", "description": "CVD simulation severity in [0.0, 1.0] (default 1.0)."},
                "include_achromatopsia": {"type": "boolean", "description": "Include full monochromacy in failure counts (default false)."},
            },
            "required": ["colors"],
        },
    },
    {
        "name": "suggest_cvd_fixes",
        "description": "Suggest adjusted hex colors for colliding palette pairs to improve minimum Delta-E across CVD types.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "colors": {"type": "array", "items": {"type": "string"}, "minItems": 2},
                "min_delta_e": {"type": "number"},
            },
            "required": ["colors"],
        },
    },
    {
        "name": "safe_palette_presets",
        "description": "Return curated CVD-friendly categorical color palettes with verified Delta-E audit summaries.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "enum": list(SAFE_PALETTES.keys())},
            },
        },
    },
]


def _clamp01(v: float) -> float:
    return 0.0 if v < 0.0 else (1.0 if v > 1.0 else v)


def _parse_hex(color: str) -> tuple[float, float, float]:
    if not isinstance(color, str):
        raise ValueError("Hex color must be a string.")
    raw = color.strip()
    if raw.startswith("#"):
        raw = raw[1:]
    if len(raw) == 3:
        raw = "".join(ch * 2 for ch in raw)
    if len(raw) != 6:
        raise ValueError(f"Invalid hex color: {color!r}")
    try:
        return (int(raw[0:2], 16) / 255.0, int(raw[2:4], 16) / 255.0, int(raw[4:6], 16) / 255.0)
    except ValueError as exc:
        raise ValueError(f"Invalid hex digits in color: {color!r}") from exc


def _rgb_to_hex(rgb: tuple[float, float, float]) -> str:
    return "#{:02x}{:02x}{:02x}".format(*(int(round(_clamp01(c) * 255.0)) for c in rgb))


def _srgb_to_linear(c: float) -> float:
    x = _clamp01(c)
    return x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4


def _linear_to_srgb(c: float) -> float:
    x = _clamp01(c)
    return 12.92 * x if x <= 0.0031308 else 1.055 * (x ** (1.0 / 2.4)) - 0.055


def _rgb_to_lab(rgb: tuple[float, float, float]) -> tuple[float, float, float]:
    r, g, b = (_srgb_to_linear(ch) for ch in rgb)
    x = 0.4124564 * r + 0.3575761 * g + 0.1804375 * b
    y = 0.2126729 * r + 0.7151522 * g + 0.0721750 * b
    z = 0.0193339 * r + 0.1191920 * g + 0.9503041 * b

    # D65 reference white point.
    xr, yr, zr = x / 0.95047, y / 1.00000, z / 1.08883
    delta = 6.0 / 29.0
    delta3 = delta ** 3
    factor = 1.0 / (3.0 * delta * delta)

    def _f(t: float) -> float:
        return t ** (1.0 / 3.0) if t > delta3 else factor * t + 4.0 / 29.0

    fx, fy, fz = _f(xr), _f(yr), _f(zr)
    return (116.0 * fy - 16.0, 500.0 * (fx - fy), 200.0 * (fy - fz))


def delta_e_76(hex_a: str, hex_b: str) -> float:
    """Compute CIE76 Delta-E perceptual distance between two hex colors."""
    la, aa, ba = _rgb_to_lab(_parse_hex(hex_a))
    lb, ab, bb = _rgb_to_lab(_parse_hex(hex_b))
    return math.sqrt((la - lb) ** 2 + (aa - ab) ** 2 + (ba - bb) ** 2)


def _apply_cvd_hex(color: str, cvd_type: str, severity: float = 1.0) -> str:
    lin_r, lin_g, lin_b = (_srgb_to_linear(ch) for ch in _parse_hex(color))
    mat = CVD_MATRICES[cvd_type]
    sim_r = mat[0][0] * lin_r + mat[0][1] * lin_g + mat[0][2] * lin_b
    sim_g = mat[1][0] * lin_r + mat[1][1] * lin_g + mat[1][2] * lin_b
    sim_b = mat[2][0] * lin_r + mat[2][1] * lin_g + mat[2][2] * lin_b

    blend_r = lin_r * (1.0 - severity) + sim_r * severity
    blend_g = lin_g * (1.0 - severity) + sim_g * severity
    blend_b = lin_b * (1.0 - severity) + sim_b * severity
    return _rgb_to_hex((_linear_to_srgb(blend_r), _linear_to_srgb(blend_g), _linear_to_srgb(blend_b)))


def simulate_color(hex_color: str, cvd_type: str = "all", severity: float = 1.0) -> dict[str, Any]:
    """Simulate a single hex color across one or all CVD types."""
    if not (0.0 <= severity <= 1.0):
        raise ValueError("severity must be between 0.0 and 1.0.")
    norm = _rgb_to_hex(_parse_hex(hex_color))
    mode = cvd_type.strip().lower()
    if mode != "all" and mode not in CVD_MATRICES:
        raise ValueError(f"Unknown cvd_type: {cvd_type!r}. Choose from {list(CVD_TYPES)} or 'all'.")

    targets = CVD_TYPES if mode == "all" else (mode,)
    simulations: dict[str, dict[str, Any]] = {}
    for kind in targets:
        sim_hex = _apply_cvd_hex(norm, kind, severity)
        simulations[kind] = {
            "hex": sim_hex,
            "delta_e_from_source": round(delta_e_76(norm, sim_hex), 2),
        }
    return {
        "source": norm,
        "severity": severity,
        "simulations": simulations,
    }


def audit_palette_cvd(
    colors: list[str],
    min_delta_e: float = 12.0,
    severity: float = 1.0,
    include_achromatopsia: bool = False,
) -> dict[str, Any]:
    """Audit pairwise Delta-E separability across a palette under normal and CVD vision."""
    if not isinstance(colors, list) or len(colors) < 2:
        raise ValueError("colors must be a list of at least 2 hex colors.")
    if min_delta_e <= 0.0 or min_delta_e > 100.0:
        raise ValueError("min_delta_e must be in (0, 100].")
    if not (0.0 <= severity <= 1.0):
        raise ValueError("severity must be between 0.0 and 1.0.")

    norm_colors = [_rgb_to_hex(_parse_hex(c)) for c in colors]
    active_modes: tuple[str, ...] = CVD_TYPES if include_achromatopsia else ("protanopia", "deuteranopia", "tritanopia")
    by_mode: dict[str, dict[str, Any]] = {}
    confusing_pairs: list[dict[str, Any]] = []

    normal_min = 999.0
    for i in range(len(norm_colors)):
        for j in range(i + 1, len(norm_colors)):
            normal_min = min(normal_min, delta_e_76(norm_colors[i], norm_colors[j]))

    worst_overall = normal_min
    for kind in active_modes:
        sim_list = [_apply_cvd_hex(c, kind, severity) for c in norm_colors]
        mode_min = 999.0
        mode_fails = 0
        for i in range(len(sim_list)):
            for j in range(i + 1, len(sim_list)):
                de = delta_e_76(sim_list[i], sim_list[j])
                mode_min = min(mode_min, de)
                if de < min_delta_e:
                    mode_fails += 1
                    confusing_pairs.append({
                        "cvd_type": kind,
                        "index_a": i,
                        "index_b": j,
                        "source_a": norm_colors[i],
                        "source_b": norm_colors[j],
                        "simulated_a": sim_list[i],
                        "simulated_b": sim_list[j],
                        "delta_e": round(de, 2),
                    })
        worst_overall = min(worst_overall, mode_min)
        by_mode[kind] = {
            "simulated_palette": sim_list,
            "min_delta_e": round(mode_min, 2),
            "failing_pairs": mode_fails,
        }

    confusing_pairs.sort(key=lambda item: item["delta_e"])
    if worst_overall >= 20.0:
        grade = "A"
    elif worst_overall >= min_delta_e:
        grade = "B"
    elif worst_overall >= 7.0:
        grade = "C"
    else:
        grade = "D"

    return {
        "palette": norm_colors,
        "min_delta_e_threshold": min_delta_e,
        "severity": severity,
        "normal_min_delta_e": round(normal_min, 2),
        "worst_cvd_delta_e": round(worst_overall, 2),
        "grade": grade,
        "confusing_pair_count": len(confusing_pairs),
        "confusing_pairs": confusing_pairs[:30],
        "by_cvd_type": by_mode,
    }


def _min_cvd_distance_to_others(candidate: str, others: list[str]) -> float:
    worst = 999.0
    for other in others:
        worst = min(worst, delta_e_76(candidate, other))
        for kind in ("protanopia", "deuteranopia", "tritanopia"):
            sa = _apply_cvd_hex(candidate, kind, 1.0)
            sb = _apply_cvd_hex(other, kind, 1.0)
            worst = min(worst, delta_e_76(sa, sb))
    return worst


def suggest_cvd_fixes(colors: list[str], min_delta_e: float = 12.0) -> dict[str, Any]:
    """Adjust colliding palette colors to increase minimum Delta-E across CVD modes."""
    baseline = audit_palette_cvd(colors, min_delta_e=min_delta_e, severity=1.0)
    adjusted = list(baseline["palette"])
    changes: list[dict[str, Any]] = []

    if baseline["confusing_pair_count"] == 0:
        return {
            "improved": False,
            "before_worst_delta_e": baseline["worst_cvd_delta_e"],
            "after_worst_delta_e": baseline["worst_cvd_delta_e"],
            "adjusted_palette": adjusted,
            "changes": changes,
        }

    # Iteratively adjust the second color of the worst colliding pair.
    for _ in range(len(adjusted) * 2):
        check = audit_palette_cvd(adjusted, min_delta_e=min_delta_e, severity=1.0)
        if check["confusing_pair_count"] == 0:
            break
        worst_pair = check["confusing_pairs"][0]
        idx = worst_pair["index_b"]
        original = adjusted[idx]
        r, g, b = _parse_hex(original)
        h, l_val, s = colorsys.rgb_to_hls(r, g, b)
        others = [c for pos, c in enumerate(adjusted) if pos != idx]

        best_hex = original
        best_score = _min_cvd_distance_to_others(original, others)
        for hue_shift in (0.0, 30.0, -30.0, 60.0, -60.0, 120.0, -120.0, 180.0):
            for l_target in (0.28, 0.42, 0.58, 0.74, 0.86):
                cand_r, cand_g, cand_b = colorsys.hls_to_rgb(
                    (h + hue_shift / 360.0) % 1.0,
                    l_target,
                    max(0.55, s),
                )
                cand_hex = _rgb_to_hex((cand_r, cand_g, cand_b))
                score = _min_cvd_distance_to_others(cand_hex, others)
                if score > best_score + 0.5:
                    best_score = score
                    best_hex = cand_hex

        if best_hex == original:
            break
        adjusted[idx] = best_hex
        changes.append({
            "index": idx,
            "from": original,
            "to": best_hex,
            "min_cvd_delta_e_after": round(best_score, 2),
        })

    final_audit = audit_palette_cvd(adjusted, min_delta_e=min_delta_e, severity=1.0)
    return {
        "improved": final_audit["worst_cvd_delta_e"] > baseline["worst_cvd_delta_e"],
        "before_worst_delta_e": baseline["worst_cvd_delta_e"],
        "after_worst_delta_e": final_audit["worst_cvd_delta_e"],
        "before_grade": baseline["grade"],
        "after_grade": final_audit["grade"],
        "adjusted_palette": adjusted,
        "changes": changes,
    }


def safe_palette_presets(name: str = "okabe_ito") -> dict[str, Any]:
    """Return a curated CVD-friendly categorical color palette with audit summary."""
    key = name.strip().lower()
    if key not in SAFE_PALETTES:
        raise ValueError(f"Unknown preset: {name!r}. Choose from {list(SAFE_PALETTES)}.")
    colors = SAFE_PALETTES[key]
    summary = audit_palette_cvd(colors, min_delta_e=10.0, severity=1.0)
    return {
        "name": key,
        "available_presets": list(SAFE_PALETTES.keys()),
        "colors": colors,
        "worst_cvd_delta_e": summary["worst_cvd_delta_e"],
        "grade": summary["grade"],
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocation by name."""
    args = arguments or {}
    try:
        if name == "simulate_color":
            data = simulate_color(
                hex_color=args["hex"],
                cvd_type=args.get("cvd_type", "all"),
                severity=float(args.get("severity", 1.0)),
            )
        elif name == "audit_palette_cvd":
            data = audit_palette_cvd(
                colors=args["colors"],
                min_delta_e=float(args.get("min_delta_e", 12.0)),
                severity=float(args.get("severity", 1.0)),
                include_achromatopsia=bool(args.get("include_achromatopsia", False)),
            )
        elif name == "suggest_cvd_fixes":
            data = suggest_cvd_fixes(
                colors=args["colors"],
                min_delta_e=float(args.get("min_delta_e", 12.0)),
            )
        elif name == "safe_palette_presets":
            data = safe_palette_presets(name=args.get("name", "okabe_ito"))
        else:
            return {"ok": False, "plugin": PLUGIN_ID, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin": PLUGIN_ID, "tool": name, "result": data}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="CVD Colorblindness & Palette Simulator CLI")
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
