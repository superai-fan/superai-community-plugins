"""Adaptive layout grid and safe-area inset specification engine (pure stdlib)."""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-mobile-grid-spec"

_DEFAULT_BREAKPOINTS: list[dict[str, Any]] = [
    {
        "name": "compact-phone",
        "width_pt": 360,
        "height_pt": 780,
        "safe_insets": {"top": 32, "right": 0, "bottom": 20, "left": 0},
    },
    {
        "name": "modern-phone",
        "width_pt": 390,
        "height_pt": 844,
        "safe_insets": {"top": 59, "right": 0, "bottom": 34, "left": 0},
    },
    {
        "name": "large-phone",
        "width_pt": 430,
        "height_pt": 932,
        "safe_insets": {"top": 59, "right": 0, "bottom": 34, "left": 0},
    },
    {
        "name": "foldable-open",
        "width_pt": 840,
        "height_pt": 900,
        "fold_hinge_pt": 18,
        "safe_insets": {"top": 36, "right": 0, "bottom": 24, "left": 0},
    },
    {
        "name": "tablet-portrait",
        "width_pt": 768,
        "height_pt": 1024,
        "safe_insets": {"top": 24, "right": 0, "bottom": 20, "left": 0},
    },
    {
        "name": "tablet-landscape",
        "width_pt": 1024,
        "height_pt": 768,
        "safe_insets": {"top": 24, "right": 0, "bottom": 20, "left": 0},
    },
]

_SIZE_CLASS_RULES: tuple[tuple[int, str, int, float, float], ...] = (
    (360, "phone-xs", 4, 16.0, 12.0),
    (599, "phone", 4, 16.0, 12.0),
    (839, "tablet-compact", 8, 24.0, 16.0),
    (1199, "tablet-regular", 12, 32.0, 16.0),
    (100000, "desktop-expanded", 12, 48.0, 20.0),
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_adaptive_grid",
        "description": "Compute responsive columns, gutters, margins, and foldable hinge split panes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "width_pt": {"type": "number", "description": "Viewport width in logical points/dp."},
                "height_pt": {"type": "number", "description": "Viewport height in logical points/dp."},
                "orientation": {"type": "string", "enum": ["auto", "portrait", "landscape"]},
                "fold_hinge_pt": {"type": "number", "description": "Center hinge width in pt for foldables."},
                "device_family": {"type": "string", "enum": ["auto", "phone", "tablet", "foldable"]},
                "preferred_columns": {"type": "integer", "description": "Optional explicit column count."},
                "min_column_pt": {"type": "number", "description": "Minimum acceptable column width."},
                "margin_pt": {"type": "number", "description": "Optional outer horizontal margin."},
                "gutter_pt": {"type": "number", "description": "Optional inter-column gutter."},
                "horizontal_insets_pt": {"type": "number", "description": "Sum of left+right safe insets."},
            },
            "required": ["width_pt", "height_pt"],
        },
    },
    {
        "name": "audit_safe_area_budget",
        "description": "Audit safe-area insets and system/app chrome budget against usable content space.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "viewport_width_pt": {"type": "number"},
                "viewport_height_pt": {"type": "number"},
                "safe_insets": {
                    "type": "object",
                    "properties": {
                        "top": {"type": "number"},
                        "right": {"type": "number"},
                        "bottom": {"type": "number"},
                        "left": {"type": "number"},
                    },
                },
                "chrome_bars": {
                    "type": "object",
                    "properties": {
                        "nav_bar_pt": {"type": "number"},
                        "tab_bar_pt": {"type": "number"},
                        "keyboard_pt": {"type": "number"},
                        "floating_banner_pt": {"type": "number"},
                    },
                },
                "min_content_height_pt": {"type": "number"},
                "min_content_width_pt": {"type": "number"},
            },
            "required": ["viewport_width_pt", "viewport_height_pt"],
        },
    },
    {
        "name": "export_layout_tokens",
        "description": "Export CSS env(safe-area-inset-*) custom properties and iOS/Android layout tokens.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "width_pt": {"type": "number"},
                "height_pt": {"type": "number"},
                "safe_insets": {"type": "object"},
                "fold_hinge_pt": {"type": "number"},
                "prefix": {"type": "string"},
                "output_format": {"type": "string", "enum": ["both", "css", "json"]},
                "density_scale": {"type": "number"},
            },
            "required": ["width_pt", "height_pt"],
        },
    },
    {
        "name": "build_breakpoint_matrix",
        "description": "Build a multi-device breakpoint comparison matrix and Markdown summary table.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "presets": {
                    "type": "array",
                    "items": {"type": "object"},
                },
                "min_column_pt": {"type": "number"},
            },
        },
    },
]


def _require_positive(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a number")
    fval = float(value)
    if not math.isfinite(fval) or fval <= 0:
        raise ValueError(f"{name} must be > 0")
    return fval


def _non_negative(value: Any, name: str, default: float = 0.0) -> float:
    if value is None:
        return default
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a number")
    fval = float(value)
    if not math.isfinite(fval) or fval < 0:
        raise ValueError(f"{name} must be >= 0")
    return fval


def _normalize_insets(raw: dict[str, Any] | None) -> dict[str, float]:
    data = raw or {}
    if not isinstance(data, dict):
        raise ValueError("safe_insets must be an object")
    return {
        "top": round(_non_negative(data.get("top"), "safe_insets.top", 0.0), 2),
        "right": round(_non_negative(data.get("right"), "safe_insets.right", 0.0), 2),
        "bottom": round(_non_negative(data.get("bottom"), "safe_insets.bottom", 0.0), 2),
        "left": round(_non_negative(data.get("left"), "safe_insets.left", 0.0), 2),
    }


def _classify_viewport(
    width_pt: float,
    fold_hinge_pt: float,
    device_family: str,
) -> tuple[str, str, int, float, float]:
    size_class = "phone"
    default_cols = 4
    default_margin = 16.0
    default_gutter = 12.0
    for upper, label, cols, margin, gutter in _SIZE_CLASS_RULES:
        if width_pt <= upper:
            size_class = label
            default_cols = cols
            default_margin = margin
            default_gutter = gutter
            break
    if device_family == "auto":
        if fold_hinge_pt > 0:
            family = "foldable"
        elif width_pt >= 600:
            family = "tablet"
        else:
            family = "phone"
    else:
        family = device_family
    return family, size_class, default_cols, default_margin, default_gutter


def compute_adaptive_grid(
    width_pt: float,
    height_pt: float,
    orientation: str = "auto",
    fold_hinge_pt: float = 0.0,
    device_family: str = "auto",
    preferred_columns: int | None = None,
    min_column_pt: float = 44.0,
    margin_pt: float | None = None,
    gutter_pt: float | None = None,
    horizontal_insets_pt: float = 0.0,
) -> dict[str, Any]:
    """Compute column widths, gutters, and optional foldable dual-pane geometry."""
    w = _require_positive(width_pt, "width_pt")
    h = _require_positive(height_pt, "height_pt")
    hinge = _non_negative(fold_hinge_pt, "fold_hinge_pt", 0.0)
    min_col = _require_positive(min_column_pt, "min_column_pt")
    horiz_insets = _non_negative(horizontal_insets_pt, "horizontal_insets_pt", 0.0)

    if orientation not in {"auto", "portrait", "landscape"}:
        raise ValueError("orientation must be auto, portrait, or landscape")
    if device_family not in {"auto", "phone", "tablet", "foldable"}:
        raise ValueError("device_family must be auto, phone, tablet, or foldable")

    resolved_orient = ("landscape" if w > h else "portrait") if orientation == "auto" else orientation
    if resolved_orient == "landscape" and w < h:
        w, h = h, w
    elif resolved_orient == "portrait" and w > h and orientation == "portrait":
        w, h = h, w

    family, size_class, def_cols, def_margin, def_gutter = _classify_viewport(w, hinge, device_family)
    margin = def_margin if margin_pt is None else _non_negative(margin_pt, "margin_pt")
    gutter = def_gutter if gutter_pt is None else _non_negative(gutter_pt, "gutter_pt")
    columns = def_cols if preferred_columns is None else int(preferred_columns)
    if columns < 1 or columns > 24:
        raise ValueError("preferred_columns must be between 1 and 24")

    effective_width = w - horiz_insets
    if effective_width <= 0:
        raise ValueError("horizontal_insets_pt leaves no usable width")

    warnings: list[str] = []
    if hinge >= effective_width:
        raise ValueError("fold_hinge_pt must be smaller than effective width")

    if hinge > 0:
        pane_width = (effective_width - hinge) / 2.0
        usable_per_pane = pane_width - 2.0 * margin
        if usable_per_pane <= 0:
            raise ValueError("margin_pt exceeds available foldable pane width")
        pane_cols = max(1, columns // 2)
        if columns % 2 != 0:
            warnings.append("Odd column count adjusted evenly across two foldable panes.")
        col_width = (usable_per_pane - gutter * (pane_cols - 1)) / pane_cols
        total_cols = pane_cols * 2
        if col_width < min_col:
            warnings.append(
                f"Foldable pane column width {col_width:.1f}pt is below min_column_pt {min_col:.1f}pt."
            )
        fold_panes = {
            "enabled": True,
            "hinge_pt": round(hinge, 2),
            "left_pane_width_pt": round(pane_width, 2),
            "right_pane_width_pt": round(pane_width, 2),
            "columns_per_pane": pane_cols,
        }
        usable_width = round(usable_per_pane * 2.0, 2)
    else:
        usable_raw = effective_width - 2.0 * margin
        if usable_raw <= 0:
            raise ValueError("margin_pt leaves no usable content width")
        total_cols = columns
        col_width = (usable_raw - gutter * (total_cols - 1)) / total_cols
        if col_width < min_col:
            max_fit = max(1, int((usable_raw + gutter) // (min_col + gutter)))
            warnings.append(
                f"Column width {col_width:.1f}pt is below min_column_pt {min_col:.1f}pt; consider {max_fit} columns."
            )
        fold_panes = {"enabled": False, "hinge_pt": 0.0}
        usable_width = round(usable_raw, 2)

    if col_width <= 0:
        raise ValueError("margin_pt and gutter_pt leave non-positive column width")

    aspect_ratio = round(w / h, 3)
    recommended_touch_pt = 44.0 if family in {"phone", "foldable"} else 48.0
    if size_class == "phone-xs" and margin >= 20:
        warnings.append("Large horizontal margin on compact phone reduces reading measure.")

    material_class = "compact" if w < 600 else ("medium" if w < 840 else "expanded")
    ios_width_class = "compact" if w < 672 else "regular"

    return {
        "plugin_id": PLUGIN_ID,
        "viewport": {"width_pt": round(w, 2), "height_pt": round(h, 2), "aspect_ratio": aspect_ratio},
        "orientation": resolved_orient,
        "device_family": family,
        "size_class": size_class,
        "android_window_class": material_class,
        "ios_horizontal_size_class": ios_width_class,
        "columns": total_cols,
        "column_width_pt": round(col_width, 2),
        "margin_pt": round(margin, 2),
        "gutter_pt": round(gutter, 2),
        "horizontal_insets_pt": round(horiz_insets, 2),
        "usable_width_pt": usable_width,
        "min_touch_target_pt": recommended_touch_pt,
        "foldable_split": fold_panes,
        "warnings": warnings,
    }


def audit_safe_area_budget(
    viewport_width_pt: float,
    viewport_height_pt: float,
    safe_insets: dict[str, Any] | None = None,
    chrome_bars: dict[str, Any] | None = None,
    min_content_height_pt: float = 320.0,
    min_content_width_pt: float = 280.0,
) -> dict[str, Any]:
    """Compute remaining safe content area and flag cramped chrome or inset ratios."""
    vw = _require_positive(viewport_width_pt, "viewport_width_pt")
    vh = _require_positive(viewport_height_pt, "viewport_height_pt")
    insets = _normalize_insets(safe_insets)
    bars = chrome_bars or {}
    if not isinstance(bars, dict):
        raise ValueError("chrome_bars must be an object")

    nav_bar = _non_negative(bars.get("nav_bar_pt"), "chrome_bars.nav_bar_pt", 44.0)
    tab_bar = _non_negative(bars.get("tab_bar_pt"), "chrome_bars.tab_bar_pt", 49.0)
    keyboard = _non_negative(bars.get("keyboard_pt"), "chrome_bars.keyboard_pt", 0.0)
    banner = _non_negative(bars.get("floating_banner_pt"), "chrome_bars.floating_banner_pt", 0.0)
    min_h = _require_positive(min_content_height_pt, "min_content_height_pt")
    min_w = _require_positive(min_content_width_pt, "min_content_width_pt")

    top_reserved = insets["top"] + nav_bar + banner
    bottom_reserved = max(insets["bottom"], keyboard) + tab_bar if keyboard > 0 else insets["bottom"] + tab_bar
    horiz_reserved = insets["left"] + insets["right"]

    usable_h = round(vh - top_reserved - bottom_reserved, 2)
    usable_w = round(vw - horiz_reserved, 2)
    vertical_overhead_pct = round(((top_reserved + bottom_reserved) / vh) * 100.0, 2)
    inset_only_pct = round(((insets["top"] + insets["bottom"]) / vh) * 100.0, 2)

    findings: list[dict[str, str]] = []
    if usable_h < 0 or usable_w < 0:
        findings.append({
            "code": "SIA-001",
            "severity": "error",
            "message": "Insets and chrome exceed total viewport dimensions.",
        })
    elif usable_h < min_h:
        findings.append({
            "code": "SIA-002",
            "severity": "warning",
            "message": f"Usable content height {usable_h:.1f}pt is below minimum {min_h:.1f}pt.",
        })
    if 0 <= usable_w < min_w:
        findings.append({
            "code": "SIA-003",
            "severity": "warning",
            "message": f"Usable content width {usable_w:.1f}pt is below minimum {min_w:.1f}pt.",
        })
    if keyboard > 0 and tab_bar > 0:
        findings.append({
            "code": "SIA-004",
            "severity": "info",
            "message": "Hide or collapse bottom tab bar while soft keyboard is visible.",
        })
    if vertical_overhead_pct >= 45.0:
        findings.append({
            "code": "SIA-005",
            "severity": "warning",
            "message": f"Vertical chrome/inset overhead is {vertical_overhead_pct:.1f}% of screen height.",
        })
    if insets["left"] != insets["right"]:
        findings.append({
            "code": "SIA-006",
            "severity": "info",
            "message": "Asymmetric horizontal safe insets detected; verify landscape notch clearance.",
        })

    status = "fail" if any(f["severity"] == "error" for f in findings) else (
        "warn" if any(f["severity"] == "warning" for f in findings) else "pass"
    )
    return {
        "plugin_id": PLUGIN_ID,
        "status": status,
        "viewport": {"width_pt": round(vw, 2), "height_pt": round(vh, 2)},
        "safe_insets": insets,
        "chrome_bars": {
            "nav_bar_pt": round(nav_bar, 2),
            "tab_bar_pt": round(tab_bar, 2),
            "keyboard_pt": round(keyboard, 2),
            "floating_banner_pt": round(banner, 2),
        },
        "reserved": {
            "top_pt": round(top_reserved, 2),
            "bottom_pt": round(bottom_reserved, 2),
            "horizontal_pt": round(horiz_reserved, 2),
        },
        "usable_box": {"width_pt": usable_w, "height_pt": usable_h},
        "vertical_overhead_pct": vertical_overhead_pct,
        "safe_inset_vertical_pct": inset_only_pct,
        "findings": findings,
    }


def _sanitize_css_prefix(prefix: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_-]", "", prefix.strip())
    if not cleaned:
        raise ValueError("prefix must contain at least one alphanumeric character")
    return cleaned.lower()


def export_layout_tokens(
    width_pt: float,
    height_pt: float,
    safe_insets: dict[str, Any] | None = None,
    fold_hinge_pt: float = 0.0,
    prefix: str = "ui",
    output_format: str = "both",
    density_scale: float = 1.0,
) -> dict[str, Any]:
    """Export CSS env() custom properties and structured iOS/Android constraint tokens."""
    if output_format not in {"both", "css", "json"}:
        raise ValueError("output_format must be both, css, or json")
    scale = _require_positive(density_scale, "density_scale")
    pfx = _sanitize_css_prefix(prefix)
    insets = _normalize_insets(safe_insets)
    grid = compute_adaptive_grid(
        width_pt=width_pt,
        height_pt=height_pt,
        fold_hinge_pt=fold_hinge_pt,
        horizontal_insets_pt=insets["left"] + insets["right"],
    )

    css_lines = [
        ":root {",
        f"  --{pfx}-grid-columns: {grid['columns']};",
        f"  --{pfx}-grid-margin: {grid['margin_pt']}px;",
        f"  --{pfx}-grid-gutter: {grid['gutter_pt']}px;",
        f"  --{pfx}-grid-col-width: {grid['column_width_pt']}px;",
        f"  --{pfx}-touch-min: {grid['min_touch_target_pt']}px;",
        f"  --{pfx}-safe-top: max(env(safe-area-inset-top, 0px), {insets['top']}px);",
        f"  --{pfx}-safe-right: max(env(safe-area-inset-right, 0px), {insets['right']}px);",
        f"  --{pfx}-safe-bottom: max(env(safe-area-inset-bottom, 0px), {insets['bottom']}px);",
        f"  --{pfx}-safe-left: max(env(safe-area-inset-left, 0px), {insets['left']}px);",
        f"  --{pfx}-fold-hinge: {grid['foldable_split']['hinge_pt']}px;",
        "}",
    ]
    css_text = "\n".join(css_lines)

    tokens_json = {
        "size_class": grid["size_class"],
        "ios": {
            "horizontalSizeClass": grid["ios_horizontal_size_class"],
            "layoutMargins": {
                "top": round(insets["top"], 2),
                "leading": round(max(insets["left"], grid["margin_pt"]), 2),
                "bottom": round(insets["bottom"], 2),
                "trailing": round(max(insets["right"], grid["margin_pt"]), 2),
            },
            "columns": grid["columns"],
            "gutterPt": grid["gutter_pt"],
            "minTapTargetPt": grid["min_touch_target_pt"],
        },
        "android": {
            "windowWidthSizeClass": grid["android_window_class"],
            "paddingDp": {
                "top": round(insets["top"] * scale, 2),
                "start": round(max(insets["left"], grid["margin_pt"]) * scale, 2),
                "bottom": round(insets["bottom"] * scale, 2),
                "end": round(max(insets["right"], grid["margin_pt"]) * scale, 2),
            },
            "columns": grid["columns"],
            "gutterDp": round(grid["gutter_pt"] * scale, 2),
            "minTouchTargetDp": round(max(48.0, grid["min_touch_target_pt"]) * scale, 2),
        },
        "foldable": grid["foldable_split"],
    }

    result: dict[str, Any] = {"plugin_id": PLUGIN_ID, "prefix": pfx, "size_class": grid["size_class"]}
    if output_format in {"both", "css"}:
        result["css"] = css_text
    if output_format in {"both", "json"}:
        result["tokens"] = tokens_json
    return result


def build_breakpoint_matrix(
    presets: list[dict[str, Any]] | None = None,
    min_column_pt: float = 44.0,
) -> dict[str, Any]:
    """Generate a cross-device layout and safe-area comparison matrix."""
    source = _DEFAULT_BREAKPOINTS if not presets else presets
    if not isinstance(source, list):
        raise ValueError("presets must be a list")

    rows: list[dict[str, Any]] = []
    md_lines = [
        "| Preset | Viewport (pt) | Class | Cols | Col Width (pt) | Margin/Gutter | Safe Overhead | Status |",
        "| --- | --- | --- | ---: | ---: | --- | ---: | --- |",
    ]
    warning_count = 0
    for idx, item in enumerate(source):
        if not isinstance(item, dict):
            raise ValueError(f"presets[{idx}] must be an object")
        name = str(item.get("name") or f"preset-{idx + 1}")
        w = _require_positive(item.get("width_pt"), f"presets[{idx}].width_pt")
        h = _require_positive(item.get("height_pt"), f"presets[{idx}].height_pt")
        hinge = _non_negative(item.get("fold_hinge_pt"), f"presets[{idx}].fold_hinge_pt", 0.0)
        insets = _normalize_insets(item.get("safe_insets"))

        grid = compute_adaptive_grid(
            width_pt=w,
            height_pt=h,
            fold_hinge_pt=hinge,
            min_column_pt=min_column_pt,
            horizontal_insets_pt=insets["left"] + insets["right"],
        )
        budget = audit_safe_area_budget(
            viewport_width_pt=w,
            viewport_height_pt=h,
            safe_insets=insets,
        )
        warning_count += len(grid["warnings"]) + sum(1 for f in budget["findings"] if f["severity"] != "info")
        rows.append({
            "name": name,
            "viewport": f"{int(w)}x{int(h)}",
            "device_family": grid["device_family"],
            "size_class": grid["size_class"],
            "columns": grid["columns"],
            "column_width_pt": grid["column_width_pt"],
            "margin_pt": grid["margin_pt"],
            "gutter_pt": grid["gutter_pt"],
            "vertical_overhead_pct": budget["vertical_overhead_pct"],
            "status": budget["status"],
        })
        md_lines.append(
            f"| {name} | {int(w)}x{int(h)} | {grid['size_class']} | {grid['columns']} | "
            f"{grid['column_width_pt']:.1f} | {grid['margin_pt']:.0f}/{grid['gutter_pt']:.0f} | "
            f"{budget['vertical_overhead_pct']:.1f}% | {budget['status']} |"
        )

    return {
        "plugin_id": PLUGIN_ID,
        "count": len(rows),
        "warning_count": warning_count,
        "rows": rows,
        "markdown_table": "\n".join(md_lines),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations for mobile-grid-spec."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "compute_adaptive_grid":
        return compute_adaptive_grid(**args)
    if name == "audit_safe_area_budget":
        return audit_safe_area_budget(**args)
    if name == "export_layout_tokens":
        return export_layout_tokens(**args)
    if name == "build_breakpoint_matrix":
        return build_breakpoint_matrix(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool/--args execution."""
    parser = argparse.ArgumentParser(description="Adaptive mobile grid and safe-area spec engine.")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if ns.tool:
        payload = json.loads(ns.args)
        result = handle_tool_call(ns.tool, payload)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
