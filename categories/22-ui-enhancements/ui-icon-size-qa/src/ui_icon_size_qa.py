"""Icon-to-Text Optical Alignment & Size QA (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-ui-icon-size-qa"

STANDARD_ICON_SIZES = [12, 14, 16, 18, 20, 24, 28, 32, 40, 48]

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_icon_text_pairs",
        "description": (
            "Audit icon-to-text pairs for optical size ratio, vertical alignment against "
            "line-height, SVG scaling sharpness, stroke weight, and cramped gap spacing."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "pairs": {
                    "type": "array",
                    "description": "List of icon-text pair specs.",
                    "items": {"type": "object"},
                },
            },
            "required": ["pairs"],
        },
    },
    {
        "name": "recommend_optical_icon_size",
        "description": (
            "Recommend a grid-snapped optical icon size, gap, stroke width, and vertical "
            "alignment CSS for a given font size and line height."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "font_px": {"type": "number", "description": "Text font size in px."},
                "line_height_px": {"type": "number", "description": "Optional text line height in px."},
                "style": {
                    "type": "string",
                    "enum": ["outline", "solid"],
                    "description": "Icon style (default outline).",
                },
            },
            "required": ["font_px"],
        },
    },
    {
        "name": "check_svg_scaling_ratio",
        "description": (
            "Check SVG viewBox dimensions against rendered width/height for aspect-ratio "
            "distortion, upscaling blur, and fractional sub-pixel scaling."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "viewbox_w": {"type": "number", "description": "SVG viewBox width."},
                "viewbox_h": {"type": "number", "description": "SVG viewBox height."},
                "render_w": {"type": "number", "description": "Rendered width in px."},
                "render_h": {"type": "number", "description": "Rendered height in px."},
            },
            "required": ["viewbox_w", "viewbox_h", "render_w", "render_h"],
        },
    },
    {
        "name": "export_icon_alignment_css",
        "description": (
            "Generate reusable CSS utility classes for consistent inline-flex icon-to-text "
            "optical alignment and crisp SVG sizing."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "sizes": {
                    "type": "array",
                    "description": "Icon sizes in px to emit utility classes for.",
                    "items": {"type": "integer"},
                },
            },
        },
    },
]


def _snap_icon_size(target_px: float) -> int:
    return min(STANDARD_ICON_SIZES, key=lambda s: abs(s - target_px))


def recommend_optical_icon_size(
    font_px: float,
    line_height_px: float | None = None,
    style: str = "outline",
) -> dict[str, Any]:
    """Recommend optical icon size, gap, and stroke width for a text style."""
    if font_px <= 0:
        raise ValueError("font_px must be positive.")
    lh = float(line_height_px) if line_height_px is not None else round(font_px * 1.4, 2)
    # Outline icons appear slightly lighter so ~1.15x font size balances weight; solid ~1.05x
    factor = 1.15 if style == "outline" else 1.05
    raw_target = min(lh, font_px * factor)
    icon_px = _snap_icon_size(raw_target)
    gap_px = max(4, int(round((font_px * 0.45) / 2.0) * 2))
    stroke_px = 1.5 if icon_px <= 16 else (1.75 if icon_px <= 20 else 2.0)
    vertical_offset_px = round((lh - icon_px) / 2.0, 2)
    return {
        "plugin_id": PLUGIN_ID,
        "font_px": float(font_px),
        "line_height_px": lh,
        "style": style,
        "recommended_icon_px": icon_px,
        "recommended_gap_px": gap_px,
        "recommended_stroke_px": stroke_px,
        "vertical_offset_px": vertical_offset_px,
        "css": (
            f"display: inline-flex; align-items: center; gap: {gap_px}px; "
            f"font-size: {font_px:g}px; line-height: {lh:g}px;"
        ),
    }


def check_svg_scaling_ratio(
    viewbox_w: float,
    viewbox_h: float,
    render_w: float,
    render_h: float,
) -> dict[str, Any]:
    """Check SVG viewBox vs rendered box for distortion and fractional scaling."""
    if min(viewbox_w, viewbox_h, render_w, render_h) <= 0:
        raise ValueError("All SVG dimensions must be positive.")
    scale_x = render_w / viewbox_w
    scale_y = render_h / viewbox_h
    ar_vb = viewbox_w / viewbox_h
    ar_rn = render_w / render_h
    distortion = abs(ar_vb - ar_rn) / ar_vb

    issues: list[str] = []
    if distortion > 0.02:
        issues.append(f"Aspect-ratio distortion ({round(distortion * 100, 1)}%): viewBox {viewbox_w:g}x{viewbox_h:g} vs render {render_w:g}x{render_h:g}.")
    if max(scale_x, scale_y) > 2.0:
        issues.append(f"Heavy upscaling ({round(max(scale_x, scale_y), 2)}x) may look chunky or soft.")
    is_clean_scale = (
        abs(scale_x - round(scale_x)) < 0.01
        or abs(scale_x - 0.5) < 0.01
        or abs(scale_x - 0.75) < 0.01
        or abs(scale_x - 1.5) < 0.01
        or abs((viewbox_w * scale_x) - round(viewbox_w * scale_x)) < 0.01
    )
    fractional = not (abs(scale_x * 4 - round(scale_x * 4)) < 0.02)
    if fractional and distortion <= 0.02:
        issues.append(f"Fractional scale factor ({round(scale_x, 3)}x) can cause anti-aliasing softness on 1px strokes.")
    return {
        "plugin_id": PLUGIN_ID,
        "scale_x": round(scale_x, 4),
        "scale_y": round(scale_y, 4),
        "aspect_distortion_pct": round(distortion * 100.0, 2),
        "clean_pixel_grid": is_clean_scale and not fractional and distortion <= 0.02,
        "issues": issues,
        "passed": distortion <= 0.02 and max(scale_x, scale_y) <= 2.0,
    }


def audit_icon_text_pairs(pairs: list[dict[str, Any]]) -> dict[str, Any]:
    """Audit declarative icon-to-text pairs for alignment and sizing defects."""
    if not isinstance(pairs, list):
        raise ValueError("pairs must be a list.")

    findings: list[dict[str, Any]] = []
    all_issues: list[dict[str, Any]] = []

    for idx, pair in enumerate(pairs):
        if not isinstance(pair, dict):
            raise ValueError(f"pairs[{idx}] must be an object.")
        name = str(pair.get("name") or f"pair-{idx + 1}")
        font_px = float(pair.get("font_px", 14))
        lh_px = float(pair.get("line_height_px", round(font_px * 1.4, 2)))
        icon_px = float(pair.get("icon_px", 16))
        grid_px = float(pair.get("grid_px", 2))
        gap_px = pair.get("gap_px")
        stroke_px = pair.get("stroke_px")
        vb_px = pair.get("viewbox_px")
        align_mode = str(pair.get("align") or "flex-center").strip().lower()

        pair_issues: list[dict[str, Any]] = []
        ratio = icon_px / font_px if font_px > 0 else 0.0

        if ratio < 0.85:
            pair_issues.append({
                "pair": name, "rule": "icon-too-small", "severity": "warning",
                "message": f"Icon ({icon_px:g}px) is <0.85x font size ({font_px:g}px).",
                "fix": f"Increase icon size to {_snap_icon_size(font_px * 1.1)}px.",
            })
        elif ratio > 1.65:
            pair_issues.append({
                "pair": name, "rule": "icon-too-large", "severity": "warning",
                "message": f"Icon ({icon_px:g}px) exceeds 1.65x font size ({font_px:g}px).",
                "fix": f"Reduce icon size toward {_snap_icon_size(font_px * 1.15)}px or use a stacked layout.",
            })
        if icon_px > lh_px + 2:
            pair_issues.append({
                "pair": name, "rule": "icon-exceeds-line-height", "severity": "error",
                "message": f"Icon ({icon_px:g}px) is taller than line-height ({lh_px:g}px), causing vertical row jump.",
                "fix": f"Set line-height >= {icon_px:g}px or shrink icon to <= {lh_px:g}px.",
            })
        if grid_px > 0 and (icon_px % grid_px) != 0:
            pair_issues.append({
                "pair": name, "rule": "icon-off-grid", "severity": "warning",
                "message": f"Icon size {icon_px:g}px is not aligned to the {grid_px:g}px grid.",
                "fix": f"Snap icon size to {_snap_icon_size(icon_px)}px.",
            })
        if gap_px is not None:
            gap_v = float(gap_px)
            if gap_v < 4:
                pair_issues.append({
                    "pair": name, "rule": "gap-too-cramped", "severity": "warning",
                    "message": f"Gap {gap_v:g}px between icon and text is cramped (<4px).",
                    "fix": "Use at least 4px–8px gap for scannability.",
                })
            elif gap_v > font_px:
                pair_issues.append({
                    "pair": name, "rule": "gap-too-wide", "severity": "warning",
                    "message": f"Gap {gap_v:g}px exceeds font size ({font_px:g}px), loosening visual grouping.",
                    "fix": f"Tighten gap to {max(4, int(round(font_px * 0.45 / 2) * 2))}px.",
                })
        if stroke_px is not None and vb_px is not None and float(vb_px) > 0:
            rendered_stroke = float(stroke_px) * (icon_px / float(vb_px))
            if rendered_stroke > 2.2:
                pair_issues.append({
                    "pair": name, "rule": "stroke-too-heavy", "severity": "warning",
                    "message": f"Effective rendered stroke ({round(rendered_stroke, 2)}px) looks heavy.",
                    "fix": "Use stroke-width 1.5 or vector-effect='non-scaling-stroke'.",
                })
            elif rendered_stroke < 0.9:
                pair_issues.append({
                    "pair": name, "rule": "stroke-too-thin", "severity": "warning",
                    "message": f"Effective rendered stroke ({round(rendered_stroke, 2)}px) drops below 0.9px and blurs.",
                    "fix": "Increase source stroke-width or render icon larger.",
                })
        if align_mode in {"baseline", "top", "bottom"}:
            pair_issues.append({
                "pair": name, "rule": "vertical-align-baseline-drift", "severity": "warning",
                "message": f"align='{align_mode}' often misaligns icons relative to cap-height.",
                "fix": "Use display: inline-flex; align-items: center; or vertical-align: -0.125em.",
            })

        all_issues.extend(pair_issues)
        findings.append({
            "name": name,
            "icon_to_font_ratio": round(ratio, 2),
            "issue_count": len(pair_issues),
            "passed": not any(i["severity"] == "error" for i in pair_issues),
        })

    errors = sum(1 for i in all_issues if i["severity"] == "error")
    warnings = sum(1 for i in all_issues if i["severity"] == "warning")
    return {
        "plugin_id": PLUGIN_ID,
        "summary": {
            "pairs_audited": len(pairs),
            "errors": errors,
            "warnings": warnings,
            "passed": errors == 0,
        },
        "findings": findings,
        "issues": all_issues,
    }


def export_icon_alignment_css(sizes: list[int] | None = None) -> dict[str, Any]:
    """Emit reusable CSS classes for inline-flex icon alignment."""
    clean_sizes = sorted({int(s) for s in (sizes or [14, 16, 18, 20, 24]) if 8 <= int(s) <= 96})
    if not clean_sizes:
        clean_sizes = [14, 16, 20, 24]
    lines = [
        ".icon-inline { display: inline-flex; align-items: center; gap: 0.45em; vertical-align: middle; }",
        ".icon-inline > svg { flex: 0 0 auto; display: block; }",
    ]
    for sz in clean_sizes:
        lines.append(f".icon-{sz} {{ width: {sz}px; height: {sz}px; }}")
    return {
        "plugin_id": PLUGIN_ID,
        "sizes": clean_sizes,
        "css": "\n".join(lines),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "audit_icon_text_pairs":
        return audit_icon_text_pairs(args.get("pairs", []))
    if name == "recommend_optical_icon_size":
        return recommend_optical_icon_size(
            font_px=float(args.get("font_px", 14)),
            line_height_px=float(args["line_height_px"]) if args.get("line_height_px") is not None else None,
            style=str(args.get("style", "outline")),
        )
    if name == "check_svg_scaling_ratio":
        return check_svg_scaling_ratio(
            viewbox_w=float(args.get("viewbox_w", 24)),
            viewbox_h=float(args.get("viewbox_h", 24)),
            render_w=float(args.get("render_w", 24)),
            render_h=float(args.get("render_h", 24)),
        )
    if name == "export_icon_alignment_css":
        return export_icon_alignment_css(args.get("sizes"))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool/--args."""
    parser = argparse.ArgumentParser(description="Icon-to-Text Optical Alignment & Size QA CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP TOOL_SPEC as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if parsed.tool:
        payload = json.loads(parsed.args)
        print(json.dumps(handle_tool_call(parsed.tool, payload), ensure_ascii=False, indent=2))
        return 0

    parser.print_help(sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
