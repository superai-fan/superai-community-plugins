"""Pure-SVG 2/3-set Venn diagram and accessible feature comparison matrix engine."""

from __future__ import annotations

import argparse
import html
import json
import sys
from typing import Any

PLUGIN_ID = "superai-svg-venn-matrix"

_THEMES: dict[str, dict[str, Any]] = {
    "light": {
        "bg": "#ffffff",
        "text": "#0f172a",
        "muted": "#475569",
        "grid": "#cbd5e1",
        "row_alt": "#f8fafc",
        "yes": "#15803d",
        "partial": "#b45309",
        "no": "#b91c1c",
        "circles": ["#3b82f6", "#10b981", "#f59e0b"],
    },
    "dark": {
        "bg": "#0f172a",
        "text": "#f8fafc",
        "muted": "#94a3b8",
        "grid": "#334155",
        "row_alt": "#1e293b",
        "yes": "#86efac",
        "partial": "#fcd34d",
        "no": "#fca5a5",
        "circles": ["#60a5fa", "#34d399", "#fbbf24"],
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_venn_regions",
        "description": "Compute disjoint intersection regions and Jaccard similarity for 2 or 3 named sets.",
        "inputSchema": {
            "type": "object",
            "properties": {"sets": {"type": "object"}},
            "required": ["sets"],
        },
    },
    {
        "name": "render_venn_svg",
        "description": "Render a zero-CDN 2-set or 3-set Venn diagram SVG with region counts and legends.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sets": {"type": "object"},
                "title": {"type": "string"},
                "theme": {"type": "string", "enum": ["light", "dark"]},
            },
            "required": ["sets"],
        },
    },
    {
        "name": "render_feature_matrix_svg",
        "description": "Render a check/cross/partial feature comparison matrix as pure SVG.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "columns": {"type": "array", "items": {"type": "string"}},
                "rows": {"type": "array", "items": {"type": "object"}},
                "title": {"type": "string"},
                "theme": {"type": "string", "enum": ["light", "dark"]},
            },
            "required": ["columns", "rows"],
        },
    },
    {
        "name": "render_feature_matrix_html",
        "description": "Render an accessible zero-CDN HTML table for a product feature comparison matrix.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "columns": {"type": "array", "items": {"type": "string"}},
                "rows": {"type": "array", "items": {"type": "object"}},
                "title": {"type": "string"},
            },
            "required": ["columns", "rows"],
        },
    },
]


def _normalize_sets(sets: dict[str, list[Any]]) -> list[tuple[str, set[str]]]:
    if not isinstance(sets, dict) or len(sets) not in (2, 3):
        raise ValueError("sets must be a dict with 2 or 3 named sets")
    norm: list[tuple[str, set[str]]] = []
    for k, vals in sets.items():
        if not isinstance(vals, list):
            raise ValueError(f"set '{k}' values must be a list")
        norm.append((str(k).strip(), {str(v) for v in vals}))
    return norm


def _cell_state(val: Any) -> tuple[str, str]:
    if val is True:
        return "yes", "✓"
    if val is False or val is None:
        return "no", "✗"
    s = str(val).strip().lower()
    if s in ("yes", "true", "full", "y", "1"):
        return "yes", "✓"
    if s in ("partial", "limited", "beta", "addon", "optional", "~"):
        return "partial", "◐"
    if s in ("no", "false", "n", "0", ""):
        return "no", "✗"
    return "partial", str(val).strip()[:10]


def compute_venn_regions(sets: dict[str, list[Any]]) -> dict[str, Any]:
    """Compute disjoint region counts and overall Jaccard similarity."""
    items = _normalize_sets(sets)
    if len(items) == 2:
        (n1, s1), (n2, s2) = items
        only_1 = sorted(s1 - s2)
        only_2 = sorted(s2 - s1)
        both = sorted(s1 & s2)
        union = s1 | s2
        jaccard = round(len(both) / len(union), 4) if union else 1.0
        return {
            "set_count": 2,
            "labels": [n1, n2],
            "union_count": len(union),
            "jaccard": jaccard,
            "regions": {
                n1: only_1,
                n2: only_2,
                f"{n1}&{n2}": both,
            },
            "counts": {
                n1: len(only_1),
                n2: len(only_2),
                f"{n1}&{n2}": len(both),
            },
        }

    (n1, s1), (n2, s2), (n3, s3) = items
    regions = {
        n1: sorted(s1 - s2 - s3),
        n2: sorted(s2 - s1 - s3),
        n3: sorted(s3 - s1 - s2),
        f"{n1}&{n2}": sorted((s1 & s2) - s3),
        f"{n1}&{n3}": sorted((s1 & s3) - s2),
        f"{n2}&{n3}": sorted((s2 & s3) - s1),
        f"{n1}&{n2}&{n3}": sorted(s1 & s2 & s3),
    }
    union = s1 | s2 | s3
    inter_all = s1 & s2 & s3
    jaccard = round(len(inter_all) / len(union), 4) if union else 1.0
    return {
        "set_count": 3,
        "labels": [n1, n2, n3],
        "union_count": len(union),
        "jaccard": jaccard,
        "regions": regions,
        "counts": {k: len(v) for k, v in regions.items()},
    }


def render_venn_svg(
    sets: dict[str, list[Any]],
    title: str = "Set Overlap (Venn Diagram)",
    theme: str = "light",
) -> dict[str, Any]:
    """Render a zero-CDN 2-set or 3-set Venn diagram SVG."""
    if theme not in _THEMES:
        raise ValueError(f"Unsupported theme: {theme}")
    info = compute_venn_regions(sets)
    pal = _THEMES[theme]
    colors = pal["circles"]
    esc = html.escape
    labels = info["labels"]
    counts = info["counts"]

    if info["set_count"] == 2:
        width, height = 560, 340
        n1, n2 = labels
        parts = [
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="{esc(title)}">',
            f'<rect width="{width}" height="{height}" rx="12" fill="{pal["bg"]}"/>',
            f'<text x="{width // 2}" y="32" text-anchor="middle" font-family="system-ui, sans-serif" font-size="17" font-weight="700" fill="{pal["text"]}">{esc(title)}</text>',
            f'<circle cx="220" cy="180" r="105" fill="{colors[0]}" fill-opacity="0.32" stroke="{colors[0]}" stroke-width="2.5"/>',
            f'<circle cx="340" cy="180" r="105" fill="{colors[1]}" fill-opacity="0.32" stroke="{colors[1]}" stroke-width="2.5"/>',
            f'<text x="175" y="185" text-anchor="middle" font-family="system-ui, sans-serif" font-size="22" font-weight="700" fill="{pal["text"]}">{counts[n1]}</text>',
            f'<text x="280" y="185" text-anchor="middle" font-family="system-ui, sans-serif" font-size="22" font-weight="700" fill="{pal["text"]}">{counts[f"{n1}&{n2}"]}</text>',
            f'<text x="385" y="185" text-anchor="middle" font-family="system-ui, sans-serif" font-size="22" font-weight="700" fill="{pal["text"]}">{counts[n2]}</text>',
            f'<text x="180" y="312" text-anchor="middle" font-family="system-ui, sans-serif" font-size="13" font-weight="600" fill="{colors[0]}">{esc(n1)}</text>',
            f'<text x="380" y="312" text-anchor="middle" font-family="system-ui, sans-serif" font-size="13" font-weight="600" fill="{colors[1]}">{esc(n2)}</text>',
            "</svg>",
        ]
    else:
        width, height = 580, 420
        n1, n2, n3 = labels
        parts = [
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="{esc(title)}">',
            f'<rect width="{width}" height="{height}" rx="12" fill="{pal["bg"]}"/>',
            f'<text x="{width // 2}" y="32" text-anchor="middle" font-family="system-ui, sans-serif" font-size="17" font-weight="700" fill="{pal["text"]}">{esc(title)}</text>',
            f'<circle cx="240" cy="185" r="102" fill="{colors[0]}" fill-opacity="0.28" stroke="{colors[0]}" stroke-width="2.5"/>',
            f'<circle cx="340" cy="185" r="102" fill="{colors[1]}" fill-opacity="0.28" stroke="{colors[1]}" stroke-width="2.5"/>',
            f'<circle cx="290" cy="272" r="102" fill="{colors[2]}" fill-opacity="0.28" stroke="{colors[2]}" stroke-width="2.5"/>',
            f'<text x="200" y="160" text-anchor="middle" font-family="system-ui, sans-serif" font-size="18" font-weight="700" fill="{pal["text"]}">{counts[n1]}</text>',
            f'<text x="380" y="160" text-anchor="middle" font-family="system-ui, sans-serif" font-size="18" font-weight="700" fill="{pal["text"]}">{counts[n2]}</text>',
            f'<text x="290" y="330" text-anchor="middle" font-family="system-ui, sans-serif" font-size="18" font-weight="700" fill="{pal["text"]}">{counts[n3]}</text>',
            f'<text x="290" y="155" text-anchor="middle" font-family="system-ui, sans-serif" font-size="16" font-weight="700" fill="{pal["text"]}">{counts[f"{n1}&{n2}"]}</text>',
            f'<text x="232" y="255" text-anchor="middle" font-family="system-ui, sans-serif" font-size="16" font-weight="700" fill="{pal["text"]}">{counts[f"{n1}&{n3}"]}</text>',
            f'<text x="348" y="255" text-anchor="middle" font-family="system-ui, sans-serif" font-size="16" font-weight="700" fill="{pal["text"]}">{counts[f"{n2}&{n3}"]}</text>',
            f'<text x="290" y="218" text-anchor="middle" font-family="system-ui, sans-serif" font-size="19" font-weight="700" fill="{pal["text"]}">{counts[f"{n1}&{n2}&{n3}"]}</text>',
            f'<text x="145" y="76" font-family="system-ui, sans-serif" font-size="12" font-weight="600" fill="{colors[0]}">{esc(n1)}</text>',
            f'<text x="415" y="76" text-anchor="end" font-family="system-ui, sans-serif" font-size="12" font-weight="600" fill="{colors[1]}">{esc(n2)}</text>',
            f'<text x="290" y="402" text-anchor="middle" font-family="system-ui, sans-serif" font-size="12" font-weight="600" fill="{colors[2]}">{esc(n3)}</text>',
            "</svg>",
        ]

    return {
        "width": width,
        "height": height,
        "set_count": info["set_count"],
        "union_count": info["union_count"],
        "svg": "\n".join(parts),
    }


def render_feature_matrix_svg(
    columns: list[str],
    rows: list[dict[str, Any]],
    title: str = "Feature Comparison Matrix",
    theme: str = "light",
) -> dict[str, Any]:
    """Render a check/cross/partial feature comparison grid in pure SVG."""
    if theme not in _THEMES:
        raise ValueError(f"Unsupported theme: {theme}")
    if not columns or not isinstance(columns, list):
        raise ValueError("columns must be a non-empty list")
    if not isinstance(rows, list):
        raise ValueError("rows must be a list")
    pal = _THEMES[theme]
    esc = html.escape

    label_w = 210
    col_w = 110
    row_h = 34
    head_h = 40
    top_y = 54
    width = 24 + label_w + len(columns) * col_w + 24
    height = top_y + head_h + len(rows) * row_h + 24

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="{esc(title)}">',
        f'<rect width="{width}" height="{height}" rx="12" fill="{pal["bg"]}"/>',
        f'<text x="24" y="34" font-family="system-ui, sans-serif" font-size="17" font-weight="700" fill="{pal["text"]}">{esc(title)}</text>',
        f'<text x="34" y="{top_y + 25}" font-family="system-ui, sans-serif" font-size="12" font-weight="700" fill="{pal["muted"]}">Feature</text>',
    ]
    for ci, col in enumerate(columns):
        cx = 24 + label_w + ci * col_w + col_w / 2
        parts.append(
            f'<text x="{cx:.0f}" y="{top_y + 25}" text-anchor="middle" font-family="system-ui, sans-serif" '
            f'font-size="12" font-weight="700" fill="{pal["text"]}">{esc(str(col)[:14])}</text>'
        )

    for ri, row in enumerate(rows):
        ry = top_y + head_h + ri * row_h
        if ri % 2 == 0:
            parts.append(
                f'<rect x="24" y="{ry}" width="{width - 48}" height="{row_h}" fill="{pal["row_alt"]}"/>'
            )
        fname = str(row.get("feature") or f"Feature {ri + 1}")
        parts.append(
            f'<text x="34" y="{ry + 21}" font-family="system-ui, sans-serif" font-size="12" fill="{pal["text"]}">{esc(fname[:26])}</text>'
        )
        vals = row.get("values") or {}
        for ci, col in enumerate(columns):
            state, glyph = _cell_state(vals.get(col))
            color = pal[state]
            cx = 24 + label_w + ci * col_w + col_w / 2
            parts.append(
                f'<text x="{cx:.0f}" y="{ry + 21}" text-anchor="middle" font-family="system-ui, sans-serif" '
                f'font-size="14" font-weight="700" fill="{color}">{esc(glyph)}</text>'
            )

    parts.append("</svg>")
    return {"width": width, "height": height, "row_count": len(rows), "svg": "\n".join(parts)}


def render_feature_matrix_html(
    columns: list[str],
    rows: list[dict[str, Any]],
    title: str = "Feature Comparison Matrix",
) -> dict[str, Any]:
    """Emit an accessible zero-CDN HTML comparison table."""
    if not columns or not isinstance(columns, list):
        raise ValueError("columns must be a non-empty list")
    esc = html.escape
    parts = [
        '<section style="font-family:system-ui,sans-serif;overflow-x:auto">',
        f'<table aria-label="{esc(title)}" style="border-collapse:collapse;width:100%;font-size:13px">',
        f'<caption style="text-align:left;font-weight:700;font-size:15px;margin-bottom:8px">{esc(title)}</caption>',
        '<thead><tr><th scope="col" style="text-align:left;padding:8px;border-bottom:2px solid #cbd5e1">Feature</th>',
    ]
    for col in columns:
        parts.append(f'<th scope="col" style="text-align:center;padding:8px;border-bottom:2px solid #cbd5e1">{esc(str(col))}</th>')
    parts.append("</tr></thead><tbody>")
    for row in rows:
        fname = str(row.get("feature") or "")
        vals = row.get("values") or {}
        parts.append(f'<tr><th scope="row" style="text-align:left;padding:8px;border-bottom:1px solid #e2e8f0">{esc(fname)}</th>')
        for col in columns:
            state, glyph = _cell_state(vals.get(col))
            color = {"yes": "#15803d", "partial": "#b45309", "no": "#b91c1c"}[state]
            parts.append(
                f'<td style="text-align:center;padding:8px;border-bottom:1px solid #e2e8f0;color:{color};font-weight:700" '
                f'aria-label="{esc(state)}">{esc(glyph)}</td>'
            )
        parts.append("</tr>")
    parts.append("</tbody></table></section>")
    return {"row_count": len(rows), "html": "".join(parts)}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations."""
    args = arguments or {}
    if name == "compute_venn_regions":
        return compute_venn_regions(args.get("sets"))
    if name == "render_venn_svg":
        return render_venn_svg(args.get("sets"), title=str(args.get("title", "Set Overlap (Venn Diagram)")), theme=str(args.get("theme", "light")))
    if name == "render_feature_matrix_svg":
        return render_feature_matrix_svg(
            args.get("columns", []),
            args.get("rows", []),
            title=str(args.get("title", "Feature Comparison Matrix")),
            theme=str(args.get("theme", "light")),
        )
    if name == "render_feature_matrix_html":
        return render_feature_matrix_html(
            args.get("columns", []),
            args.get("rows", []),
            title=str(args.get("title", "Feature Comparison Matrix")),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Venn & feature-matrix SVG lab CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specs as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments payload")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps(TOOL_SPEC, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Specify --list-tools or --tool <name>")
    payload = json.loads(ns.args)
    print(json.dumps(handle_tool_call(ns.tool, payload), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
