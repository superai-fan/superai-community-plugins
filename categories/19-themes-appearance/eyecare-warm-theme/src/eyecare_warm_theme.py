"""EyeCare Warm Theme — warm-paper low-blue-light theme preset generator."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-eyecare-warm-theme"

HEX_RE = re.compile(r"^#?([0-9a-fA-F]{6})$")

READING_PRESETS: dict[str, dict[str, Any]] = {
    "dawn-paper": {
        "label_zh": "晨纸",
        "est_cct_k": 5100,
        "tokens": {
            "bg-canvas": "#FAF6EE",
            "bg-surface": "#F3EDE0",
            "bg-elevated": "#EBE3D1",
            "fg-primary": "#2C261E",
            "fg-secondary": "#4E4538",
            "fg-muted": "#6B5F4E",
            "border-subtle": "#D9CEB8",
            "accent": "#8A5A2B",
            "accent-fg": "#FFFBF4",
            "selection": "#E8D5B5",
        },
    },
    "parchment": {
        "label_zh": "羊皮纸",
        "est_cct_k": 4300,
        "tokens": {
            "bg-canvas": "#F4ECD8",
            "bg-surface": "#EBDFC4",
            "bg-elevated": "#E0D1B0",
            "fg-primary": "#2E251A",
            "fg-secondary": "#4F402E",
            "fg-muted": "#6A563E",
            "border-subtle": "#CCB894",
            "accent": "#7F4B1E",
            "accent-fg": "#FDF8EE",
            "selection": "#DFC597",
        },
    },
    "amber-desk": {
        "label_zh": "暖灯书桌",
        "est_cct_k": 3400,
        "tokens": {
            "bg-canvas": "#EEDBB8",
            "bg-surface": "#E4CCA1",
            "bg-elevated": "#D8BC8B",
            "fg-primary": "#281D11",
            "fg-secondary": "#473521",
            "fg-muted": "#61492E",
            "border-subtle": "#C1A370",
            "accent": "#6D3A12",
            "accent-fg": "#FBF3E4",
            "selection": "#D9B67A",
        },
    },
    "candle-night": {
        "label_zh": "夜读烛光",
        "est_cct_k": 2600,
        "tokens": {
            "bg-canvas": "#211A12",
            "bg-surface": "#2B2217",
            "bg-elevated": "#362B1D",
            "fg-primary": "#EED7B4",
            "fg-secondary": "#D2B78F",
            "fg-muted": "#B3966D",
            "border-subtle": "#4A3B28",
            "accent": "#E09A48",
            "accent-fg": "#211A12",
            "selection": "#543E22",
        },
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "generate_eyecare_theme",
        "description": "Generate an eye-care warm-paper low-blue-light theme preset with CSS variables and comfort metrics.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "preset": {"type": "string", "enum": list(READING_PRESETS), "default": "parchment"},
                "warmth": {"type": "number", "minimum": 0.0, "maximum": 1.0, "default": 0.0},
                "dim": {"type": "number", "minimum": 0.0, "maximum": 0.35, "default": 0.0},
                "prefix": {"type": "string", "default": "eyecare"},
            },
        },
    },
    {
        "name": "build_amber_ramp",
        "description": "Build an interpolated amber/sepia tonal ramp with WCAG contrast against a reference paper color.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "light_hex": {"type": "string", "default": "#FAF3E3"},
                "dark_hex": {"type": "string", "default": "#2A1C10"},
                "steps": {"type": "integer", "minimum": 5, "maximum": 11, "default": 9},
            },
        },
    },
    {
        "name": "compare_reading_presets",
        "description": "Compare built-in reading presets by blue-light attenuation score, glare index, and text contrast.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "min_contrast": {"type": "number", "default": 4.5},
            },
        },
    },
]


def _hex_to_rgb(value: str) -> tuple[int, int, int]:
    match = HEX_RE.match(value.strip())
    if not match:
        raise ValueError(f"Invalid 6-digit hex color: {value!r}")
    raw = match.group(1)
    return int(raw[0:2], 16), int(raw[2:4], 16), int(raw[4:6], 16)


def _rgb_to_hex(r: int, g: int, b: int) -> str:
    return f"#{max(0, min(255, r)):02X}{max(0, min(255, g)):02X}{max(0, min(255, b)):02X}"


def _linear(channel: int) -> float:
    s = channel / 255.0
    return s / 12.92 if s <= 0.03928 else ((s + 0.055) / 1.055) ** 2.4


def relative_luminance(hex_color: str) -> float:
    r, g, b = _hex_to_rgb(hex_color)
    return 0.2126 * _linear(r) + 0.7152 * _linear(g) + 0.0722 * _linear(b)


def contrast_ratio(fg: str, bg: str) -> float:
    l1, l2 = relative_luminance(fg), relative_luminance(bg)
    hi, lo = (l1, l2) if l1 >= l2 else (l2, l1)
    return round((hi + 0.05) / (lo + 0.05), 2)


def blue_light_attenuation_score(bg_hex: str) -> dict[str, Any]:
    """Estimate blue-light attenuation relative to standard pure white #FFFFFF."""
    _, g, b = _hex_to_rgb(bg_hex)
    lum = relative_luminance(bg_hex)
    blue_linear = _linear(b)
    green_linear = _linear(g)
    # 100 means zero linear blue emission; 0 means full #FFFFFF blue emission
    attenuation_pct = round((1.0 - blue_linear) * 100.0, 1)
    warm_ratio = round(green_linear / max(blue_linear, 0.001), 2)
    # Glare index scaled 0..100 based on relative luminance of canvas
    glare_index = round(lum * 100.0, 1)
    return {
        "blue_attenuation_pct": attenuation_pct,
        "warmth_green_blue_ratio": min(warm_ratio, 20.0),
        "glare_index": glare_index,
        "canvas_luminance": round(lum, 4),
    }


def _apply_warmth_and_dim(hex_color: str, warmth: float, dim: float) -> str:
    r, g, b = _hex_to_rgb(hex_color)
    # Shift blue down and slightly soften green for extra warmth
    b = int(round(b * (1.0 - 0.35 * warmth)))
    g = int(round(g * (1.0 - 0.08 * warmth)))
    factor = 1.0 - dim
    return _rgb_to_hex(int(round(r * factor)), int(round(g * factor)), int(round(b * factor)))


def _sanitize_prefix(prefix: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9-]", "", prefix.strip().lower()).strip("-")
    if not cleaned:
        raise ValueError("prefix must contain alphanumeric characters")
    return cleaned


def generate_eyecare_theme(
    preset: str = "parchment",
    warmth: float = 0.0,
    dim: float = 0.0,
    prefix: str = "eyecare",
) -> dict[str, Any]:
    if preset not in READING_PRESETS:
        raise ValueError(f"Unknown preset {preset!r}; expected one of {list(READING_PRESETS)}")
    if not (0.0 <= warmth <= 1.0):
        raise ValueError("warmth must be between 0.0 and 1.0")
    if not (0.0 <= dim <= 0.35):
        raise ValueError("dim must be between 0.0 and 0.35")
    safe_prefix = _sanitize_prefix(prefix)
    meta = READING_PRESETS[preset]
    tokens = {
        k: _apply_warmth_and_dim(v, warmth, dim)
        for k, v in meta["tokens"].items()
    }
    metrics = blue_light_attenuation_score(tokens["bg-canvas"])
    primary_contrast = contrast_ratio(tokens["fg-primary"], tokens["bg-canvas"])
    muted_contrast = contrast_ratio(tokens["fg-muted"], tokens["bg-canvas"])
    lines = [":root {"]
    for k, v in tokens.items():
        lines.append(f"  --{safe_prefix}-{k}: {v};")
    lines.append(f"  --{safe_prefix}-line-height-reading: 1.75;")
    lines.append(f"  --{safe_prefix}-measure: 66ch;")
    lines.append("}")
    return {
        "preset": preset,
        "label_zh": meta["label_zh"],
        "est_cct_k": max(1900, int(round(meta["est_cct_k"] - warmth * 700))),
        "warmth_adjustment": warmth,
        "dim_adjustment": dim,
        "metrics": metrics,
        "contrast": {
            "primary_on_canvas": primary_contrast,
            "muted_on_canvas": muted_contrast,
            "primary_passes_aa": primary_contrast >= 4.5,
            "primary_passes_aaa": primary_contrast >= 7.0,
        },
        "tokens": tokens,
        "css": "\n".join(lines),
    }


def build_amber_ramp(
    light_hex: str = "#FAF3E3",
    dark_hex: str = "#2A1C10",
    steps: int = 9,
) -> dict[str, Any]:
    if not isinstance(steps, int) or isinstance(steps, bool) or not (5 <= steps <= 11):
        raise ValueError("steps must be an integer between 5 and 11")
    r0, g0, b0 = _hex_to_rgb(light_hex)
    r1, g1, b1 = _hex_to_rgb(dark_hex)
    paper = _rgb_to_hex(r0, g0, b0)
    ramp: list[dict[str, Any]] = []
    for idx in range(steps):
        t = idx / (steps - 1)
        # Slight midpoint ease for visually balanced sepia steps
        eased = t ** 1.05
        hx = _rgb_to_hex(
            int(round(r0 + (r1 - r0) * eased)),
            int(round(g0 + (g1 - g0) * eased)),
            int(round(b0 + (b1 - b0) * eased)),
        )
        weight = int(round((idx + 1) * (900 / steps) / 50.0) * 50)
        if idx == 0:
            weight = 50
        elif idx == steps - 1:
            weight = 950
        ramp.append({
            "step": weight,
            "hex": hx,
            "luminance": round(relative_luminance(hx), 4),
            "contrast_vs_paper": contrast_ratio(hx, paper),
        })
    return {"light_hex": paper, "dark_hex": _rgb_to_hex(r1, g1, b1), "steps": steps, "ramp": ramp}


def compare_reading_presets(min_contrast: float = 4.5) -> dict[str, Any]:
    if not (1.0 <= min_contrast <= 21.0):
        raise ValueError("min_contrast must be between 1.0 and 21.0")
    entries: list[dict[str, Any]] = []
    for name in READING_PRESETS:
        theme = generate_eyecare_theme(preset=name)
        m = theme["metrics"]
        c = theme["contrast"]["primary_on_canvas"]
        comfort_score = round(
            0.55 * m["blue_attenuation_pct"]
            + 0.25 * (100.0 - m["glare_index"])
            + 0.20 * min(c / 15.0, 1.0) * 100.0,
            1,
        )
        entries.append({
            "preset": name,
            "label_zh": theme["label_zh"],
            "est_cct_k": theme["est_cct_k"],
            "blue_attenuation_pct": m["blue_attenuation_pct"],
            "glare_index": m["glare_index"],
            "primary_contrast": c,
            "meets_min_contrast": c >= min_contrast,
            "comfort_score": comfort_score,
        })
    entries.sort(key=lambda item: item["comfort_score"], reverse=True)
    return {
        "min_contrast": min_contrast,
        "recommended": entries[0]["preset"],
        "presets": entries,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    args = arguments if isinstance(arguments, dict) else {}
    try:
        if tool_name == "generate_eyecare_theme":
            result = generate_eyecare_theme(
                preset=str(args.get("preset", "parchment")),
                warmth=float(args.get("warmth", 0.0)),
                dim=float(args.get("dim", 0.0)),
                prefix=str(args.get("prefix", "eyecare")),
            )
            return {"ok": True, "result": result}
        if tool_name == "build_amber_ramp":
            result = build_amber_ramp(
                light_hex=str(args.get("light_hex", "#FAF3E3")),
                dark_hex=str(args.get("dark_hex", "#2A1C10")),
                steps=args.get("steps", 9),
            )
            return {"ok": True, "result": result}
        if tool_name == "compare_reading_presets":
            result = compare_reading_presets(min_contrast=float(args.get("min_contrast", 4.5)))
            return {"ok": True, "result": result}
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (ValueError, TypeError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="EyeCare Warm Theme MCP CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
    parsed = parser.parse_args(argv)
    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        print(json.dumps({"ok": False, "error": "Specify --list-tools or --tool"}, ensure_ascii=False))
        return 1
    try:
        args = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}, ensure_ascii=False))
        return 1
    resp = handle_tool(parsed.tool, args)
    print(json.dumps(resp, ensure_ascii=False, indent=2))
    return 0 if resp["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
