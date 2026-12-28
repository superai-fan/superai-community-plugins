"""Accessible Subtitle Styling & Contrast QA using pure Python stdlib."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-sub-color-style"

STYLE_PRESETS: dict[str, dict[str, Any]] = {
    "netflix_box": {
        "description": "White text on 75% opaque charcoal box — strong legibility on every frame.",
        "text_color": "#FFFFFF",
        "bg_color": "#111111",
        "bg_opacity": 0.75,
        "outline_color": "#000000",
        "outline_px": 0.0,
    },
    "high_contrast_yellow": {
        "description": "Classic broadcast amber-yellow text with solid dark box.",
        "text_color": "#FFE047",
        "bg_color": "#0A0A0A",
        "bg_opacity": 0.85,
        "outline_color": "#000000",
        "outline_px": 2.0,
    },
    "clean_outlined": {
        "description": "Crisp white text with bold dark outline for unobtrusive framing.",
        "text_color": "#FFFFFF",
        "bg_color": "#000000",
        "bg_opacity": 0.0,
        "outline_color": "#101010",
        "outline_px": 3.0,
    },
    "soft_cinema": {
        "description": "Warm off-white text on translucent slate box reducing glare.",
        "text_color": "#F3F4F6",
        "bg_color": "#0F172A",
        "bg_opacity": 0.72,
        "outline_color": "#020617",
        "outline_px": 1.0,
    },
}

DEFAULT_FRAMES = {"dark": "#121212", "mid": "#7F8794", "light": "#F2F4F7"}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_subtitle_contrast",
        "description": "Evaluate WCAG 2.1 contrast of subtitle text, box, and outline over light/mid/dark frames.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text_color": {"type": "string", "default": "#FFFFFF"},
                "bg_color": {"type": "string", "default": "#000000"},
                "bg_opacity": {"type": "number", "default": 0.75, "minimum": 0.0, "maximum": 1.0},
                "outline_color": {"type": "string", "default": "#000000"},
                "outline_px": {"type": "number", "default": 0.0},
                "sample_frames": {"type": "object"},
                "target_ratio": {"type": "number", "default": 4.5},
            },
        },
    },
    {
        "name": "recommend_accessible_style",
        "description": "Recommend WCAG-compliant subtitle style presets and verify their worst-case contrast.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "preset": {"type": "string", "enum": list(STYLE_PRESETS.keys())},
                "target_ratio": {"type": "number", "default": 4.5},
            },
        },
    },
    {
        "name": "export_vtt_cue_css",
        "description": "Export WebVTT ::cue CSS rule for a subtitle style configuration.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text_color": {"type": "string", "default": "#FFFFFF"},
                "bg_color": {"type": "string", "default": "#111111"},
                "bg_opacity": {"type": "number", "default": 0.75},
                "outline_color": {"type": "string", "default": "#000000"},
                "outline_px": {"type": "number", "default": 0.0},
                "font_size": {"type": "string", "default": "1.1em"},
            },
        },
    },
    {
        "name": "export_ass_style_line",
        "description": "Generate an ASS [V4+ Styles] Style: definition with proper &HAABBGGRR colors.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "style_name": {"type": "string", "default": "Default"},
                "font_name": {"type": "string", "default": "Noto Sans CJK SC"},
                "font_size": {"type": "integer", "default": 54},
                "text_color": {"type": "string", "default": "#FFFFFF"},
                "bg_color": {"type": "string", "default": "#111111"},
                "bg_opacity": {"type": "number", "default": 0.75},
                "outline_color": {"type": "string", "default": "#000000"},
                "outline_px": {"type": "number", "default": 2.0},
                "margin_v": {"type": "integer", "default": 48},
            },
        },
    },
]


def _parse_hex(color: str) -> tuple[int, int, int]:
    cleaned = color.strip().lstrip("#")
    if len(cleaned) == 3 and re.fullmatch(r"[0-9a-fA-F]{3}", cleaned):
        cleaned = "".join(ch * 2 for ch in cleaned)
    if not re.fullmatch(r"[0-9a-fA-F]{6}", cleaned):
        raise ValueError(f"Invalid hex color: {color}. Expected #RRGGBB or #RGB.")
    return int(cleaned[0:2], 16), int(cleaned[2:4], 16), int(cleaned[4:6], 16)


def _blend(fg: tuple[int, int, int], bg: tuple[int, int, int], alpha: float) -> tuple[int, int, int]:
    a = max(0.0, min(1.0, float(alpha)))
    return (
        int(round(fg[0] * a + bg[0] * (1.0 - a))),
        int(round(fg[1] * a + bg[1] * (1.0 - a))),
        int(round(fg[2] * a + bg[2] * (1.0 - a))),
    )


def _rel_luminance(rgb: tuple[int, int, int]) -> float:
    def ch(v: int) -> float:
        s = v / 255.0
        return s / 12.92 if s <= 0.03928 else ((s + 0.055) / 1.055) ** 2.4

    return 0.2126 * ch(rgb[0]) + 0.7152 * ch(rgb[1]) + 0.0722 * ch(rgb[2])


def _contrast_ratio(c1: tuple[int, int, int], c2: tuple[int, int, int]) -> float:
    l1, l2 = _rel_luminance(c1), _rel_luminance(c2)
    hi, lo = max(l1, l2), min(l1, l2)
    return (hi + 0.05) / (lo + 0.05)


def _hex_to_ass_color(color: str, opacity: float = 1.0) -> str:
    r, g, b = _parse_hex(color)
    # ASS alpha is inverted: 00 = opaque, FF = fully transparent.
    alpha = int(round((1.0 - max(0.0, min(1.0, opacity))) * 255.0))
    return f"&H{alpha:02X}{b:02X}{g:02X}{r:02X}"


def audit_subtitle_contrast(
    text_color: str = "#FFFFFF",
    bg_color: str = "#000000",
    bg_opacity: float = 0.75,
    outline_color: str = "#000000",
    outline_px: float = 0.0,
    sample_frames: dict[str, str] | None = None,
    target_ratio: float = 4.5,
) -> dict[str, Any]:
    """Audit subtitle contrast composited over light/mid/dark video frame colors."""
    if not (0.0 <= bg_opacity <= 1.0):
        raise ValueError("bg_opacity must be between 0.0 and 1.0.")
    fg = _parse_hex(text_color)
    bg = _parse_hex(bg_color)
    out_rgb = _parse_hex(outline_color)
    frames = sample_frames or DEFAULT_FRAMES

    frame_results: dict[str, dict[str, Any]] = {}
    issues: list[str] = []
    worst_ratio = 999.0

    for label, frame_hex in frames.items():
        frame_rgb = _parse_hex(frame_hex)
        composited = _blend(fg=bg, bg=frame_rgb, alpha=bg_opacity)
        ratio = _contrast_ratio(fg, composited)
        worst_ratio = min(worst_ratio, ratio)
        frame_results[label] = {
            "frame_hex": frame_hex,
            "composited_bg_hex": f"#{composited[0]:02X}{composited[1]:02X}{composited[2]:02X}",
            "contrast_ratio": round(ratio, 2),
            "passes_aa": ratio >= 4.5,
            "passes_aaa": ratio >= 7.0,
        }
        if ratio < target_ratio:
            issues.append(f"Low contrast on '{label}' frame ({ratio:.2f}:1 < {target_ratio}:1).")

    outline_ratio = _contrast_ratio(fg, out_rgb)
    if bg_opacity < 0.45 and outline_px < 1.5:
        issues.append("Translucent/missing box (<45% opacity) needs outline_px >= 1.5 for bright frames.")
    if outline_px > 0.0 and outline_ratio < 3.0:
        issues.append(f"Outline contrast against text is weak ({outline_ratio:.2f}:1 < 3.0:1).")

    passed = (worst_ratio >= target_ratio) or (bg_opacity < 0.45 and outline_px >= 2.0 and outline_ratio >= 4.5)
    return {
        "text_color": text_color.upper(),
        "bg_color": bg_color.upper(),
        "bg_opacity": float(bg_opacity),
        "outline_contrast_ratio": round(outline_ratio, 2),
        "worst_frame_contrast": round(worst_ratio, 2) if frame_results else 0.0,
        "frames": frame_results,
        "passed": passed,
        "issues": issues,
    }


def recommend_accessible_style(
    preset: str | None = None,
    target_ratio: float = 4.5,
) -> dict[str, Any]:
    """Return audited accessible subtitle style preset(s)."""
    if preset is not None:
        if preset not in STYLE_PRESETS:
            raise ValueError(f"Unknown preset: {preset}. Expected one of {list(STYLE_PRESETS.keys())}.")
        spec = STYLE_PRESETS[preset]
        audit = audit_subtitle_contrast(
            text_color=spec["text_color"],
            bg_color=spec["bg_color"],
            bg_opacity=spec["bg_opacity"],
            outline_color=spec["outline_color"],
            outline_px=spec["outline_px"],
            target_ratio=target_ratio,
        )
        return {"preset": preset, **spec, "audit": audit}

    catalog = []
    for name, spec in STYLE_PRESETS.items():
        audit = audit_subtitle_contrast(
            text_color=spec["text_color"],
            bg_color=spec["bg_color"],
            bg_opacity=spec["bg_opacity"],
            outline_color=spec["outline_color"],
            outline_px=spec["outline_px"],
            target_ratio=target_ratio,
        )
        catalog.append({"preset": name, "worst_frame_contrast": audit["worst_frame_contrast"], "passed": audit["passed"], **spec})
    return {"preset_count": len(catalog), "presets": catalog}


def export_vtt_cue_css(
    text_color: str = "#FFFFFF",
    bg_color: str = "#111111",
    bg_opacity: float = 0.75,
    outline_color: str = "#000000",
    outline_px: float = 0.0,
    font_size: str = "1.1em",
) -> dict[str, Any]:
    """Generate WebVTT ::cue CSS rule with accessible background and outline fallback."""
    _parse_hex(text_color)
    br, bg_g, bb = _parse_hex(bg_color)
    _parse_hex(outline_color)
    shadow = (
        f"text-shadow: 0 0 {outline_px}px {outline_color}, 0 1px 2px {outline_color};"
        if outline_px > 0.0
        else "text-shadow: 0 1px 2px rgba(0, 0, 0, 0.7);"
    )
    css = (
        "::cue {\n"
        f"  color: {text_color.upper()};\n"
        f"  background-color: rgba({br}, {bg_g}, {bb}, {bg_opacity:.2f});\n"
        f"  font-size: {font_size};\n"
        f"  {shadow}\n"
        "  padding: 0.12em 0.35em;\n"
        "  border-radius: 4px;\n"
        "}\n"
    )
    return {"css": css}


def export_ass_style_line(
    style_name: str = "Default",
    font_name: str = "Noto Sans CJK SC",
    font_size: int = 54,
    text_color: str = "#FFFFFF",
    bg_color: str = "#111111",
    bg_opacity: float = 0.75,
    outline_color: str = "#000000",
    outline_px: float = 2.0,
    margin_v: int = 48,
) -> dict[str, Any]:
    """Emit a V4+ Styles ASS Style line with properly converted &HAABBGGRR colors."""
    primary = _hex_to_ass_color(text_color, 1.0)
    outline = _hex_to_ass_color(outline_color, 1.0)
    back = _hex_to_ass_color(bg_color, bg_opacity)
    border_style = 3 if bg_opacity >= 0.35 else 1
    line = (
        f"Style: {style_name},{font_name},{int(font_size)},{primary},&H000000FF,"
        f"{outline},{back},0,0,0,0,100,100,0,0,{border_style},{outline_px:.1f},0,2,48,48,{int(margin_v)},1"
    )
    return {"style_name": style_name, "border_style": border_style, "style_line": line}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for sub-color-style."""
    args = arguments or {}
    if name == "audit_subtitle_contrast":
        return audit_subtitle_contrast(**args)
    if name == "recommend_accessible_style":
        return recommend_accessible_style(**args)
    if name == "export_vtt_cue_css":
        return export_vtt_cue_css(**args)
    if name == "export_ass_style_line":
        return export_ass_style_line(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Accessible Subtitle Styling & Contrast QA CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print TOOL_SPEC as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments.")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    arguments = json.loads(parsed.args)
    result = handle_tool_call(parsed.tool, arguments)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
