"""Data Table Row-Height & Scannability QA (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-ui-table-density"

NUMERIC_TYPES = {"number", "integer", "float", "currency", "percent", "duration", "bytes"}
DENSITY_PRESETS = {
    "compact": {"row_height_px": 36, "header_height_px": 36, "pad_y_px": 6, "pad_x_px": 10},
    "comfortable": {"row_height_px": 48, "header_height_px": 44, "pad_y_px": 10, "pad_x_px": 14},
    "spacious": {"row_height_px": 56, "header_height_px": 48, "pad_y_px": 14, "pad_x_px": 16},
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_table_spec",
        "description": (
            "Audit declarative data table specs for column-count overload, right-aligned "
            "numeric consistency, tabular-nums usage, row height comfort, and sticky plans."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "columns": {
                    "type": "array",
                    "description": "Column definitions with name, type, align, width_px, priority, tabular_nums.",
                    "items": {"type": "object"},
                },
                "row_height_px": {"type": "integer", "description": "Body row height in px (default 48)."},
                "font_px": {"type": "integer", "description": "Body font size in px (default 14)."},
                "has_row_actions": {"type": "boolean", "description": "Table includes row action buttons."},
                "sticky_first_col": {"type": "boolean", "description": "First column pinned sticky."},
            },
            "required": ["columns"],
        },
    },
    {
        "name": "plan_sticky_columns",
        "description": (
            "Build a responsive sticky-column and visibility plan across mobile, tablet, "
            "and desktop viewports."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "columns": {"type": "array", "description": "Column specs.", "items": {"type": "object"}},
                "has_actions_col": {"type": "boolean", "description": "Pin rightmost actions column."},
            },
            "required": ["columns"],
        },
    },
    {
        "name": "estimate_table_viewport",
        "description": (
            "Estimate above-the-fold visible row counts and horizontal overflow width "
            "for a chosen density preset."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "columns": {"type": "array", "description": "Column specs.", "items": {"type": "object"}},
                "density": {
                    "type": "string",
                    "enum": ["compact", "comfortable", "spacious"],
                    "description": "Density preset (default comfortable).",
                },
                "viewport_w": {"type": "integer", "description": "Viewport width in px (default 1280)."},
                "viewport_h": {"type": "integer", "description": "Available table height in px (default 600)."},
            },
            "required": ["columns"],
        },
    },
    {
        "name": "export_density_css",
        "description": (
            "Emit reusable CSS rules for compact/comfortable/spacious row density modes, "
            "tabular-nums numeric columns, and sticky headers/columns."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "prefix": {"type": "string", "description": "CSS class prefix (default 'dt')."},
            },
        },
    },
]


def _issue(rule: str, severity: str, target: str, message: str, fix: str) -> dict[str, Any]:
    return {"rule": rule, "severity": severity, "target": target, "message": message, "fix": fix}


def audit_table_spec(
    columns: list[dict[str, Any]],
    row_height_px: int = 48,
    font_px: int = 14,
    has_row_actions: bool = False,
    sticky_first_col: bool = False,
) -> dict[str, Any]:
    """Audit a declarative data-table spec for scannability and density."""
    if not isinstance(columns, list) or not columns:
        raise ValueError("columns must be a non-empty list.")
    if row_height_px <= 0 or font_px <= 0:
        raise ValueError("row_height_px and font_px must be positive.")

    issues: list[dict[str, Any]] = []
    col_count = len(columns)
    total_width = 0

    if col_count > 10:
        issues.append(_issue(
            "column-count-overload", "error", "table",
            f"Table defines {col_count} visible columns (>10 hurts horizontal scanning).",
            "Surface 6–8 primary columns and move secondary details into an expandable row or drawer.",
        ))
    elif col_count > 7:
        issues.append(_issue(
            "column-count-dense", "warning", "table",
            f"Table has {col_count} columns; verify column prioritization on <1024px screens.",
            "Assign priority tiers (1=core, 2=tablet, 3=desktop) and allow column toggles.",
        ))

    if row_height_px < 32:
        issues.append(_issue(
            "row-height-cramped", "error", "table",
            f"Row height {row_height_px}px is below 32px minimum readability floor.",
            "Use 36px (compact), 48px (comfortable), or 56px (spacious).",
        ))
    elif row_height_px < int(font_px * 2.2):
        issues.append(_issue(
            "row-height-tight-for-font", "warning", "table",
            f"Row height {row_height_px}px is tight relative to {font_px}px font size.",
            f"Increase row height to at least {int(font_px * 2.6)}px.",
        ))
    if has_row_actions and row_height_px < 40:
        issues.append(_issue(
            "touch-target-row-height", "warning", "table",
            f"Actionable rows at {row_height_px}px risk cramped click/touch targets.",
            "Use >= 44px row height when interactive buttons appear inside rows.",
        ))

    for idx, col in enumerate(columns):
        if not isinstance(col, dict):
            raise ValueError(f"columns[{idx}] must be an object.")
        name = str(col.get("name") or f"col-{idx + 1}")
        ctype = str(col.get("type") or "text").strip().lower()
        align = str(col.get("align") or ("right" if ctype in NUMERIC_TYPES else "left")).strip().lower()
        width = int(col.get("width_px", 140) or 140)
        total_width += width

        if ctype in NUMERIC_TYPES:
            if align != "right":
                issues.append(_issue(
                    "numeric-not-right-aligned", "warning", name,
                    f"Numeric column '{name}' ({ctype}) is aligned '{align}' instead of 'right'.",
                    "Right-align numeric columns so decimal points and magnitudes scan vertically.",
                ))
            if col.get("tabular_nums") is False:
                issues.append(_issue(
                    "numeric-missing-tabular-nums", "warning", name,
                    f"Numeric column '{name}' disables font-variant-numeric: tabular-nums.",
                    "Enable tabular-nums so digits align cleanly down every row.",
                ))
        if width < 64:
            issues.append(_issue(
                "column-too-narrow", "warning", name,
                f"Column '{name}' width {width}px may clip header labels.",
                "Set min-width >= 80px or shorten column header wording.",
            ))

    if total_width > 768 and not sticky_first_col:
        issues.append(_issue(
            "missing-sticky-primary-col", "warning", "table",
            f"Total column width ({total_width}px) scrolls horizontally without a sticky identifier column.",
            "Pin the leftmost entity/name column with position: sticky; left: 0.",
        ))

    if row_height_px <= 38:
        detected_density = "compact"
    elif row_height_px <= 50:
        detected_density = "comfortable"
    else:
        detected_density = "spacious"

    errors = sum(1 for i in issues if i["severity"] == "error")
    warnings = sum(1 for i in issues if i["severity"] == "warning")
    score = round(max(0.0, 100.0 - errors * 18 - warnings * 6), 1)
    return {
        "plugin_id": PLUGIN_ID,
        "summary": {
            "column_count": col_count,
            "total_width_px": total_width,
            "row_height_px": row_height_px,
            "density_tier": detected_density,
            "errors": errors,
            "warnings": warnings,
            "score": score,
            "passed": errors == 0,
        },
        "issues": issues,
    }


def plan_sticky_columns(
    columns: list[dict[str, Any]],
    has_actions_col: bool = False,
) -> dict[str, Any]:
    """Plan responsive visibility and sticky pinning across viewports."""
    if not isinstance(columns, list) or not columns:
        raise ValueError("columns must be a non-empty list.")
    mobile_cols: list[str] = []
    tablet_cols: list[str] = []
    desktop_cols: list[str] = []
    sticky_left: list[str] = []
    sticky_right: list[str] = []

    for idx, col in enumerate(columns):
        name = str(col.get("name") or f"col-{idx + 1}")
        prio = int(col.get("priority", 1 if idx < 2 else (2 if idx < 5 else 3)))
        desktop_cols.append(name)
        if prio <= 2:
            tablet_cols.append(name)
        if prio <= 1:
            mobile_cols.append(name)
        if idx == 0 or col.get("sticky") == "left":
            sticky_left.append(name)
        if col.get("sticky") == "right":
            sticky_right.append(name)

    if has_actions_col and "Actions" not in sticky_right:
        sticky_right.append("Actions")
    return {
        "plugin_id": PLUGIN_ID,
        "sticky_left": sticky_left,
        "sticky_right": sticky_right,
        "visible_by_viewport": {
            "mobile_320": mobile_cols or desktop_cols[:2],
            "tablet_768": tablet_cols or desktop_cols[:4],
            "desktop_1280": desktop_cols,
        },
    }


def estimate_table_viewport(
    columns: list[dict[str, Any]],
    density: str = "comfortable",
    viewport_w: int = 1280,
    viewport_h: int = 600,
) -> dict[str, Any]:
    """Estimate visible rows above the fold and horizontal scroll delta."""
    if density not in DENSITY_PRESETS:
        raise ValueError(f"density must be one of {sorted(DENSITY_PRESETS)}.")
    preset = DENSITY_PRESETS[density]
    total_w = sum(int(c.get("width_px", 140) or 140) for c in columns)
    usable_h = max(0, int(viewport_h) - preset["header_height_px"])
    visible_rows = usable_h // preset["row_height_px"]
    overflow_w = max(0, total_w - int(viewport_w))
    return {
        "plugin_id": PLUGIN_ID,
        "density": density,
        "row_height_px": preset["row_height_px"],
        "visible_rows": visible_rows,
        "total_width_px": total_w,
        "horizontal_overflow_px": overflow_w,
        "requires_scroll": overflow_w > 0,
    }


def export_density_css(prefix: str = "dt") -> dict[str, Any]:
    """Export CSS custom properties and utility rules for table densities."""
    p = "".join(ch for ch in str(prefix).strip().lower() if ch.isalnum() or ch in "-_") or "dt"
    lines = [
        f".{p}-table {{ width: 100%; border-collapse: separate; border-spacing: 0; }}",
        f".{p}-table th, .{p}-table td {{ padding: var(--{p}-pad-y, 10px) var(--{p}-pad-x, 14px); height: var(--{p}-row-h, 48px); }}",
        f".{p}-num {{ text-align: right; font-variant-numeric: tabular-nums; }}",
        f".{p}-sticky-col {{ position: sticky; left: 0; z-index: 2; background: inherit; }}",
        f".{p}-sticky-head th {{ position: sticky; top: 0; z-index: 3; }}",
    ]
    for mode, cfg in DENSITY_PRESETS.items():
        lines.append(
            f".{p}-{mode} {{ --{p}-row-h: {cfg['row_height_px']}px; "
            f"--{p}-pad-y: {cfg['pad_y_px']}px; --{p}-pad-x: {cfg['pad_x_px']}px; }}"
        )
    return {
        "plugin_id": PLUGIN_ID,
        "prefix": p,
        "css": "\n".join(lines),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "audit_table_spec":
        return audit_table_spec(
            columns=args.get("columns", []),
            row_height_px=int(args.get("row_height_px", 48)),
            font_px=int(args.get("font_px", 14)),
            has_row_actions=bool(args.get("has_row_actions", False)),
            sticky_first_col=bool(args.get("sticky_first_col", False)),
        )
    if name == "plan_sticky_columns":
        return plan_sticky_columns(
            columns=args.get("columns", []),
            has_actions_col=bool(args.get("has_actions_col", False)),
        )
    if name == "estimate_table_viewport":
        return estimate_table_viewport(
            columns=args.get("columns", []),
            density=str(args.get("density", "comfortable")),
            viewport_w=int(args.get("viewport_w", 1280)),
            viewport_h=int(args.get("viewport_h", 600)),
        )
    if name == "export_density_css":
        return export_density_css(prefix=str(args.get("prefix", "dt")))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool/--args."""
    parser = argparse.ArgumentParser(description="Data Table Row-Height & Scannability QA CLI")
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
