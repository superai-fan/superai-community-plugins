"""Typography Scale & Font Pairing Advisor.

Clean-room pure Python 3.12 stdlib engine providing CJK + Latin font-stack
recommendations, modular typography scales, line-height/CPL readability scoring,
and CSS custom-property export.
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-font-pair-advisor"

SCALE_RATIOS: dict[str, float] = {
    "minor_second": 1.067,
    "major_second": 1.125,
    "minor_third": 1.200,
    "major_third": 1.250,
    "perfect_fourth": 1.333,
    "augmented_fourth": 1.414,
    "perfect_fifth": 1.500,
    "golden_ratio": 1.618,
}

SCALE_NAMES: dict[int, str] = {
    -2: "xs",
    -1: "sm",
    0: "base",
    1: "lg",
    2: "xl",
    3: "2xl",
    4: "3xl",
    5: "4xl",
    6: "5xl",
}

FONT_PAIRINGS: dict[str, dict[str, Any]] = {
    "modern_saas": {
        "label": "Modern SaaS / 现代 SaaS 界面",
        "heading_stack": '"Inter", "SF Pro Display", "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", "Noto Sans SC", system-ui, sans-serif',
        "body_stack": '"Inter", "SF Pro Text", "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", "Noto Sans SC", system-ui, sans-serif',
        "mono_stack": '"JetBrains Mono", "SFMono-Regular", "Cascadia Mono", Menlo, Consolas, monospace',
        "recommended_ratio": "major_third",
        "body_line_height": 1.6,
        "heading_weight": 700,
        "notes": "Balanced x-height across Latin and CJK UI labels; crisp at 13-16px.",
    },
    "editorial": {
        "label": "Editorial / 杂志与深度阅读",
        "heading_stack": '"Newsreader", Georgia, "Songti SC", "STSong", "Noto Serif SC", "Source Han Serif SC", serif',
        "body_stack": '"Source Serif 4", Georgia, "PingFang SC", "Noto Serif SC", "Microsoft YaHei", serif',
        "mono_stack": '"IBM Plex Mono", "SFMono-Regular", Menlo, Consolas, monospace',
        "recommended_ratio": "perfect_fourth",
        "body_line_height": 1.72,
        "heading_weight": 600,
        "notes": "High-contrast serif headings paired with generous line-height for long-form prose.",
    },
    "technical_docs": {
        "label": "Technical Docs / 技术文档与规范",
        "heading_stack": '"IBM Plex Sans", "SF Pro Display", "PingFang SC", "Noto Sans SC", "Microsoft YaHei", system-ui, sans-serif',
        "body_stack": '"IBM Plex Sans", "SF Pro Text", "PingFang SC", "Noto Sans SC", "Microsoft YaHei", system-ui, sans-serif',
        "mono_stack": '"JetBrains Mono", "Fira Code", "Cascadia Code", Menlo, Consolas, monospace',
        "recommended_ratio": "minor_third",
        "body_line_height": 1.65,
        "heading_weight": 600,
        "notes": "Compact hierarchy suited for multi-level headings, tables, and inline code spans.",
    },
    "minimal_mono": {
        "label": "Minimal Mono / 极客与终端美学",
        "heading_stack": '"JetBrains Mono", "IBM Plex Mono", "PingFang SC", "Noto Sans SC", monospace',
        "body_stack": '"Inter", "SF Pro Text", "PingFang SC", "Microsoft YaHei", "Noto Sans SC", system-ui, sans-serif',
        "mono_stack": '"JetBrains Mono", "SFMono-Regular", Menlo, Consolas, monospace',
        "recommended_ratio": "major_second",
        "body_line_height": 1.62,
        "heading_weight": 600,
        "notes": "Monospace display headings paired with readable sans-serif body text.",
    },
    "warm_literary": {
        "label": "Warm Literary / 温暖人文与博客",
        "heading_stack": '"Lora", "Iowan Old Style", "Kaiti SC", "Noto Serif SC", "Source Han Serif SC", serif',
        "body_stack": '"Inter", "PingFang SC", "Hiragino Sans GB", "Noto Sans SC", "Microsoft YaHei", sans-serif',
        "mono_stack": '"SFMono-Regular", Menlo, Consolas, monospace',
        "recommended_ratio": "golden_ratio",
        "body_line_height": 1.78,
        "heading_weight": 600,
        "notes": "Expressive serif titles contrasting with calm, open-leading CJK/Latin body copy.",
    },
    "high_density_ui": {
        "label": "High-Density UI / 数据看板与工具台",
        "heading_stack": '"Inter", "Segoe UI", "PingFang SC", "Microsoft YaHei", "Noto Sans SC", system-ui, sans-serif',
        "body_stack": '"Inter", "Segoe UI", "PingFang SC", "Microsoft YaHei", "Noto Sans SC", system-ui, sans-serif',
        "mono_stack": '"Tabular Mono", "Cascadia Mono", Menlo, Consolas, monospace',
        "recommended_ratio": "minor_second",
        "body_line_height": 1.48,
        "heading_weight": 600,
        "notes": "Tight scale prevents dashboard wrapping; enable font-variant-numeric: tabular-nums.",
    },
}

# Approximate average glyph advance width as a fraction of font-size (em).
SCRIPT_PROFILES: dict[str, dict[str, float]] = {
    "latin": {"avg_char_em": 0.50, "cpl_min": 45.0, "cpl_max": 75.0, "lh_min": 1.40, "lh_max": 1.75},
    "cjk": {"avg_char_em": 1.00, "cpl_min": 25.0, "cpl_max": 42.0, "lh_min": 1.60, "lh_max": 1.95},
    "mixed": {"avg_char_em": 0.72, "cpl_min": 35.0, "cpl_max": 60.0, "lh_min": 1.55, "lh_max": 1.85},
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "recommend_pairing",
        "description": "Recommend curated CJK + Latin font stacks, ratio, and line-height for a visual tone.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tone": {"type": "string", "enum": list(FONT_PAIRINGS.keys())},
            },
        },
    },
    {
        "name": "generate_type_scale",
        "description": "Generate a modular typography scale with px, rem, line-height, letter-spacing, and optional fluid clamp().",
        "inputSchema": {
            "type": "object",
            "properties": {
                "base_px": {"type": "number", "description": "Base body font size in px (default 16)."},
                "ratio": {"type": "string", "description": "Named ratio (e.g. minor_third, perfect_fourth, golden_ratio) or numeric string."},
                "steps_down": {"type": "integer", "description": "Steps below base (default 2)."},
                "steps_up": {"type": "integer", "description": "Steps above base (default 5)."},
                "fluid": {"type": "boolean", "description": "Include responsive CSS clamp(...) expressions."},
            },
        },
    },
    {
        "name": "score_readability",
        "description": "Score line-height and measure (characters per line) readability for Latin, CJK, or mixed bilingual prose.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "font_size_px": {"type": "number", "description": "Body font size in px."},
                "line_height": {"type": "number", "description": "Unitless line-height multiplier."},
                "container_width_px": {"type": "number", "description": "Prose container width in px."},
                "script": {"type": "string", "enum": list(SCRIPT_PROFILES.keys())},
            },
            "required": ["font_size_px", "line_height", "container_width_px"],
        },
    },
    {
        "name": "export_typography_css",
        "description": "Emit a complete :root CSS variable stylesheet combining a font pairing and modular scale.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tone": {"type": "string", "enum": list(FONT_PAIRINGS.keys())},
                "base_px": {"type": "number"},
                "ratio": {"type": "string"},
                "fluid": {"type": "boolean"},
                "prefix": {"type": "string", "description": "CSS variable prefix (default 'type')."},
            },
        },
    },
]


def _resolve_ratio(ratio: str | float | None) -> tuple[float, str]:
    if ratio is None:
        return SCALE_RATIOS["major_third"], "major_third"
    if isinstance(ratio, (int, float)):
        val = float(ratio)
        if not (1.02 <= val <= 2.2):
            raise ValueError("Numeric ratio must be between 1.02 and 2.2.")
        return val, "custom"
    cleaned = str(ratio).strip().lower()
    if cleaned in SCALE_RATIOS:
        return SCALE_RATIOS[cleaned], cleaned
    try:
        val = float(cleaned)
    except ValueError as exc:
        raise ValueError(f"Unknown scale ratio: {ratio!r}. Choose from {list(SCALE_RATIOS)} or a number.") from exc
    if not (1.02 <= val <= 2.2):
        raise ValueError("Numeric ratio must be between 1.02 and 2.2.")
    return val, "custom"


def _suggested_line_height(step: int) -> float:
    if step <= -1:
        return 1.45
    if step == 0:
        return 1.62
    if step == 1:
        return 1.48
    if step == 2:
        return 1.35
    if step == 3:
        return 1.25
    return 1.15


def _suggested_tracking_em(step: int) -> float:
    if step <= -1:
        return 0.01
    if step == 0:
        return 0.0
    if step <= 2:
        return -0.01
    if step <= 4:
        return -0.02
    return -0.03


def _build_clamp(px_value: float, step: int, root_px: float = 16.0) -> str:
    min_scale = 0.94 if step <= 0 else (0.86 if step <= 2 else 0.78)
    min_rem = max(0.75, (px_value * min_scale) / root_px)
    max_rem = px_value / root_px
    slope_vw = 1.2 + max(0, step) * 0.45
    intercept_rem = max(0.25, max_rem - (slope_vw * 12.0) / root_px)
    return f"clamp({min_rem:.3f}rem, {intercept_rem:.3f}rem + {slope_vw:.2f}vw, {max_rem:.3f}rem)"


def recommend_pairing(tone: str = "modern_saas") -> dict[str, Any]:
    """Return curated CJK + Latin font-stack pairing metadata for a visual tone."""
    key = tone.strip().lower()
    if key not in FONT_PAIRINGS:
        raise ValueError(f"Unknown tone: {tone!r}. Choose from {list(FONT_PAIRINGS)}.")
    return {
        "tone": key,
        "available_tones": list(FONT_PAIRINGS.keys()),
        "pairing": FONT_PAIRINGS[key],
    }


def generate_type_scale(
    base_px: float = 16.0,
    ratio: str | float | None = "major_third",
    steps_down: int = 2,
    steps_up: int = 5,
    fluid: bool = True,
) -> dict[str, Any]:
    """Generate a modular typography scale anchored at base_px."""
    if not (10.0 <= base_px <= 32.0):
        raise ValueError("base_px must be between 10.0 and 32.0.")
    if not (0 <= steps_down <= 4 and 1 <= steps_up <= 8):
        raise ValueError("steps_down must be in [0, 4] and steps_up in [1, 8].")
    ratio_val, ratio_name = _resolve_ratio(ratio)

    steps: list[dict[str, Any]] = []
    for step in range(-steps_down, steps_up + 1):
        size_px = base_px * (ratio_val ** step)
        size_rem = size_px / 16.0
        token = SCALE_NAMES.get(step, f"step_{step}" if step > 0 else f"sub_{abs(step)}")
        entry: dict[str, Any] = {
            "step": step,
            "token": token,
            "px": round(size_px, 2),
            "rem": round(size_rem, 4),
            "line_height": _suggested_line_height(step),
            "letter_spacing_em": _suggested_tracking_em(step),
        }
        if fluid:
            entry["clamp"] = _build_clamp(size_px, step)
        steps.append(entry)

    return {
        "base_px": base_px,
        "ratio_name": ratio_name,
        "ratio": ratio_val,
        "fluid": fluid,
        "step_count": len(steps),
        "steps": steps,
    }


def score_readability(
    font_size_px: float,
    line_height: float,
    container_width_px: float,
    script: str = "mixed",
) -> dict[str, Any]:
    """Score reading comfort from font size, line-height, and line measure (CPL)."""
    if font_size_px <= 6.0 or font_size_px > 96.0:
        raise ValueError("font_size_px must be in (6, 96].")
    if line_height < 0.9 or line_height > 3.0:
        raise ValueError("line_height must be in [0.9, 3.0].")
    if container_width_px < 120.0 or container_width_px > 2400.0:
        raise ValueError("container_width_px must be in [120, 2400].")
    script_key = script.strip().lower()
    if script_key not in SCRIPT_PROFILES:
        raise ValueError(f"Unknown script: {script!r}. Choose from {list(SCRIPT_PROFILES)}.")

    prof = SCRIPT_PROFILES[script_key]
    estimated_cpl = container_width_px / (font_size_px * prof["avg_char_em"])
    hints: list[str] = []
    score = 100

    if estimated_cpl < prof["cpl_min"]:
        delta = prof["cpl_min"] - estimated_cpl
        score -= min(35, int(round(delta * 1.4)))
        hints.append(
            f"Measure is narrow (~{estimated_cpl:.1f} chars/line). Widen container toward "
            f"{round(prof['cpl_min'] * font_size_px * prof['avg_char_em'])}px or reduce font size."
        )
    elif estimated_cpl > prof["cpl_max"]:
        delta = estimated_cpl - prof["cpl_max"]
        score -= min(40, int(round(delta * 1.2)))
        hints.append(
            f"Measure is wide (~{estimated_cpl:.1f} chars/line). Cap max-width around "
            f"{round(prof['cpl_max'] * font_size_px * prof['avg_char_em'])}px for smoother eye return."
        )

    if line_height < prof["lh_min"]:
        deficit = prof["lh_min"] - line_height
        score -= min(35, int(round(deficit * 80.0)))
        hints.append(f"Line-height {line_height:.2f} is tight for {script_key}; raise toward {prof['lh_min']:.2f}-{prof['lh_max']:.2f}.")
    elif line_height > prof["lh_max"]:
        excess = line_height - prof["lh_max"]
        score -= min(25, int(round(excess * 55.0)))
        hints.append(f"Line-height {line_height:.2f} is loose for {script_key}; tighten toward {prof['lh_min']:.2f}-{prof['lh_max']:.2f}.")

    if font_size_px < 13.0:
        score -= 15
        hints.append("Body font size below 13px hurts long-form comfort, especially for dense CJK glyphs.")

    final_score = max(0, score)
    grade = "A" if final_score >= 90 else ("B" if final_score >= 75 else ("C" if final_score >= 60 else "D"))
    return {
        "script": script_key,
        "estimated_cpl": round(estimated_cpl, 1),
        "target_cpl_range": [prof["cpl_min"], prof["cpl_max"]],
        "target_line_height_range": [prof["lh_min"], prof["lh_max"]],
        "score": final_score,
        "grade": grade,
        "hints": hints,
    }


def export_typography_css(
    tone: str = "modern_saas",
    base_px: float = 16.0,
    ratio: str | float | None = None,
    fluid: bool = True,
    prefix: str = "type",
) -> dict[str, Any]:
    """Emit :root CSS custom properties combining font pairing and modular scale."""
    rec = recommend_pairing(tone)
    pairing = rec["pairing"]
    chosen_ratio = ratio if ratio is not None else pairing["recommended_ratio"]
    scale = generate_type_scale(base_px=base_px, ratio=chosen_ratio, fluid=fluid)
    clean_prefix = prefix.strip().strip("-") or "type"

    lines = [
        ":root {",
        f"  --{clean_prefix}-font-heading: {pairing['heading_stack']};",
        f"  --{clean_prefix}-font-body: {pairing['body_stack']};",
        f"  --{clean_prefix}-font-mono: {pairing['mono_stack']};",
        f"  --{clean_prefix}-leading-body: {pairing['body_line_height']};",
        f"  --{clean_prefix}-weight-heading: {pairing['heading_weight']};",
    ]
    for item in scale["steps"]:
        expr = item["clamp"] if fluid else f"{item['rem']}rem"
        lines.append(f"  --{clean_prefix}-size-{item['token']}: {expr};")
        lines.append(f"  --{clean_prefix}-lh-{item['token']}: {item['line_height']};")
        lines.append(f"  --{clean_prefix}-track-{item['token']}: {item['letter_spacing_em']}em;")
    lines.extend([
        "}",
        "",
        "body {",
        f"  font-family: var(--{clean_prefix}-font-body);",
        f"  font-size: var(--{clean_prefix}-size-base);",
        f"  line-height: var(--{clean_prefix}-leading-body);",
        "}",
        "",
        "h1, h2, h3, h4 {",
        f"  font-family: var(--{clean_prefix}-font-heading);",
        f"  font-weight: var(--{clean_prefix}-weight-heading);",
        "  text-wrap: balance;",
        "}",
        "",
        "code, pre {",
        f"  font-family: var(--{clean_prefix}-font-mono);",
        "}",
    ])
    return {
        "tone": rec["tone"],
        "ratio_name": scale["ratio_name"],
        "ratio": scale["ratio"],
        "step_count": scale["step_count"],
        "css": "\n".join(lines),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocation by name."""
    args = arguments or {}
    try:
        if name == "recommend_pairing":
            data = recommend_pairing(tone=args.get("tone", "modern_saas"))
        elif name == "generate_type_scale":
            data = generate_type_scale(
                base_px=float(args.get("base_px", 16.0)),
                ratio=args.get("ratio", "major_third"),
                steps_down=int(args.get("steps_down", 2)),
                steps_up=int(args.get("steps_up", 5)),
                fluid=bool(args.get("fluid", True)),
            )
        elif name == "score_readability":
            data = score_readability(
                font_size_px=float(args["font_size_px"]),
                line_height=float(args["line_height"]),
                container_width_px=float(args["container_width_px"]),
                script=args.get("script", "mixed"),
            )
        elif name == "export_typography_css":
            data = export_typography_css(
                tone=args.get("tone", "modern_saas"),
                base_px=float(args.get("base_px", 16.0)),
                ratio=args.get("ratio"),
                fluid=bool(args.get("fluid", True)),
                prefix=args.get("prefix", "type"),
            )
        else:
            return {"ok": False, "plugin": PLUGIN_ID, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin": PLUGIN_ID, "tool": name, "result": data}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Typography Scale & Font Pairing Advisor CLI")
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
