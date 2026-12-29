"""Pure-stdlib declarative JSON UI wireframe compiler to accessible SVG mockups."""

from __future__ import annotations

import argparse
import html
import json
import sys
from typing import Any

PLUGIN_ID = "superai-wireframe-spec-ui"
_SVG_NS = "http://www.w3.org/2000/svg"
_VALID_TYPES = {"navbar", "sidebar", "hero", "card", "table", "form", "button", "chart", "text", "footer"}

_THEMES: dict[str, dict[str, str]] = {
    "light": {
        "bg": "#f8fafc",
        "canvas": "#ffffff",
        "block": "#f1f5f9",
        "stroke": "#94a3b8",
        "accent": "#2563eb",
        "text": "#0f172a",
        "muted": "#64748b",
        "note": "#b45309",
        "grid": "#e2e8f0",
    },
    "dark": {
        "bg": "#020617",
        "canvas": "#0f172a",
        "block": "#1e293b",
        "stroke": "#475569",
        "accent": "#60a5fa",
        "text": "#f1f5f9",
        "muted": "#94a3b8",
        "note": "#fbbf24",
        "grid": "#1e293b",
    },
}

_PRESETS: dict[str, dict[str, Any]] = {
    "dashboard": {
        "title": "Analytics Dashboard",
        "columns": 12,
        "components": [
            {"id": "nav", "type": "navbar", "label": "Top Bar", "col": 0, "row": 0, "col_span": 12, "row_span": 1, "note": "Brand + Search + User"},
            {"id": "side", "type": "sidebar", "label": "Navigation", "col": 0, "row": 1, "col_span": 2, "row_span": 6, "note": "Section links"},
            {"id": "kpi1", "type": "card", "label": "Active Users", "col": 2, "row": 1, "col_span": 3, "row_span": 2},
            {"id": "kpi2", "type": "card", "label": "Latency p95", "col": 5, "row": 1, "col_span": 3, "row_span": 2},
            {"id": "kpi3", "type": "card", "label": "Revenue", "col": 8, "row": 1, "col_span": 4, "row_span": 2},
            {"id": "trend", "type": "chart", "label": "Traffic Trend", "col": 2, "row": 3, "col_span": 6, "row_span": 4, "note": "30-day line chart"},
            {"id": "tbl", "type": "table", "label": "Top Endpoints", "col": 8, "row": 3, "col_span": 4, "row_span": 4},
        ],
    },
    "landing": {
        "title": "Product Landing Page",
        "columns": 12,
        "components": [
            {"id": "nav", "type": "navbar", "label": "Header", "col": 0, "row": 0, "col_span": 12, "row_span": 1},
            {"id": "hero", "type": "hero", "label": "Hero Banner", "col": 0, "row": 1, "col_span": 12, "row_span": 3, "note": "Headline + CTA"},
            {"id": "f1", "type": "card", "label": "Feature 1", "col": 0, "row": 4, "col_span": 4, "row_span": 2},
            {"id": "f2", "type": "card", "label": "Feature 2", "col": 4, "row": 4, "col_span": 4, "row_span": 2},
            {"id": "f3", "type": "card", "label": "Feature 3", "col": 8, "row": 4, "col_span": 4, "row_span": 2},
            {"id": "ftr", "type": "footer", "label": "Footer", "col": 0, "row": 6, "col_span": 12, "row_span": 1},
        ],
    },
    "settings": {
        "title": "Account Settings",
        "columns": 12,
        "components": [
            {"id": "nav", "type": "navbar", "label": "Header", "col": 0, "row": 0, "col_span": 12, "row_span": 1},
            {"id": "side", "type": "sidebar", "label": "Settings Menu", "col": 0, "row": 1, "col_span": 3, "row_span": 5},
            {"id": "frm", "type": "form", "label": "Profile Form", "col": 3, "row": 1, "col_span": 9, "row_span": 4, "note": "Display name + email"},
            {"id": "save", "type": "button", "label": "Save Changes", "col": 10, "row": 5, "col_span": 2, "row_span": 1},
        ],
    },
    "docs": {
        "title": "Documentation Portal",
        "columns": 12,
        "components": [
            {"id": "nav", "type": "navbar", "label": "Docs Header", "col": 0, "row": 0, "col_span": 12, "row_span": 1},
            {"id": "toc", "type": "sidebar", "label": "Sidebar TOC", "col": 0, "row": 1, "col_span": 3, "row_span": 6},
            {"id": "article", "type": "text", "label": "Main Article", "col": 3, "row": 1, "col_span": 7, "row_span": 5, "note": "Markdown content"},
            {"id": "onpage", "type": "sidebar", "label": "On This Page", "col": 10, "row": 1, "col_span": 2, "row_span": 4},
            {"id": "ftr", "type": "footer", "label": "Footer", "col": 3, "row": 6, "col_span": 9, "row_span": 1},
        ],
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_wireframe_spec",
        "description": "Validate declarative UI wireframe JSON for widget types, grid bounds, and overlaps.",
        "inputSchema": {
            "type": "object",
            "properties": {"spec": {"type": "object"}},
            "required": ["spec"],
        },
    },
    {
        "name": "compile_wireframe_svg",
        "description": "Compile a declarative UI wireframe JSON spec into an accessible SVG mockup.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "spec": {"type": "object"},
                "theme": {"type": "string", "enum": ["light", "dark"]},
                "width": {"type": "integer"},
                "show_grid": {"type": "boolean"},
                "show_annotations": {"type": "boolean"},
            },
            "required": ["spec"],
        },
    },
    {
        "name": "count_components",
        "description": "Summarize component inventory by type and annotation coverage.",
        "inputSchema": {
            "type": "object",
            "properties": {"spec": {"type": "object"}},
            "required": ["spec"],
        },
    },
    {
        "name": "generate_preset_spec",
        "description": "Generate a starter declarative wireframe spec (dashboard, landing, settings, or docs).",
        "inputSchema": {
            "type": "object",
            "properties": {"preset": {"type": "string", "enum": list(_PRESETS)}},
            "required": ["preset"],
        },
    },
    {
        "name": "audit_wireframe_density",
        "description": "Compute grid coverage, whitespace ratio, and annotation score for a wireframe spec.",
        "inputSchema": {
            "type": "object",
            "properties": {"spec": {"type": "object"}},
            "required": ["spec"],
        },
    },
]


def _esc(val: Any) -> str:
    return html.escape(str(val), quote=True)


def _normalize_spec(spec: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(spec, dict):
        raise ValueError("spec must be an object")
    comps = spec.get("components")
    if not isinstance(comps, list) or not comps:
        raise ValueError("spec.components must be a non-empty list")
    cols = max(1, min(24, int(spec.get("columns", 12))))
    title = str(spec.get("title") or "UI Wireframe")
    norm: list[dict[str, Any]] = []
    for idx, raw in enumerate(comps):
        if not isinstance(raw, dict):
            raise ValueError(f"components[{idx}] must be an object")
        norm.append({
            "id": str(raw.get("id") or f"c{idx + 1}"),
            "type": str(raw.get("type") or "card").strip().lower(),
            "label": str(raw.get("label") or raw.get("type") or f"Block {idx + 1}"),
            "col": int(raw.get("col", 0)),
            "row": int(raw.get("row", 0)),
            "col_span": int(raw.get("col_span", 1)),
            "row_span": int(raw.get("row_span", 1)),
            "note": str(raw.get("note", "")).strip(),
        })
    return {"title": title, "columns": cols, "components": norm}


def validate_wireframe_spec(spec: dict[str, Any]) -> dict[str, Any]:
    """Validate component types, grid bounds, duplicate IDs, and overlaps."""
    norm = _normalize_spec(spec)
    cols = norm["columns"]
    issues: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    comps = norm["components"]

    for c in comps:
        if c["id"] in seen_ids:
            issues.append({"severity": "error", "code": "duplicate_id", "id": c["id"], "message": f"Duplicate id '{c['id']}'."})
        seen_ids.add(c["id"])
        if c["type"] not in _VALID_TYPES:
            issues.append({"severity": "error", "code": "invalid_type", "id": c["id"], "message": f"Unsupported type '{c['type']}'."})
        if c["col"] < 0 or c["row"] < 0 or c["col_span"] < 1 or c["row_span"] < 1:
            issues.append({"severity": "error", "code": "invalid_bounds", "id": c["id"], "message": "col/row must be >= 0 and spans >= 1."})
        if c["col"] + c["col_span"] > cols:
            issues.append({"severity": "error", "code": "column_overflow", "id": c["id"], "message": f"Exceeds {cols}-column grid."})

    for i in range(len(comps)):
        a = comps[i]
        for j in range(i + 1, len(comps)):
            b = comps[j]
            ox = a["col"] < b["col"] + b["col_span"] and a["col"] + a["col_span"] > b["col"]
            oy = a["row"] < b["row"] + b["row_span"] and a["row"] + a["row_span"] > b["row"]
            if ox and oy:
                issues.append({"severity": "error", "code": "overlap", "pair": [a["id"], b["id"]], "message": f"Blocks '{a['id']}' and '{b['id']}' overlap."})

    errors = sum(1 for i in issues if i["severity"] == "error")
    return {"valid": errors == 0, "component_count": len(comps), "error_count": errors, "issues": issues}


def generate_preset_spec(preset: str) -> dict[str, Any]:
    """Return a starter declarative wireframe spec."""
    key = (preset or "").strip().lower()
    if key not in _PRESETS:
        raise ValueError(f"Unsupported preset: {preset!r}. Expected one of {sorted(_PRESETS)}")
    return {"preset": key, "spec": json.loads(json.dumps(_PRESETS[key]))}


def count_components(spec: dict[str, Any]) -> dict[str, Any]:
    """Summarize widget counts by type and annotation coverage."""
    norm = _normalize_spec(spec)
    by_type: dict[str, int] = {}
    annotated = 0
    for c in norm["components"]:
        by_type[c["type"]] = by_type.get(c["type"], 0) + 1
        if c["note"]:
            annotated += 1
    return {
        "total": len(norm["components"]),
        "annotated_count": annotated,
        "by_type": by_type,
    }


def audit_wireframe_density(spec: dict[str, Any]) -> dict[str, Any]:
    """Compute grid cell coverage, whitespace ratio, and annotation score."""
    norm = _normalize_spec(spec)
    cols = norm["columns"]
    max_row = max(c["row"] + c["row_span"] for c in norm["components"])
    total_cells = max(1, cols * max_row)
    covered = sum(c["col_span"] * c["row_span"] for c in norm["components"])
    fill_ratio = min(1.0, covered / total_cells)
    annotated = sum(1 for c in norm["components"] if c["note"])
    ann_ratio = annotated / len(norm["components"])
    status = "crowded" if fill_ratio > 0.92 else ("sparse" if fill_ratio < 0.45 else "balanced")
    return {
        "grid_size": [cols, max_row],
        "fill_ratio": round(fill_ratio, 3),
        "whitespace_ratio": round(max(0.0, 1.0 - fill_ratio), 3),
        "annotation_coverage": round(ann_ratio, 3),
        "density_status": status,
    }


def compile_wireframe_svg(
    spec: dict[str, Any],
    theme: str = "light",
    width: int = 840,
    show_grid: bool = True,
    show_annotations: bool = True,
) -> dict[str, Any]:
    """Compile declarative JSON UI wireframe spec into an accessible SVG mockup."""
    t_key = (theme or "light").strip().lower()
    if t_key not in _THEMES:
        raise ValueError("theme must be 'light' or 'dark'")
    th = _THEMES[t_key]
    norm = _normalize_spec(spec)
    cols = norm["columns"]
    max_row = max(c["row"] + c["row_span"] for c in norm["components"])
    w = max(480, min(1800, int(width)))
    pad = 20
    top = 56
    gap = 10
    row_h = 56
    inner_w = w - pad * 2
    col_w = (inner_w - gap * (cols - 1)) / cols
    canvas_h = max_row * row_h + (max_row - 1) * gap + pad * 2
    h = top + canvas_h + 24

    parts = [
        f'<svg xmlns="{_SVG_NS}" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-labelledby="wf-title wf-desc" style="font-family:system-ui,sans-serif;background:{th["bg"]}">',
        f'<title id="wf-title">{_esc(norm["title"])}</title>',
        f'<desc id="wf-desc">UI wireframe with {len(norm["components"])} components on a {cols}-column grid.</desc>',
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="{th["bg"]}"/>',
        f'<text x="{pad}" y="32" fill="{th["text"]}" font-size="16" font-weight="700">{_esc(norm["title"])}</text>',
        f'<rect x="{pad}" y="{top}" width="{inner_w}" height="{canvas_h}" rx="8" fill="{th["canvas"]}" stroke="{th["stroke"]}" stroke-width="1"/>',
    ]
    if show_grid:
        for ci in range(cols):
            gx = pad + 10 + ci * (col_w + gap)
            parts.append(f'<rect x="{gx:.1f}" y="{top + pad}" width="{max(2.0, col_w - 20 / cols):.1f}" height="{canvas_h - pad * 2}" fill="{th["grid"]}" fill-opacity="0.28"/>')

    ox, oy = pad + 10, top + pad
    eff_w = inner_w - 20
    eff_col = (eff_w - gap * (cols - 1)) / cols
    for c in norm["components"]:
        bx = ox + c["col"] * (eff_col + gap)
        by = oy + c["row"] * (row_h + gap)
        bw = c["col_span"] * eff_col + max(0, c["col_span"] - 1) * gap
        bh = c["row_span"] * row_h + max(0, c["row_span"] - 1) * gap
        is_accent = c["type"] in ("button", "hero")
        stroke = th["accent"] if is_accent else th["stroke"]
        fill = th["accent"] if c["type"] == "button" else th["block"]
        fill_op = "0.22" if c["type"] == "button" else "1"
        tip = f"{c['label']} ({c['type']})" + (f" - {c['note']}" if c["note"] else "")
        parts.append(f'<g><title>{_esc(tip)}</title>')
        parts.append(f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bw:.1f}" height="{bh:.1f}" rx="6" fill="{fill}" fill-opacity="{fill_op}" stroke="{stroke}" stroke-width="1.3"/>')
        parts.append(f'<text x="{bx + 10:.1f}" y="{by + 20:.1f}" fill="{th["text"]}" font-size="11.5" font-weight="600">{_esc(c["label"])}</text>')
        parts.append(f'<text x="{bx + 10:.1f}" y="{by + 34:.1f}" fill="{th["muted"]}" font-size="9.5">{_esc(c["type"])}</text>')
        if c["type"] == "chart" and bh >= 90 and bw >= 100:
            py0 = by + bh - 18
            parts.append(f'<polyline points="{bx + 14:.1f},{py0:.1f} {bx + bw * 0.3:.1f},{py0 - 24:.1f} {bx + bw * 0.6:.1f},{py0 - 10:.1f} {bx + bw - 14:.1f},{py0 - 38:.1f}" fill="none" stroke="{th["accent"]}" stroke-width="2"/>')
        elif c["type"] == "table" and bh >= 90:
            for li in range(1, min(4, int(bh // 28))):
                ly = by + 40 + li * 20
                if ly < by + bh - 8:
                    parts.append(f'<line x1="{bx + 10:.1f}" y1="{ly:.1f}" x2="{bx + bw - 10:.1f}" y2="{ly:.1f}" stroke="{th["stroke"]}" stroke-opacity="0.5"/>')
        elif c["type"] == "form" and bh >= 90:
            for li in range(min(3, int((bh - 44) // 32))):
                fy = by + 44 + li * 30
                parts.append(f'<rect x="{bx + 12:.1f}" y="{fy:.1f}" width="{max(20.0, bw - 24):.1f}" height="20" rx="3" fill="{th["canvas"]}" stroke="{th["stroke"]}"/>')
        if show_annotations and c["note"]:
            parts.append(f'<circle cx="{bx + bw - 12:.1f}" cy="{by + 12:.1f}" r="5" fill="{th["note"]}"/>')
        parts.append("</g>")

    parts.append("</svg>")
    return {
        "title": norm["title"],
        "component_count": len(norm["components"]),
        "width": w,
        "height": h,
        "theme": t_key,
        "accessible": True,
        "svg": "\n".join(parts),
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool invocation."""
    payload = args or {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "validate_wireframe_spec":
            res = validate_wireframe_spec(payload["spec"])
        elif name == "compile_wireframe_svg":
            res = compile_wireframe_svg(
                payload["spec"],
                theme=str(payload.get("theme", "light")),
                width=int(payload.get("width", 840)),
                show_grid=bool(payload.get("show_grid", True)),
                show_annotations=bool(payload.get("show_annotations", True)),
            )
        elif name == "count_components":
            res = count_components(payload["spec"])
        elif name == "generate_preset_spec":
            res = generate_preset_spec(str(payload["preset"]))
        elif name == "audit_wireframe_density":
            res = audit_wireframe_density(payload["spec"])
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Declarative UI wireframe SVG compiler")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, payload)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
