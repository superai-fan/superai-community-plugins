"""ASCII Template-Areas to CSS Grid Compiler.

Clean-room pure Python 3.12 stdlib parser converting visual ASCII layout grids
into validated CSS grid-template-areas rules, responsive breakpoints, and
zero-CDN HTML previews.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-css-grid-areas"

AREA_NAME_RE = r"^[a-zA-Z_][a-zA-Z0-9_-]*$"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compile_grid_areas",
        "description": "Parse an ASCII layout sketch into validated CSS grid-template-areas and region classes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sketch": {"type": "string", "description": "Whitespace-separated ASCII rows; use '.' for empty cells."},
                "container_class": {"type": "string", "description": "CSS container class (default 'layout-grid')."},
                "columns": {"type": "string", "description": "grid-template-columns override."},
                "rows": {"type": "string", "description": "grid-template-rows override."},
                "gap": {"type": "string", "description": "CSS gap value (default '12px')."},
            },
            "required": ["sketch"],
        },
    },
    {
        "name": "validate_grid_matrix",
        "description": "Validate an ASCII grid sketch for ragged rows, invalid identifiers, and non-rectangular areas.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sketch": {"type": "string"},
            },
            "required": ["sketch"],
        },
    },
    {
        "name": "compile_responsive_grid",
        "description": "Emit mobile-first CSS stacking regions on narrow viewports with desktop ASCII breakpoint rules.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "desktop_sketch": {"type": "string"},
                "mobile_sketch": {"type": "string", "description": "Optional mobile ASCII sketch; defaults to single-column stack."},
                "breakpoint_px": {"type": "integer", "description": "min-width breakpoint in px (default 768)."},
                "container_class": {"type": "string"},
                "gap": {"type": "string"},
            },
            "required": ["desktop_sketch"],
        },
    },
    {
        "name": "render_grid_preview_html",
        "description": "Render a self-contained zero-CDN HTML preview visualizing every named grid region.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sketch": {"type": "string"},
                "title": {"type": "string"},
                "gap": {"type": "string"},
            },
            "required": ["sketch"],
        },
    },
]


def _parse_rows(sketch: str) -> list[list[str]]:
    if not isinstance(sketch, str) or not sketch.strip():
        raise ValueError("sketch must be a non-empty string.")
    rows: list[list[str]] = []
    for line in sketch.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        cells = stripped.split()
        if cells:
            rows.append(cells)
    if not rows:
        raise ValueError("sketch contains no grid rows.")
    return rows


def validate_grid_matrix(sketch: str) -> dict[str, Any]:
    """Check row uniformity, identifier validity, and rectangular region contiguity."""
    rows = _parse_rows(sketch)
    row_widths = [len(r) for r in rows]
    errors: list[str] = []
    if len(set(row_widths)) > 1:
        errors.append(f"Ragged grid rows detected with widths {row_widths}; every row must have equal columns.")

    num_rows = len(rows)
    num_cols = max(row_widths)
    coords: dict[str, list[tuple[int, int]]] = {}
    order: list[str] = []

    for r_idx, row in enumerate(rows):
        for c_idx, cell in enumerate(row):
            if cell == ".":
                continue
            if not re.fullmatch(AREA_NAME_RE, cell):
                errors.append(f"Invalid CSS area name '{cell}' at row {r_idx + 1}, col {c_idx + 1}.")
                continue
            if cell not in coords:
                coords[cell] = []
                order.append(cell)
            coords[cell].append((r_idx, c_idx))

    bounds: dict[str, dict[str, int]] = {}
    for name in order:
        pts = coords[name]
        rs = [p[0] for p in pts]
        cs = [p[1] for p in pts]
        r_min, r_max = min(rs), max(rs)
        c_min, c_max = min(cs), max(cs)
        expected_cells = (r_max - r_min + 1) * (c_max - c_min + 1)
        if len(pts) != expected_cells:
            errors.append(
                f"Area '{name}' is not a solid rectangle (occupies {len(pts)} of {expected_cells} bounding cells)."
            )
        bounds[name] = {
            "row_start": r_min + 1,
            "row_end": r_max + 2,
            "col_start": c_min + 1,
            "col_end": c_max + 2,
            "span_rows": r_max - r_min + 1,
            "span_cols": c_max - c_min + 1,
        }

    return {
        "valid": len(errors) == 0,
        "rows": num_rows,
        "columns": num_cols,
        "areas": order,
        "area_bounds": bounds,
        "errors": errors,
    }


def _format_area_lines(rows: list[list[str]]) -> list[str]:
    col_count = len(rows[0])
    widths = [max(len(r[c]) for r in rows) for c in range(col_count)]
    lines: list[str] = []
    for row in rows:
        padded = " ".join(row[c].ljust(widths[c]) for c in range(col_count))
        lines.append(f'"{padded}"')
    return lines


def compile_grid_areas(
    sketch: str,
    container_class: str = "layout-grid",
    columns: str | None = None,
    rows: str | None = None,
    gap: str = "12px",
) -> dict[str, Any]:
    """Compile an ASCII grid sketch into CSS grid-template-areas rules."""
    check = validate_grid_matrix(sketch)
    if not check["valid"]:
        raise ValueError(f"Invalid grid sketch: {'; '.join(check['errors'])}")
    parsed = _parse_rows(sketch)
    safe_cls = re.sub(r"[^a-zA-Z0-9_-]+", "-", container_class.strip().lstrip(".")).strip("-") or "layout-grid"
    col_template = columns.strip() if columns else f"repeat({check['columns']}, minmax(0, 1fr))"
    row_template = rows.strip() if rows else f"repeat({check['rows']}, auto)"
    area_lines = _format_area_lines(parsed)

    css_lines = [
        f".{safe_cls} {{",
        "  display: grid;",
        f"  grid-template-columns: {col_template};",
        f"  grid-template-rows: {row_template};",
        f"  gap: {gap.strip() or '12px'};",
        "  grid-template-areas:",
    ]
    for idx, line in enumerate(area_lines):
        suffix = ";" if idx == len(area_lines) - 1 else ""
        css_lines.append(f"    {line}{suffix}")
    css_lines.append("}")
    for area in check["areas"]:
        css_lines.append(f".{safe_cls} > .{area} {{ grid-area: {area}; }}")

    return {
        "container_class": safe_cls,
        "rows": check["rows"],
        "columns": check["columns"],
        "areas": check["areas"],
        "area_bounds": check["area_bounds"],
        "css": "\n".join(css_lines),
    }


def compile_responsive_grid(
    desktop_sketch: str,
    mobile_sketch: str | None = None,
    breakpoint_px: int = 768,
    container_class: str = "layout-grid",
    gap: str = "12px",
) -> dict[str, Any]:
    """Emit mobile-first CSS with default stacked grid and desktop media query."""
    if not (320 <= breakpoint_px <= 1920):
        raise ValueError("breakpoint_px must be between 320 and 1920.")
    desktop = compile_grid_areas(desktop_sketch, container_class=container_class, gap=gap)
    if mobile_sketch is None:
        mobile_sketch = "\n".join(desktop["areas"])
    mobile = compile_grid_areas(mobile_sketch, container_class=container_class, gap=gap)
    desk_inner = "\n".join(f"  {ln}" for ln in desktop["css"].splitlines())
    combined = "\n".join([
        mobile["css"],
        "",
        f"@media (min-width: {breakpoint_px}px) {{",
        desk_inner,
        "}",
    ])
    return {
        "container_class": desktop["container_class"],
        "breakpoint_px": breakpoint_px,
        "areas": desktop["areas"],
        "css": combined,
    }


def render_grid_preview_html(
    sketch: str,
    title: str = "CSS Grid Layout Preview",
    gap: str = "12px",
) -> dict[str, Any]:
    """Render a self-contained zero-CDN HTML preview of every grid area."""
    compiled = compile_grid_areas(sketch, container_class="layout-grid", gap=gap)
    safe_title = html.escape(title.strip() or "CSS Grid Layout Preview")
    palette = ("#dbeafe", "#dcfce7", "#fef3c7", "#f3e8ff", "#ffe4e6", "#cffafe")
    area_divs: list[str] = []
    for idx, area in enumerate(compiled["areas"]):
        bg = palette[idx % len(palette)]
        area_divs.append(
            f'<div class="{html.escape(area)}" style="background:{bg};padding:18px;'
            f'border:1px solid #94a3b8;border-radius:8px;font-weight:600;">{html.escape(area)}</div>'
        )
    doc = "\n".join([
        "<!doctype html>",
        '<html lang="en">',
        "<head>",
        '  <meta charset="utf-8" />',
        f"  <title>{safe_title}</title>",
        "  <style>",
        "    body { font-family: system-ui, sans-serif; margin: 24px; background: #f8fafc; color: #0f172a; }",
        compiled["css"],
        "  </style>",
        "</head>",
        "<body>",
        f"  <h1>{safe_title}</h1>",
        f'  <main class="layout-grid">{"".join(area_divs)}</main>',
        "</body>",
        "</html>",
    ])
    return {
        "areas": compiled["areas"],
        "byte_length": len(doc.encode("utf-8")),
        "html": doc,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocation by name."""
    args = arguments or {}
    try:
        if name == "compile_grid_areas":
            data = compile_grid_areas(
                sketch=args["sketch"],
                container_class=args.get("container_class", "layout-grid"),
                columns=args.get("columns"),
                rows=args.get("rows"),
                gap=args.get("gap", "12px"),
            )
        elif name == "validate_grid_matrix":
            data = validate_grid_matrix(sketch=args["sketch"])
        elif name == "compile_responsive_grid":
            data = compile_responsive_grid(
                desktop_sketch=args["desktop_sketch"],
                mobile_sketch=args.get("mobile_sketch"),
                breakpoint_px=int(args.get("breakpoint_px", 768)),
                container_class=args.get("container_class", "layout-grid"),
                gap=args.get("gap", "12px"),
            )
        elif name == "render_grid_preview_html":
            data = render_grid_preview_html(
                sketch=args["sketch"],
                title=args.get("title", "CSS Grid Layout Preview"),
                gap=args.get("gap", "12px"),
            )
        else:
            return {"ok": False, "plugin": PLUGIN_ID, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin": PLUGIN_ID, "tool": name, "result": data}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="ASCII Template-Areas to CSS Grid Compiler CLI")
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
