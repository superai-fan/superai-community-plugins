"""Typo Layout Preset — modular type-scale, CJK/Latin pairing, and CSS grid generator."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-typo-layout-preset"

TYPE_RATIOS: dict[str, float] = {
    "minor-second": 1.067,
    "major-second": 1.125,
    "minor-third": 1.2,
    "major-third": 1.25,
    "perfect-fourth": 1.333,
    "augmented-fourth": 1.414,
    "perfect-fifth": 1.5,
    "golden": 1.618,
}

SCALE_STEPS: tuple[tuple[str, int], ...] = (
    ("xs", -2),
    ("sm", -1),
    ("base", 0),
    ("lg", 1),
    ("xl", 2),
    ("2xl", 3),
    ("3xl", 4),
    ("4xl", 5),
    ("5xl", 6),
)

FONT_PAIRINGS: dict[str, dict[str, Any]] = {
    "ui-sans": {
        "name_zh": "界面无衬线",
        "heading": '"Inter", "SF Pro Display", "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", system-ui, sans-serif',
        "body": '"SF Pro Text", "PingFang SC", "Hiragino Sans GB", "Noto Sans CJK SC", "Microsoft YaHei", system-ui, sans-serif',
        "mono": '"JetBrains Mono", "SFMono-Regular", "Cascadia Mono", Consolas, ui-monospace, monospace',
        "note": "Clean balanced metrics for application dashboards and dense controls.",
    },
    "editorial": {
        "name_zh": "刊物编辑风",
        "heading": '"Georgia", "Source Han Serif SC", "Songti SC", "STSong", "Noto Serif CJK SC", serif',
        "body": '"SF Pro Text", "PingFang SC", "Noto Sans CJK SC", "Microsoft YaHei", system-ui, sans-serif',
        "mono": '"SFMono-Regular", Consolas, ui-monospace, monospace',
        "note": "High-contrast serif headings paired with neutral sans body for articles.",
    },
    "reading-serif": {
        "name_zh": "沉浸阅读衬线",
        "heading": '"Palatino Linotype", "Book Antiqua", "Songti SC", "Source Han Serif SC", serif',
        "body": '"Georgia", "Songti SC", "STSong", "Noto Serif CJK SC", "SimSun", serif',
        "mono": '"SFMono-Regular", Consolas, ui-monospace, monospace',
        "note": "Warm long-form book aesthetic optimized for extended reading sessions.",
    },
    "technical": {
        "name_zh": "技术文档风",
        "heading": '"Segoe UI", "PingFang SC", "Noto Sans CJK SC", "Microsoft YaHei", system-ui, sans-serif',
        "body": '"Segoe UI", "PingFang SC", "Noto Sans CJK SC", "Microsoft YaHei", system-ui, sans-serif',
        "mono": '"Cascadia Code", "JetBrains Mono", "SFMono-Regular", Consolas, ui-monospace, monospace',
        "note": "Crisp tabular numerals and distinct glyph shapes for docs and API specs.",
    },
    "mono-code": {
        "name_zh": "等宽极客风",
        "heading": '"Cascadia Mono", "SFMono-Regular", Consolas, ui-monospace, monospace',
        "body": '"SFMono-Regular", "PingFang SC", "Microsoft YaHei", Consolas, ui-monospace, monospace',
        "mono": '"JetBrains Mono", "SFMono-Regular", Consolas, ui-monospace, monospace',
        "note": "Strict monospace alignment for terminals, logs, and code-first tools.",
    },
}

SCRIPT_DEFAULTS: dict[str, dict[str, Any]] = {
    "latin": {"body_lh": 1.55, "heading_lh": 1.18, "measure_ch": 66, "letter_spacing_body": "0em"},
    "cjk": {"body_lh": 1.8, "heading_lh": 1.32, "measure_ch": 40, "letter_spacing_body": "0.02em"},
    "bilingual": {"body_lh": 1.72, "heading_lh": 1.26, "measure_ch": 54, "letter_spacing_body": "0.01em"},
}

DENSITY_LH_DELTA: dict[str, float] = {"compact": -0.1, "default": 0.0, "airy": 0.12}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "build_type_scale",
        "description": "Compute a modular typography scale (xs..5xl) with px/rem sizes, optical line-heights, and letter-spacing.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "base_px": {"type": "number", "minimum": 12, "maximum": 24, "default": 16},
                "ratio": {"type": "string", "enum": list(TYPE_RATIOS), "default": "major-third"},
                "script": {"type": "string", "enum": list(SCRIPT_DEFAULTS), "default": "bilingual"},
                "density": {"type": "string", "enum": list(DENSITY_LH_DELTA), "default": "default"},
            },
        },
    },
    {
        "name": "pair_font_stacks",
        "description": "Return curated zero-CDN system-local CJK and Latin font-stack pairings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "style": {"type": "string", "enum": ["all", *FONT_PAIRINGS], "default": "all"},
            },
        },
    },
    {
        "name": "generate_typo_css",
        "description": "Compile modular type scale, font stacks, measure rules, and spacing grid into CSS custom properties and helper classes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "base_px": {"type": "number", "minimum": 12, "maximum": 24, "default": 16},
                "ratio": {"type": "string", "enum": list(TYPE_RATIOS), "default": "major-third"},
                "style": {"type": "string", "enum": list(FONT_PAIRINGS), "default": "ui-sans"},
                "script": {"type": "string", "enum": list(SCRIPT_DEFAULTS), "default": "bilingual"},
                "density": {"type": "string", "enum": list(DENSITY_LH_DELTA), "default": "default"},
                "grid_unit_px": {"type": "integer", "enum": [4, 8], "default": 4},
                "prefix": {"type": "string", "default": "typo"},
            },
        },
    },
]


def _sanitize_prefix(prefix: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9-]", "", prefix.strip().lower()).strip("-")
    if not cleaned:
        raise ValueError("prefix must contain alphanumeric characters")
    return cleaned


def _optical_line_height(exp: int, script_cfg: dict[str, Any], lh_delta: float) -> float:
    base_lh = script_cfg["body_lh"] if exp <= 0 else script_cfg["heading_lh"]
    # Smoothly tighten line-height as headings grow larger
    taper = max(0, exp - 1) * 0.035 if exp > 0 else 0.0
    return round(max(1.05, min(2.0, base_lh + lh_delta - taper)), 2)


def _optical_tracking(exp: int, script_cfg: dict[str, Any]) -> str:
    if exp >= 4:
        return "-0.025em"
    if exp >= 2:
        return "-0.015em"
    if exp <= -1:
        return "0.015em"
    return script_cfg["letter_spacing_body"]


def build_type_scale(
    base_px: float = 16.0,
    ratio: str = "major-third",
    script: str = "bilingual",
    density: str = "default",
) -> dict[str, Any]:
    if not (12.0 <= base_px <= 24.0):
        raise ValueError("base_px must be between 12 and 24")
    if ratio not in TYPE_RATIOS:
        raise ValueError(f"Unknown ratio {ratio!r}; expected one of {list(TYPE_RATIOS)}")
    if script not in SCRIPT_DEFAULTS:
        raise ValueError(f"Unknown script {script!r}; expected one of {list(SCRIPT_DEFAULTS)}")
    if density not in DENSITY_LH_DELTA:
        raise ValueError(f"Unknown density {density!r}; expected one of {list(DENSITY_LH_DELTA)}")
    factor = TYPE_RATIOS[ratio]
    script_cfg = SCRIPT_DEFAULTS[script]
    lh_delta = DENSITY_LH_DELTA[density]
    steps: dict[str, dict[str, Any]] = {}
    for name, exp in SCALE_STEPS:
        px = round(base_px * (factor ** exp), 2)
        rem = round(px / 16.0, 4)
        steps[name] = {
            "px": px,
            "rem": rem,
            "line_height": _optical_line_height(exp, script_cfg, lh_delta),
            "letter_spacing": _optical_tracking(exp, script_cfg),
        }
    return {
        "base_px": base_px,
        "ratio_name": ratio,
        "ratio_value": factor,
        "script": script,
        "density": density,
        "measure_ch": script_cfg["measure_ch"],
        "steps": steps,
    }


def pair_font_stacks(style: str = "all") -> dict[str, Any]:
    if style == "all":
        return {"pairings": FONT_PAIRINGS}
    if style not in FONT_PAIRINGS:
        raise ValueError(f"Unknown style {style!r}; expected one of {['all', *FONT_PAIRINGS]}")
    return {"style": style, "pairing": FONT_PAIRINGS[style]}


def _build_spacing_grid(grid_unit_px: int) -> dict[str, str]:
    if grid_unit_px not in (4, 8):
        raise ValueError("grid_unit_px must be 4 or 8")
    multipliers = (0, 1, 2, 3, 4, 6, 8, 12, 16)
    return {str(m): f"{(m * grid_unit_px) / 16.0:.3f}".rstrip("0").rstrip(".") + "rem" if m > 0 else "0" for m in multipliers}


def generate_typo_css(
    base_px: float = 16.0,
    ratio: str = "major-third",
    style: str = "ui-sans",
    script: str = "bilingual",
    density: str = "default",
    grid_unit_px: int = 4,
    prefix: str = "typo",
) -> dict[str, Any]:
    if style not in FONT_PAIRINGS:
        raise ValueError(f"Unknown style {style!r}; expected one of {list(FONT_PAIRINGS)}")
    safe_prefix = _sanitize_prefix(prefix)
    scale = build_type_scale(base_px=base_px, ratio=ratio, script=script, density=density)
    fonts = FONT_PAIRINGS[style]
    spacing = _build_spacing_grid(grid_unit_px)
    lines = [":root {"]
    lines.append(f"  --{safe_prefix}-font-heading: {fonts['heading']};")
    lines.append(f"  --{safe_prefix}-font-body: {fonts['body']};")
    lines.append(f"  --{safe_prefix}-font-mono: {fonts['mono']};")
    lines.append(f"  --{safe_prefix}-measure: {scale['measure_ch']}ch;")
    for name, info in scale["steps"].items():
        lines.append(f"  --{safe_prefix}-size-{name}: {info['rem']}rem;")
        lines.append(f"  --{safe_prefix}-lh-{name}: {info['line_height']};")
        lines.append(f"  --{safe_prefix}-ls-{name}: {info['letter_spacing']};")
    for key, val in spacing.items():
        lines.append(f"  --{safe_prefix}-space-{key}: {val};")
    lines.append("}")
    lines.extend([
        "",
        ".prose {",
        f"  font-family: var(--{safe_prefix}-font-body);",
        f"  font-size: var(--{safe_prefix}-size-base);",
        f"  line-height: var(--{safe_prefix}-lh-base);",
        f"  letter-spacing: var(--{safe_prefix}-ls-base);",
        f"  max-width: var(--{safe_prefix}-measure);",
        "}",
        ".prose h1, .prose h2, .prose h3 {",
        f"  font-family: var(--{safe_prefix}-font-heading);",
        "}",
        ".prose code, .prose pre {",
        f"  font-family: var(--{safe_prefix}-font-mono);",
        "}",
    ])
    return {
        "style": style,
        "ratio": ratio,
        "script": script,
        "grid_unit_px": grid_unit_px,
        "spacing_grid": spacing,
        "scale": scale,
        "css": "\n".join(lines),
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    args = arguments if isinstance(arguments, dict) else {}
    try:
        if tool_name == "build_type_scale":
            result = build_type_scale(
                base_px=float(args.get("base_px", 16.0)),
                ratio=str(args.get("ratio", "major-third")),
                script=str(args.get("script", "bilingual")),
                density=str(args.get("density", "default")),
            )
            return {"ok": True, "result": result}
        if tool_name == "pair_font_stacks":
            result = pair_font_stacks(style=str(args.get("style", "all")))
            return {"ok": True, "result": result}
        if tool_name == "generate_typo_css":
            result = generate_typo_css(
                base_px=float(args.get("base_px", 16.0)),
                ratio=str(args.get("ratio", "major-third")),
                style=str(args.get("style", "ui-sans")),
                script=str(args.get("script", "bilingual")),
                density=str(args.get("density", "default")),
                grid_unit_px=int(args.get("grid_unit_px", 4)),
                prefix=str(args.get("prefix", "typo")),
            )
            return {"ok": True, "result": result}
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (ValueError, TypeError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Typo Layout Preset MCP CLI")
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
