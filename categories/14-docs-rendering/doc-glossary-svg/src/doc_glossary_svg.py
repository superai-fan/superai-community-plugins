"""Concept Map & Knowledge Graph SVG Builder (概念关系图谱与术语连线纯 SVG 引擎).

Pure Python 3.12 standard-library plugin providing:
- Concept node and labeled edge validation (duplicates, dangling refs, isolated terms)
- Deterministic layered graph layout grouped by semantic layer/domain
- Zero-CDN pure-SVG concept-map rendering with legends, arrows, and light/dark themes
- Mermaid flowchart export with group-based class styling
"""

from __future__ import annotations

import argparse
from collections import defaultdict, deque
import html
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-doc-glossary-svg"

_THEMES: dict[str, dict[str, Any]] = {
    "light": {
        "bg": "#ffffff",
        "text": "#0f172a",
        "muted": "#64748b",
        "edge": "#64748b",
        "edge_bg": "#ffffff",
        "groups": ["#1d4ed8", "#0f766e", "#b45309", "#7c3aed", "#be123c", "#0369a1"],
        "node_text": "#ffffff",
    },
    "dark": {
        "bg": "#0f172a",
        "text": "#f1f5f9",
        "muted": "#94a3b8",
        "edge": "#64748b",
        "edge_bg": "#0f172a",
        "groups": ["#38bdf8", "#2dd4bf", "#fbbf24", "#a78bfa", "#fb7185", "#60a5fa"],
        "node_text": "#0f172a",
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_concept_map",
        "description": "Validate concept nodes and relationship edges for duplicates, dangling refs, and orphans.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "concepts": {"type": "array", "items": {"type": "object"}},
                "edges": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["concepts"],
        },
    },
    {
        "name": "compute_concept_layout",
        "description": "Compute deterministic layered (x, y) coordinates for concept nodes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "concepts": {"type": "array", "items": {"type": "object"}},
                "edges": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["concepts"],
        },
    },
    {
        "name": "render_concept_map_svg",
        "description": "Render a zero-CDN pure-SVG concept map with group legend and edge labels.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "concepts": {"type": "array", "items": {"type": "object"}},
                "edges": {"type": "array", "items": {"type": "object"}},
                "title": {"type": "string", "default": "Concept Knowledge Map"},
                "theme": {"type": "string", "enum": ["light", "dark"], "default": "light"},
            },
            "required": ["concepts"],
        },
    },
    {
        "name": "render_concept_map_mermaid",
        "description": "Render the concept map as a styled Mermaid flowchart.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "concepts": {"type": "array", "items": {"type": "object"}},
                "edges": {"type": "array", "items": {"type": "object"}},
                "direction": {"type": "string", "enum": ["LR", "TD"], "default": "LR"},
            },
            "required": ["concepts"],
        },
    },
]


def _safe_id(raw: str) -> str:
    return re.sub(r"[^A-Za-z0-9_]", "_", raw.strip()) or "term"


def validate_concept_map(
    concepts: list[dict[str, Any]],
    edges: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Validate concept nodes and edges for duplicates, dangling links, and isolated terms."""
    if not isinstance(concepts, list) or not concepts:
        raise ValueError("concepts must be a non-empty list")

    edge_list = list(edges or [])
    errors: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []
    seen: set[str] = set()
    groups: set[str] = set()

    for idx, c in enumerate(concepts, start=1):
        cid = str(c.get("id", "")).strip()
        if not cid:
            errors.append({"code": "MISSING_ID", "message": f"Concept #{idx} missing 'id'."})
            continue
        if cid in seen:
            errors.append({"code": "DUPLICATE_ID", "message": f"Duplicate concept id '{cid}'."})
        seen.add(cid)
        if not str(c.get("label", "")).strip():
            warnings.append({"code": "MISSING_LABEL", "message": f"Concept '{cid}' lacks display label."})
        groups.add(str(c.get("group", "general")).strip() or "general")

    connected: set[str] = set()
    for e_idx, e in enumerate(edge_list, start=1):
        src = str(e.get("from", "")).strip()
        dst = str(e.get("to", "")).strip()
        if src not in seen:
            errors.append({"code": "DANGLING_SOURCE", "message": f"Edge #{e_idx} unknown source '{src}'."})
        if dst not in seen:
            errors.append({"code": "DANGLING_TARGET", "message": f"Edge #{e_idx} unknown target '{dst}'."})
        if src == dst and src:
            warnings.append({"code": "SELF_EDGE", "message": f"Edge #{e_idx} links '{src}' to itself."})
        connected.add(src)
        connected.add(dst)
        if not str(e.get("relation", "")).strip():
            warnings.append({"code": "UNLABELED_EDGE", "message": f"Edge #{e_idx} has no relation label."})

    isolated = sorted(cid for cid in seen if cid not in connected)
    if isolated and len(seen) > 1:
        for iso in isolated:
            warnings.append({"code": "ISOLATED_CONCEPT", "message": f"Concept '{iso}' has no connections."})

    return {
        "valid": len(errors) == 0,
        "concept_count": len(seen),
        "edge_count": len(edge_list),
        "group_count": len(groups),
        "groups": sorted(groups),
        "isolated_concepts": isolated,
        "error_count": len(errors),
        "warning_count": len(warnings),
        "errors": errors,
        "warnings": warnings,
    }


def compute_concept_layout(
    concepts: list[dict[str, Any]],
    edges: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Compute deterministic layered coordinates for concept map nodes."""
    validation = validate_concept_map(concepts, edges=edges)
    edge_list = list(edges or [])

    nodes_by_id = {str(c["id"]).strip(): c for c in concepts if str(c.get("id", "")).strip()}
    node_ids = list(nodes_by_id.keys())
    adj: dict[str, list[str]] = defaultdict(list)
    indeg: dict[str, int] = {nid: 0 for nid in node_ids}

    valid_edges: list[dict[str, str]] = []
    for e in edge_list:
        src = str(e.get("from", "")).strip()
        dst = str(e.get("to", "")).strip()
        if src in nodes_by_id and dst in nodes_by_id and src != dst:
            adj[src].append(dst)
            indeg[dst] += 1
            valid_edges.append({"from": src, "to": dst, "relation": str(e.get("relation", "")).strip()})

    # Assign BFS layers starting from zero in-degree roots
    layer_of: dict[str, int] = {}
    q = deque(nid for nid in node_ids if indeg[nid] == 0)
    if not q and node_ids:
        q.append(node_ids[0])
    while q:
        u = q.popleft()
        cur_lv = layer_of.get(u, 0)
        layer_of[u] = cur_lv
        for v in adj.get(u, []):
            if v not in layer_of:
                layer_of[v] = cur_lv + 1
                q.append(v)
    for nid in node_ids:
        layer_of.setdefault(nid, 0)

    layers: dict[int, list[str]] = defaultdict(list)
    for nid in node_ids:
        layers[layer_of[nid]].append(nid)

    max_lv = max(layers.keys()) if layers else 0
    max_rows = max((len(v) for v in layers.values()), default=1)
    node_w, node_h = 166, 46
    gap_x, gap_y = 92, 42
    pad_x, pad_top, pad_bottom = 44, 74, 54

    svg_w = max(420, pad_x * 2 + (max_lv + 1) * node_w + max_lv * gap_x)
    content_h = max_rows * node_h + max(0, max_rows - 1) * gap_y
    svg_h = max(240, pad_top + content_h + pad_bottom)

    placed: list[dict[str, Any]] = []
    for lv in range(max_lv + 1):
        group_ids = layers.get(lv, [])
        col_h = len(group_ids) * node_h + max(0, len(group_ids) - 1) * gap_y
        start_y = pad_top + (content_h - col_h) / 2
        x = pad_x + lv * (node_w + gap_x)
        for r_idx, nid in enumerate(group_ids):
            c = nodes_by_id[nid]
            y = start_y + r_idx * (node_h + gap_y)
            placed.append(
                {
                    "id": nid,
                    "label": str(c.get("label") or nid).strip(),
                    "group": str(c.get("group", "general")).strip() or "general",
                    "layer": lv,
                    "x": round(x, 1),
                    "y": round(y, 1),
                    "cx": round(x + node_w / 2, 1),
                    "cy": round(y + node_h / 2, 1),
                    "width": node_w,
                    "height": node_h,
                }
            )

    return {
        "valid": validation["valid"],
        "node_count": len(placed),
        "edge_count": len(valid_edges),
        "groups": validation["groups"],
        "width": svg_w,
        "height": svg_h,
        "nodes": placed,
        "edges": valid_edges,
    }


def render_concept_map_svg(
    concepts: list[dict[str, Any]],
    edges: list[dict[str, Any]] | None = None,
    title: str = "Concept Knowledge Map",
    theme: str = "light",
) -> dict[str, Any]:
    """Render a zero-CDN pure-SVG concept map with group legend and labeled edges."""
    if theme not in _THEMES:
        raise ValueError(f"Unsupported theme: {theme}")
    pal = _THEMES[theme]
    layout = compute_concept_layout(concepts, edges=edges)
    by_id = {n["id"]: n for n in layout["nodes"]}
    group_colors = {g: pal["groups"][i % len(pal["groups"])] for i, g in enumerate(layout["groups"])}

    w, h = layout["width"], layout["height"]
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" '
        f'role="img" aria-label="{html.escape(title)}" font-family="Segoe UI, PingFang SC, sans-serif">',
        f"<title>{html.escape(title)}</title>",
        "<defs>",
        f'<marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">'
        f'<path d="M 0 1 L 10 5 L 0 9 z" fill="{pal["edge"]}"/></marker>',
        "</defs>",
        f'<rect width="{w}" height="{h}" rx="8" fill="{pal["bg"]}"/>',
        f'<text x="28" y="36" font-size="18" font-weight="700" fill="{pal["text"]}">{html.escape(title)}</text>',
    ]

    for e in layout["edges"]:
        s = by_id[e["from"]]
        t = by_id[e["to"]]
        x1 = s["x"] + s["width"] if t["cx"] >= s["cx"] else s["x"]
        y1 = s["cy"]
        x2 = t["x"] if t["cx"] >= s["cx"] else t["x"] + t["width"]
        y2 = t["cy"]
        mx = (x1 + x2) / 2
        parts.append(
            f'<path d="M {x1:.1f} {y1:.1f} C {mx:.1f} {y1:.1f}, {mx:.1f} {y2:.1f}, {x2:.1f} {y2:.1f}" '
            f'fill="none" stroke="{pal["edge"]}" stroke-width="1.5" marker-end="url(#arrow)"/>'
        )
        if e["relation"]:
            my = (y1 + y2) / 2
            lbl = html.escape(e["relation"][:18])
            bw = max(44, len(e["relation"][:18]) * 6.5 + 8)
            parts.append(f'<rect x="{mx - bw / 2:.1f}" y="{my - 9:.1f}" width="{bw:.1f}" height="16" rx="4" fill="{pal["edge_bg"]}"/>')
            parts.append(f'<text x="{mx:.1f}" y="{my + 3:.1f}" text-anchor="middle" font-size="9.5" fill="{pal["muted"]}">{lbl}</text>')

    for n in layout["nodes"]:
        color = group_colors[n["group"]]
        parts.append(f'<rect x="{n["x"]:.1f}" y="{n["y"]:.1f}" width="{n["width"]}" height="{n["height"]}" rx="23" fill="{color}"/>')
        parts.append(
            f'<text x="{n["cx"]:.1f}" y="{n["cy"] + 4.5:.1f}" text-anchor="middle" font-size="12" font-weight="600" '
            f'fill="{pal["node_text"]}">{html.escape(n["label"][:20])}</text>'
        )

    # Legend strip at bottom
    lx = 28.0
    ly = h - 18.0
    for grp, col in group_colors.items():
        parts.append(f'<circle cx="{lx + 6:.1f}" cy="{ly - 4:.1f}" r="5" fill="{col}"/>')
        parts.append(f'<text x="{lx + 16:.1f}" y="{ly:.1f}" font-size="11" fill="{pal["muted"]}">{html.escape(grp)}</text>')
        lx += 30 + max(42, len(grp) * 7.2)

    parts.append("</svg>")
    svg = "\n".join(parts)
    return {
        "theme": theme,
        "node_count": layout["node_count"],
        "edge_count": layout["edge_count"],
        "svg_bytes": len(svg.encode("utf-8")),
        "svg": svg,
    }


def render_concept_map_mermaid(
    concepts: list[dict[str, Any]],
    edges: list[dict[str, Any]] | None = None,
    direction: str = "LR",
) -> dict[str, Any]:
    """Export the concept map as a styled Mermaid flowchart."""
    if direction not in ("LR", "TD"):
        raise ValueError(f"Unsupported direction: {direction}")
    validation = validate_concept_map(concepts, edges=edges)
    lines = [f"flowchart {direction}"]
    palette = ["#dbeafe", "#dcfce7", "#fef3c7", "#f3e8ff", "#ffe4e6"]
    for idx, grp in enumerate(validation["groups"]):
        col = palette[idx % len(palette)]
        lines.append(f"  classDef grp_{_safe_id(grp)} fill:{col},stroke:#475569,color:#0f172a")
    for c in concepts:
        cid = _safe_id(str(c.get("id", "")))
        lbl = str(c.get("label") or cid).replace('"', "'")
        grp = _safe_id(str(c.get("group", "general")))
        lines.append(f'  {cid}["{lbl}"]:::grp_{grp}')
    for e in edges or []:
        src = _safe_id(str(e.get("from", "")))
        dst = _safe_id(str(e.get("to", "")))
        rel = str(e.get("relation", "")).replace('"', "'")
        if rel:
            lines.append(f'  {src} -->|"{rel}"| {dst}')
        else:
            lines.append(f"  {src} --> {dst}")
    return {"valid": validation["valid"], "mermaid": "\n".join(lines)}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations by name."""
    args = arguments or {}
    if name == "validate_concept_map":
        return validate_concept_map(concepts=args.get("concepts", []), edges=args.get("edges"))
    if name == "compute_concept_layout":
        return compute_concept_layout(concepts=args.get("concepts", []), edges=args.get("edges"))
    if name == "render_concept_map_svg":
        return render_concept_map_svg(
            concepts=args.get("concepts", []),
            edges=args.get("edges"),
            title=args.get("title", "Concept Knowledge Map"),
            theme=args.get("theme", "light"),
        )
    if name == "render_concept_map_mermaid":
        return render_concept_map_mermaid(
            concepts=args.get("concepts", []),
            edges=args.get("edges"),
            direction=args.get("direction", "LR"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="Concept Map & Knowledge Graph SVG Builder CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string.")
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
