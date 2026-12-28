"""Responsive Layout Overflow & Reflow QA plugin (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-grid-breakpoint-qa"

DEFAULT_BREAKPOINTS = [320, 375, 480, 640, 768, 1024, 1280, 1440, 1920]
WCAG_REFLOW_WIDTH = 320
TWO_DIMENSIONAL_ROLES = {"table", "grid", "code", "canvas", "map", "chart", "diagram", "toolbar"}
REM_BASE_PX = 16.0

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_reflow_320",
        "description": (
            "Audit declarative component width specs for WCAG 1.4.10 320px reflow compliance "
            "and detect horizontal-scroll overflow traps."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "components": {
                    "type": "array",
                    "description": "List of component width specification objects.",
                    "items": {"type": "object"},
                },
                "base_font_px": {
                    "type": "number",
                    "description": "Root font size in px used to convert rem/em values (default 16).",
                },
                "target_width": {
                    "type": "integer",
                    "description": "Reflow viewport width in px (default 320).",
                },
            },
            "required": ["components"],
        },
    },
    {
        "name": "check_breakpoint_matrix",
        "description": (
            "Evaluate component width specs across viewports from 320px to 1920px and build a "
            "breakpoint overflow risk matrix."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "components": {
                    "type": "array",
                    "description": "List of component width specification objects.",
                    "items": {"type": "object"},
                },
                "breakpoints": {
                    "type": "array",
                    "description": "Optional sorted viewport widths in px (default 320..1920).",
                    "items": {"type": "integer"},
                },
                "base_font_px": {
                    "type": "number",
                    "description": "Root font size in px (default 16).",
                },
            },
            "required": ["components"],
        },
    },
    {
        "name": "scan_css_overflow_risks",
        "description": (
            "Scan CSS rules for fixed pixel widths/min-widths, 100vw scrollbar overflow, "
            "white-space nowrap hazards, flex min-width gaps, and wide grid tracks."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "css": {
                    "type": "string",
                    "description": "CSS stylesheet text to inspect.",
                },
                "target_width": {
                    "type": "integer",
                    "description": "Target mobile viewport width in px (default 320).",
                },
                "base_font_px": {
                    "type": "number",
                    "description": "Root font size in px (default 16).",
                },
            },
            "required": ["css"],
        },
    },
    {
        "name": "render_breakpoint_report_svg",
        "description": (
            "Render a self-contained zero-CDN inline SVG chart comparing component required "
            "widths against viewport breakpoints and the 320px WCAG 1.4.10 reflow line."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "components": {
                    "type": "array",
                    "description": "List of component width specification objects.",
                    "items": {"type": "object"},
                },
                "breakpoints": {
                    "type": "array",
                    "description": "Optional viewport widths in px.",
                    "items": {"type": "integer"},
                },
                "base_font_px": {
                    "type": "number",
                    "description": "Root font size in px (default 16).",
                },
                "title": {
                    "type": "string",
                    "description": "Optional chart title.",
                },
            },
            "required": ["components"],
        },
    },
]


def _parse_length_to_px(raw: Any, base_font_px: float, viewport_px: float) -> float | None:
    """Convert numeric or CSS length string (px/rem/em/vw/%) to pixels."""
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, (int, float)):
        val = float(raw)
        return val if val >= 0 else None
    text = str(raw).strip().lower()
    if not text or text in {"auto", "none", "initial", "inherit", "unset", "fit-content"}:
        return None
    match = re.fullmatch(r"([+-]?\d+(?:\.\d+)?)\s*(px|rem|em|vw|%)?", text)
    if not match:
        return None
    number = float(match.group(1))
    unit = match.group(2) or "px"
    if number < 0:
        return None
    if unit == "px":
        return number
    if unit in {"rem", "em"}:
        return number * base_font_px
    if unit in {"vw", "%"}:
        return (number / 100.0) * viewport_px
    return None


def _normalize_component(comp: dict[str, Any], index: int) -> dict[str, Any]:
    """Validate and normalize a declarative component layout spec."""
    if not isinstance(comp, dict):
        raise ValueError(f"Component at index {index} must be an object.")
    name = str(comp.get("name") or f"component-{index + 1}").strip()
    role = str(comp.get("role") or "container").strip().lower()
    allow_2d = bool(comp.get("allow_2d_scroll", False)) or (role in TWO_DIMENSIONAL_ROLES)
    overflow_x = str(comp.get("overflow_x") or "visible").strip().lower()
    overrides = comp.get("breakpoints") if isinstance(comp.get("breakpoints"), dict) else {}
    return {
        "name": name,
        "role": role,
        "width": comp.get("width"),
        "min_width": comp.get("min_width"),
        "max_width": comp.get("max_width"),
        "padding_x": comp.get("padding_x", 0),
        "border_x": comp.get("border_x", 0),
        "box_sizing": str(comp.get("box_sizing") or "border-box").strip().lower(),
        "columns": int(comp.get("columns", 1) or 1),
        "min_col_width": comp.get("min_col_width"),
        "gap": comp.get("gap", 0),
        "overflow_x": overflow_x,
        "allow_2d_scroll": allow_2d,
        "breakpoints": overrides,
    }


def _resolve_override(norm: dict[str, Any], viewport_px: int) -> dict[str, Any]:
    """Apply the largest matching mobile-first breakpoint override <= viewport_px."""
    merged = dict(norm)
    best_bp = -1
    for bp_key, patch in norm["breakpoints"].items():
        try:
            bp_num = int(str(bp_key).strip().lower().replace("px", ""))
        except ValueError:
            continue
        if bp_num <= viewport_px and bp_num >= best_bp and isinstance(patch, dict):
            best_bp = bp_num
            for field in ("width", "min_width", "max_width", "padding_x", "border_x", "columns", "min_col_width", "gap", "overflow_x", "box_sizing"):
                if field in patch:
                    merged[field] = patch[field]
    return merged


def _compute_required_width(spec: dict[str, Any], viewport_px: int, base_font_px: float) -> dict[str, float]:
    """Compute required outer width, box overhead, and column floor for a viewport."""
    pad_x = _parse_length_to_px(spec.get("padding_x"), base_font_px, float(viewport_px)) or 0.0
    border_x = _parse_length_to_px(spec.get("border_x"), base_font_px, float(viewport_px)) or 0.0
    gap = _parse_length_to_px(spec.get("gap"), base_font_px, float(viewport_px)) or 0.0
    extra_box = (2.0 * pad_x + 2.0 * border_x) if spec.get("box_sizing") == "content-box" else 0.0

    min_w = _parse_length_to_px(spec.get("min_width"), base_font_px, float(viewport_px)) or 0.0
    fixed_w = _parse_length_to_px(spec.get("width"), base_font_px, float(viewport_px)) or 0.0
    max_w = _parse_length_to_px(spec.get("max_width"), base_font_px, float(viewport_px))

    columns = max(1, int(spec.get("columns", 1) or 1))
    min_col = _parse_length_to_px(spec.get("min_col_width"), base_font_px, float(viewport_px)) or 0.0
    grid_floor = 0.0
    if columns > 1 and min_col > 0:
        grid_floor = columns * min_col + (columns - 1) * gap

    content_floor = max(min_w, fixed_w, grid_floor)
    outer_required = content_floor + extra_box
    if max_w is not None and max_w > 0 and fixed_w == 0 and min_w == 0 and grid_floor == 0:
        outer_required = min(outer_required, max_w)

    inner_available = max(0.0, float(viewport_px) - (2.0 * pad_x + 2.0 * border_x))
    overflow_px = max(0.0, round(outer_required - float(viewport_px), 2))
    return {
        "outer_required_px": round(outer_required, 2),
        "content_floor_px": round(content_floor, 2),
        "grid_floor_px": round(grid_floor, 2),
        "box_overhead_px": round(2.0 * pad_x + 2.0 * border_x, 2),
        "inner_available_px": round(inner_available, 2),
        "overflow_px": overflow_px,
    }


def _classify_severity(overflow_px: float, allow_2d: bool, overflow_x: str) -> str:
    """Classify overflow risk severity at a given viewport."""
    if overflow_px <= 0.0:
        return "pass"
    if allow_2d and overflow_x in {"auto", "scroll"}:
        return "exempt"
    if overflow_px >= 120.0:
        return "critical"
    if overflow_px >= 24.0:
        return "high"
    return "medium"


def audit_reflow_320(
    components: list[dict[str, Any]],
    base_font_px: float = REM_BASE_PX,
    target_width: int = WCAG_REFLOW_WIDTH,
) -> dict[str, Any]:
    """Audit component layout specs for WCAG 1.4.10 reflow compliance at 320px."""
    if not isinstance(components, list):
        raise ValueError("components must be a list.")
    if base_font_px <= 0:
        raise ValueError("base_font_px must be positive.")
    if target_width < 200 or target_width > 4096:
        raise ValueError("target_width must be between 200 and 4096.")

    findings: list[dict[str, Any]] = []
    passed = 0
    exempted = 0
    failed = 0

    for idx, raw_comp in enumerate(components):
        norm = _normalize_component(raw_comp, idx)
        effective = _resolve_override(norm, target_width)
        metrics = _compute_required_width(effective, target_width, float(base_font_px))
        severity = _classify_severity(metrics["overflow_px"], norm["allow_2d_scroll"], effective["overflow_x"])
        reasons: list[str] = []
        recommendations: list[str] = []

        if metrics["overflow_px"] > 0:
            if effective.get("width") and (_parse_length_to_px(effective["width"], float(base_font_px), float(target_width)) or 0) > target_width:
                reasons.append(f"fixed width ({effective['width']}) exceeds {target_width}px")
                recommendations.append("Replace fixed width with width: 100% and max-width.")
            if effective.get("min_width") and (_parse_length_to_px(effective["min_width"], float(base_font_px), float(target_width)) or 0) > target_width:
                reasons.append(f"min-width ({effective['min_width']}) exceeds {target_width}px")
                recommendations.append(f"Lower min-width below {target_width}px or wrap in a media query.")
            if metrics["grid_floor_px"] > target_width:
                reasons.append(f"{effective['columns']} columns require {metrics['grid_floor_px']}px")
                recommendations.append("Collapse to 1 column below 640px or use repeat(auto-fit, minmax(min(100%, 240px), 1fr)).")
            if effective.get("box_sizing") == "content-box" and metrics["box_overhead_px"] > 0:
                reasons.append(f"content-box adds {metrics['box_overhead_px']}px padding/border overhead")
                recommendations.append("Switch to box-sizing: border-box.")
            if norm["allow_2d_scroll"] and effective["overflow_x"] not in {"auto", "scroll"}:
                reasons.append("2D content role lacks overflow-x: auto/scroll wrapper")
                recommendations.append("Wrap component in a scrollable region with overflow-x: auto and accessible label.")
            if not reasons:
                reasons.append(f"combined width overflows by {metrics['overflow_px']}px")
                recommendations.append("Allow flexible wrapping or reduce horizontal padding on compact viewports.")

        if severity == "pass":
            passed += 1
        elif severity == "exempt":
            exempted += 1
            recommendations.append("Verify keyboard scrollability and focus visibility inside the 2D scroll wrapper.")
        else:
            failed += 1

        findings.append({
            "name": norm["name"],
            "role": norm["role"],
            "severity": severity,
            "wcag_1_4_10_pass": severity in {"pass", "exempt"},
            "overflow_px": metrics["overflow_px"],
            "outer_required_px": metrics["outer_required_px"],
            "inner_available_px": metrics["inner_available_px"],
            "box_overhead_px": metrics["box_overhead_px"],
            "reasons": reasons,
            "recommendations": recommendations,
        })

    total = len(components)
    compliant = passed + exempted
    score = round((compliant / total) * 100.0, 1) if total > 0 else 100.0
    return {
        "plugin_id": PLUGIN_ID,
        "wcag_criterion": "1.4.10 Reflow (Level AA)",
        "target_width_px": target_width,
        "summary": {
            "total": total,
            "passed": passed,
            "exempt": exempted,
            "failed": failed,
            "compliance_score": score,
            "overall_pass": failed == 0,
        },
        "findings": findings,
    }


def check_breakpoint_matrix(
    components: list[dict[str, Any]],
    breakpoints: list[int] | None = None,
    base_font_px: float = REM_BASE_PX,
) -> dict[str, Any]:
    """Check component overflow and effective width across multiple breakpoints."""
    if not isinstance(components, list):
        raise ValueError("components must be a list.")
    if base_font_px <= 0:
        raise ValueError("base_font_px must be positive.")

    raw_bps = breakpoints if breakpoints is not None else list(DEFAULT_BREAKPOINTS)
    if not isinstance(raw_bps, list) or not raw_bps:
        raise ValueError("breakpoints must be a non-empty list of integers.")
    clean_bps = sorted({int(bp) for bp in raw_bps if 200 <= int(bp) <= 4096})
    if not clean_bps:
        raise ValueError("No valid breakpoints in range 200..4096.")

    matrix: list[dict[str, Any]] = []
    worst_overflow = 0.0
    failing_pairs = 0
    bp_fail_counts = {str(bp): 0 for bp in clean_bps}

    for idx, raw_comp in enumerate(components):
        norm = _normalize_component(raw_comp, idx)
        cells: list[dict[str, Any]] = []
        first_safe_bp: int | None = None
        for bp in clean_bps:
            effective = _resolve_override(norm, bp)
            metrics = _compute_required_width(effective, bp, float(base_font_px))
            severity = _classify_severity(metrics["overflow_px"], norm["allow_2d_scroll"], effective["overflow_x"])
            if severity not in {"pass", "exempt"}:
                failing_pairs += 1
                bp_fail_counts[str(bp)] += 1
            elif first_safe_bp is None:
                first_safe_bp = bp
            if metrics["overflow_px"] > worst_overflow:
                worst_overflow = metrics["overflow_px"]
            cells.append({
                "breakpoint_px": bp,
                "outer_required_px": metrics["outer_required_px"],
                "inner_available_px": metrics["inner_available_px"],
                "overflow_px": metrics["overflow_px"],
                "severity": severity,
                "columns": int(effective.get("columns", 1) or 1),
            })
        matrix.append({
            "name": norm["name"],
            "role": norm["role"],
            "first_safe_breakpoint_px": first_safe_bp,
            "cells": cells,
        })

    return {
        "plugin_id": PLUGIN_ID,
        "breakpoints_px": clean_bps,
        "summary": {
            "component_count": len(components),
            "breakpoint_count": len(clean_bps),
            "failing_cells": failing_pairs,
            "worst_overflow_px": round(worst_overflow, 2),
            "failures_by_breakpoint": bp_fail_counts,
        },
        "matrix": matrix,
    }


def _strip_css_comments(css: str) -> str:
    """Remove /* ... */ block comments from CSS text while keeping newlines."""
    return re.sub(r"/\*[\s\S]*?\*/", lambda m: "\n" * m.group(0).count("\n"), css)


def _extract_css_blocks(css: str) -> list[dict[str, Any]]:
    """Extract selector/declaration blocks and approximate 1-based line numbers."""
    cleaned = _strip_css_comments(css)
    blocks: list[dict[str, Any]] = []
    depth = 0
    buf: list[str] = []
    selector = ""
    block_start_line = 1
    media_stack: list[str] = []
    line = 1

    for ch in cleaned:
        if ch == "\n":
            line += 1
        if ch == "{":
            header = "".join(buf).strip()
            buf = []
            if header.startswith("@media"):
                media_stack.append(header)
                depth += 1
                continue
            selector = header
            block_start_line = line
            depth += 1
        elif ch == "}":
            body = "".join(buf).strip()
            buf = []
            if selector:
                blocks.append({
                    "selector": " ".join(selector.split()),
                    "body": body,
                    "line": block_start_line,
                    "media": " | ".join(media_stack),
                })
                selector = ""
            elif media_stack:
                media_stack.pop()
            depth = max(0, depth - 1)
        else:
            buf.append(ch)
    return blocks


def _parse_declarations(body: str) -> dict[str, str]:
    """Parse CSS property-value pairs inside a single rule body."""
    decls: dict[str, str] = {}
    for chunk in body.split(";"):
        if ":" not in chunk:
            continue
        prop, val = chunk.split(":", 1)
        prop_clean = prop.strip().lower()
        val_clean = val.strip()
        if prop_clean and val_clean:
            decls[prop_clean] = val_clean
    return decls


def scan_css_overflow_risks(
    css: str,
    target_width: int = WCAG_REFLOW_WIDTH,
    base_font_px: float = REM_BASE_PX,
) -> dict[str, Any]:
    """Scan CSS text for fixed-width, 100vw, nowrap, flex, and grid overflow risks."""
    if not isinstance(css, str):
        raise ValueError("css must be a string.")
    if base_font_px <= 0:
        raise ValueError("base_font_px must be positive.")

    blocks = _extract_css_blocks(css)
    issues: list[dict[str, Any]] = []

    for blk in blocks:
        selector = blk["selector"]
        media = blk["media"]
        line = blk["line"]
        decls = _parse_declarations(blk["body"])
        has_min_width_media = "min-width" in media.lower()

        for prop in ("width", "min-width"):
            val = decls.get(prop)
            if not val:
                continue
            if "100vw" in val.lower().replace(" ", ""):
                issues.append({
                    "rule": "viewport-100vw-overflow",
                    "severity": "medium",
                    "selector": selector,
                    "line": line,
                    "detail": f"{prop} uses 100vw, which includes vertical scrollbar width on desktop browsers.",
                    "fix": "Use width: 100% or 100dvw inside an overflow-x: clip layout wrapper.",
                })
            px = _parse_length_to_px(val, float(base_font_px), float(target_width))
            if px is not None and px > target_width and not has_min_width_media and "vw" not in val and "%" not in val:
                issues.append({
                    "rule": "fixed-width-exceeds-320",
                    "severity": "high" if px >= target_width + 60 else "medium",
                    "selector": selector,
                    "line": line,
                    "detail": f"{prop}: {val} ({round(px, 1)}px) exceeds {target_width}px without a min-width media query.",
                    "fix": f"Use max-width: {val} with width: 100% or scope inside @media (min-width: {int(px)}px).",
                })

        if decls.get("white-space", "").lower() == "nowrap":
            has_clip = decls.get("overflow", "").lower() in {"hidden", "clip"} or decls.get("overflow-x", "").lower() in {"hidden", "clip", "auto", "scroll"}
            if not has_clip:
                issues.append({
                    "rule": "nowrap-without-clip",
                    "severity": "medium",
                    "selector": selector,
                    "line": line,
                    "detail": "white-space: nowrap without overflow clipping/scrolling can push parent wider than 320px.",
                    "fix": "Add overflow: hidden; text-overflow: ellipsis; or allow wrapping on small viewports.",
                })

        display = decls.get("display", "").lower()
        if "flex" in display and "wrap" not in decls.get("flex-wrap", "").lower():
            issues.append({
                "rule": "flex-nowrap-default",
                "severity": "low",
                "selector": selector,
                "line": line,
                "detail": "Flex container defaults to nowrap; long children may overflow unless flex-wrap or min-width: 0 is set.",
                "fix": "Add flex-wrap: wrap for compact layouts or set min-width: 0 on shrinking flex children.",
            })

        gtc = decls.get("grid-template-columns", "")
        if gtc:
            fixed_tracks = re.findall(r"(\d+(?:\.\d+)?)\s*px", gtc.lower())
            track_sum = sum(float(n) for n in fixed_tracks)
            if track_sum > target_width and not has_min_width_media:
                issues.append({
                    "rule": "grid-fixed-tracks-overflow",
                    "severity": "high",
                    "selector": selector,
                    "line": line,
                    "detail": f"grid-template-columns fixed px sum ({round(track_sum, 1)}px) exceeds {target_width}px.",
                    "fix": "Use repeat(auto-fit, minmax(min(100%, 240px), 1fr)) or single-column mobile base.",
                })
            minmax_matches = re.findall(r"minmax\(\s*(\d+(?:\.\d+)?)\s*px", gtc.lower())
            for mm in minmax_matches:
                mm_val = float(mm)
                if mm_val > target_width and not has_min_width_media:
                    issues.append({
                        "rule": "grid-minmax-exceeds-320",
                        "severity": "high",
                        "selector": selector,
                        "line": line,
                        "detail": f"grid minmax() minimum track {mm_val}px exceeds {target_width}px.",
                        "fix": "Wrap minimum value with min(100%, <size>) to avoid mobile horizontal scroll.",
                    })

    counts = {"high": 0, "medium": 0, "low": 0}
    for item in issues:
        sev = item["severity"]
        if sev in counts:
            counts[sev] += 1
    return {
        "plugin_id": PLUGIN_ID,
        "target_width_px": target_width,
        "blocks_scanned": len(blocks),
        "issue_count": len(issues),
        "counts_by_severity": counts,
        "issues": issues,
    }


def render_breakpoint_report_svg(
    components: list[dict[str, Any]],
    breakpoints: list[int] | None = None,
    base_font_px: float = REM_BASE_PX,
    title: str = "Responsive Breakpoint & 320px Reflow Diagnostic",
) -> dict[str, Any]:
    """Render a zero-CDN inline SVG comparing component widths against breakpoints."""
    audit = audit_reflow_320(components, base_font_px=base_font_px, target_width=WCAG_REFLOW_WIDTH)
    bps = sorted({int(b) for b in (breakpoints or [320, 480, 768, 1024, 1280]) if 200 <= int(b) <= 4096})
    if not bps:
        bps = [320, 480, 768, 1024, 1280]
    max_axis = float(max([bps[-1], WCAG_REFLOW_WIDTH] + [f["outer_required_px"] for f in audit["findings"]]))
    max_axis = max(max_axis, 640.0)

    chart_x = 180
    chart_w = 560
    row_h = 34
    top_y = 64
    rows = max(1, len(audit["findings"]))
    height = top_y + rows * row_h + 56
    width = chart_x + chart_w + 48

    def sx(px_val: float) -> float:
        return round(chart_x + (min(px_val, max_axis) / max_axis) * chart_w, 1)

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" role="img" aria-label="{html.escape(title)}">',
        '<rect x="0" y="0" width="100%" height="100%" fill="#ffffff" rx="8" />',
        f'<text x="20" y="34" font-family="system-ui, sans-serif" font-size="16" font-weight="700" fill="#111827">{html.escape(title)}</text>',
        f'<text x="20" y="52" font-family="system-ui, sans-serif" font-size="11" fill="#4b5563">WCAG 1.4.10 Reflow Score: {audit["summary"]["compliance_score"]}% ({audit["summary"]["passed"]} pass, {audit["summary"]["exempt"]} exempt, {audit["summary"]["failed"]} fail)</text>',
    ]

    for bp in bps:
        x_pos = sx(float(bp))
        is_320 = bp == WCAG_REFLOW_WIDTH
        stroke = "#dc2626" if is_320 else "#cbd5e1"
        dash = "4 3" if is_320 else "2 4"
        label_color = "#dc2626" if is_320 else "#64748b"
        parts.append(f'<line x1="{x_pos}" y1="{top_y - 6}" x2="{x_pos}" y2="{top_y + rows * row_h + 4}" stroke="{stroke}" stroke-width="{"2" if is_320 else "1"}" stroke-dasharray="{dash}" />')
        parts.append(f'<text x="{x_pos}" y="{top_y + rows * row_h + 22}" text-anchor="middle" font-family="system-ui, sans-serif" font-size="10" font-weight="{"700" if is_320 else "400"}" fill="{label_color}">{bp}px</text>')

    color_map = {"pass": "#16a34a", "exempt": "#2563eb", "medium": "#d97706", "high": "#ea580c", "critical": "#dc2626"}
    for idx, finding in enumerate(audit["findings"]):
        y_mid = top_y + idx * row_h + 10
        bar_w = max(2.0, sx(finding["outer_required_px"]) - chart_x)
        bar_color = color_map.get(finding["severity"], "#6b7280")
        name_txt = html.escape(finding["name"][:22])
        parts.append(f'<text x="16" y="{y_mid + 12}" font-family="system-ui, sans-serif" font-size="12" fill="#1f2937">{name_txt}</text>')
        parts.append(f'<rect x="{chart_x}" y="{y_mid}" width="{round(bar_w, 1)}" height="16" rx="4" fill="{bar_color}" />')
        parts.append(f'<text x="{round(chart_x + bar_w + 6, 1)}" y="{y_mid + 12}" font-family="system-ui, sans-serif" font-size="10" fill="#374151">{int(round(finding["outer_required_px"]))}px ({finding["severity"]})</text>')

    parts.append("</svg>")
    svg = "\n".join(parts)
    return {
        "plugin_id": PLUGIN_ID,
        "svg": svg,
        "width": width,
        "height": height,
        "summary": audit["summary"],
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name with JSON arguments."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")

    if name == "audit_reflow_320":
        return audit_reflow_320(
            components=args.get("components", []),
            base_font_px=float(args.get("base_font_px", REM_BASE_PX)),
            target_width=int(args.get("target_width", WCAG_REFLOW_WIDTH)),
        )
    if name == "check_breakpoint_matrix":
        return check_breakpoint_matrix(
            components=args.get("components", []),
            breakpoints=args.get("breakpoints"),
            base_font_px=float(args.get("base_font_px", REM_BASE_PX)),
        )
    if name == "scan_css_overflow_risks":
        return scan_css_overflow_risks(
            css=args.get("css", ""),
            target_width=int(args.get("target_width", WCAG_REFLOW_WIDTH)),
            base_font_px=float(args.get("base_font_px", REM_BASE_PX)),
        )
    if name == "render_breakpoint_report_svg":
        return render_breakpoint_report_svg(
            components=args.get("components", []),
            breakpoints=args.get("breakpoints"),
            base_font_px=float(args.get("base_font_px", REM_BASE_PX)),
            title=str(args.get("title", "Responsive Breakpoint & 320px Reflow Diagnostic")),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool/--args."""
    parser = argparse.ArgumentParser(description="Responsive Layout Overflow & Reflow QA CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP TOOL_SPEC as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if parsed.tool:
        payload = json.loads(parsed.args)
        result = handle_tool_call(parsed.tool, payload)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0

    parser.print_help(sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
