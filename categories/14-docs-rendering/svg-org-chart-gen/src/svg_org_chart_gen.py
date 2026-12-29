"""Team & Service Ownership Tree SVG Engine (组织与服务归属树状图纯 SVG 引擎).

Pure Python 3.12 standard-library plugin providing:
- Tidy recursive leaf-packing hierarchical tree layout
- Span-of-control, depth, duplicate-ID, and missing-role auditing
- Zero-CDN pure-SVG org/service-ownership chart rendering (light/dark themes)
- Indented Markdown tree outline export
"""

from __future__ import annotations

import argparse
import html
import json
import sys
from typing import Any

PLUGIN_ID = "superai-svg-org-chart-gen"

_THEMES: dict[str, dict[str, Any]] = {
    "light": {
        "bg": "#f8fafc",
        "text": "#0f172a",
        "muted": "#64748b",
        "link": "#94a3b8",
        "levels": [
            ("#163a5f", "#0f2740", "#ffffff"),
            ("#1d4ed8", "#1e40af", "#ffffff"),
            ("#0f766e", "#115e59", "#ffffff"),
            ("#ffffff", "#94a3b8", "#0f172a"),
        ],
    },
    "dark": {
        "bg": "#0b1120",
        "text": "#f1f5f9",
        "muted": "#94a3b8",
        "link": "#475569",
        "levels": [
            ("#1e3a8a", "#60a5fa", "#f8fafc"),
            ("#0369a1", "#38bdf8", "#f8fafc"),
            ("#0f766e", "#2dd4bf", "#f8fafc"),
            ("#1e293b", "#64748b", "#f1f5f9"),
        ],
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_tree_layout",
        "description": "Compute tidy non-overlapping (x, y) coordinates for an org/ownership tree.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "root": {"type": "object"},
                "node_width": {"type": "integer", "default": 170},
                "node_height": {"type": "integer", "default": 62},
                "gap_x": {"type": "integer", "default": 28},
                "gap_y": {"type": "integer", "default": 54},
            },
            "required": ["root"],
        },
    },
    {
        "name": "audit_org_tree",
        "description": "Audit tree depth, span of control, duplicate IDs, and missing roles.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "root": {"type": "object"},
                "max_span": {"type": "integer", "default": 8},
                "max_depth": {"type": "integer", "default": 5},
            },
            "required": ["root"],
        },
    },
    {
        "name": "render_org_chart_svg",
        "description": "Render a zero-CDN pure-SVG org or service-ownership tree diagram.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "root": {"type": "object"},
                "title": {"type": "string", "default": "Organization & Ownership Chart"},
                "theme": {"type": "string", "enum": ["light", "dark"], "default": "light"},
            },
            "required": ["root"],
        },
    },
    {
        "name": "render_org_markdown",
        "description": "Render an indented Markdown tree outline with subtree counts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "root": {"type": "object"},
                "title": {"type": "string", "default": "Organization Outline"},
            },
            "required": ["root"],
        },
    },
]


def _subtree_size(node: dict[str, Any]) -> int:
    children = node.get("children") or []
    return 1 + sum(_subtree_size(c) for c in children)


def compute_tree_layout(
    root: dict[str, Any],
    node_width: int = 170,
    node_height: int = 62,
    gap_x: int = 28,
    gap_y: int = 54,
) -> dict[str, Any]:
    """Compute tidy non-overlapping hierarchical coordinates for a tree JSON."""
    if not isinstance(root, dict) or not str(root.get("name", "")).strip():
        raise ValueError("root must be a dict with a non-empty 'name'")

    pad_x = 32
    pad_top = 68
    slot_w = node_width + gap_x
    next_leaf_idx = 0
    nodes: list[dict[str, Any]] = []
    edges: list[dict[str, Any]] = []
    max_depth = 0
    counter = 0

    def _place(node: dict[str, Any], depth: int, parent_key: str | None) -> float:
        nonlocal next_leaf_idx, max_depth, counter
        counter += 1
        key = str(node.get("id") or f"n{counter}").strip()
        max_depth = max(max_depth, depth)
        children = [c for c in (node.get("children") or []) if isinstance(c, dict)]

        if not children:
            cx = pad_x + next_leaf_idx * slot_w + node_width / 2
            next_leaf_idx += 1
        else:
            child_xs = [_place(c, depth + 1, key) for c in children]
            cx = (min(child_xs) + max(child_xs)) / 2

        cy = pad_top + depth * (node_height + gap_y) + node_height / 2
        x = cx - node_width / 2
        y = cy - node_height / 2
        nodes.append(
            {
                "key": key,
                "name": str(node.get("name", key)).strip(),
                "role": str(node.get("role", "")).strip(),
                "depth": depth,
                "direct_children": len(children),
                "subtree_size": _subtree_size(node),
                "x": round(x, 1),
                "y": round(y, 1),
                "cx": round(cx, 1),
                "cy": round(cy, 1),
                "width": node_width,
                "height": node_height,
            }
        )
        if parent_key is not None:
            edges.append({"parent": parent_key, "child": key})
        return cx

    _place(root, 0, None)
    svg_w = max(360, int(pad_x * 2 + max(1, next_leaf_idx) * slot_w - gap_x))
    svg_h = max(200, int(pad_top + (max_depth + 1) * node_height + max_depth * gap_y + 36))
    return {
        "node_count": len(nodes),
        "leaf_count": next_leaf_idx,
        "max_depth": max_depth,
        "width": svg_w,
        "height": svg_h,
        "nodes": nodes,
        "edges": edges,
    }


def audit_org_tree(
    root: dict[str, Any],
    max_span: int = 8,
    max_depth: int = 5,
) -> dict[str, Any]:
    """Audit org/ownership tree for depth, span of control, duplicates, and missing roles."""
    if not isinstance(root, dict) or not str(root.get("name", "")).strip():
        raise ValueError("root must be a dict with a non-empty 'name'")

    findings: list[dict[str, str]] = []
    seen_ids: set[str] = set()
    total_nodes = 0
    max_seen_span = 0
    max_seen_depth = 0

    def _walk(node: dict[str, Any], depth: int) -> None:
        nonlocal total_nodes, max_seen_span, max_seen_depth
        total_nodes += 1
        max_seen_depth = max(max_seen_depth, depth)
        nid = str(node.get("id", "")).strip()
        name = str(node.get("name", nid or "Unnamed")).strip()
        if nid:
            if nid in seen_ids:
                findings.append({"node": name, "severity": "error", "code": "DUPLICATE_ID", "message": f"Duplicate node id '{nid}'."})
            seen_ids.add(nid)
        if not str(node.get("role", "")).strip():
            findings.append({"node": name, "severity": "info", "code": "MISSING_ROLE", "message": f"Node '{name}' lacks a 'role' label."})
        children = [c for c in (node.get("children") or []) if isinstance(c, dict)]
        max_seen_span = max(max_seen_span, len(children))
        if len(children) > max_span:
            findings.append({"node": name, "severity": "warning", "code": "WIDE_SPAN", "message": f"'{name}' has {len(children)} direct reports (limit {max_span})."})
        if len(children) == 1 and (children[0].get("children") or []):
            findings.append({"node": name, "severity": "info", "code": "SINGLE_CHILD_LAYER", "message": f"'{name}' adds an intermediate single-child layer."})
        if depth > max_depth:
            findings.append({"node": name, "severity": "warning", "code": "DEEP_HIERARCHY", "message": f"'{name}' is at depth {depth} (limit {max_depth})."})
        for c in children:
            _walk(c, depth + 1)

    _walk(root, 0)
    return {
        "valid": not any(f["severity"] == "error" for f in findings),
        "node_count": total_nodes,
        "max_depth": max_seen_depth,
        "max_span": max_seen_span,
        "finding_count": len(findings),
        "findings": findings,
    }


def render_org_chart_svg(
    root: dict[str, Any],
    title: str = "Organization & Ownership Chart",
    theme: str = "light",
) -> dict[str, Any]:
    """Render a zero-CDN pure-SVG org/service-ownership tree chart."""
    if theme not in _THEMES:
        raise ValueError(f"Unsupported theme: {theme}")
    pal = _THEMES[theme]
    layout = compute_tree_layout(root)
    by_key = {n["key"]: n for n in layout["nodes"]}

    w, h = layout["width"], layout["height"]
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" '
        f'role="img" aria-label="{html.escape(title)}" font-family="Segoe UI, PingFang SC, sans-serif">',
        f"<title>{html.escape(title)}</title>",
        f'<rect width="{w}" height="{h}" rx="8" fill="{pal["bg"]}"/>',
        f'<text x="32" y="36" font-size="18" font-weight="700" fill="{pal["text"]}">{html.escape(title)}</text>',
    ]

    for edge in layout["edges"]:
        p = by_key[edge["parent"]]
        c = by_key[edge["child"]]
        x1, y1 = p["cx"], p["y"] + p["height"]
        x2, y2 = c["cx"], c["y"]
        mid_y = (y1 + y2) / 2
        parts.append(
            f'<path d="M {x1:.1f} {y1:.1f} L {x1:.1f} {mid_y:.1f} L {x2:.1f} {mid_y:.1f} L {x2:.1f} {y2:.1f}" '
            f'fill="none" stroke="{pal["link"]}" stroke-width="1.6"/>'
        )

    levels = pal["levels"]
    for n in layout["nodes"]:
        fill, stroke, tcol = levels[min(n["depth"], len(levels) - 1)]
        x, y, nw, nh = n["x"], n["y"], n["width"], n["height"]
        parts.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{nw}" height="{nh}" rx="8" fill="{fill}" stroke="{stroke}" stroke-width="1.4"/>')
        parts.append(f'<text x="{n["cx"]:.1f}" y="{y + 25:.1f}" text-anchor="middle" font-size="12.5" font-weight="700" fill="{tcol}">{html.escape(n["name"][:20])}</text>')
        sub = n["role"] or (f"{n['direct_children']} direct" if n["direct_children"] else "owner")
        parts.append(f'<text x="{n["cx"]:.1f}" y="{y + 45:.1f}" text-anchor="middle" font-size="10.2" fill="{tcol}" opacity="0.88">{html.escape(sub[:24])}</text>')

    parts.append("</svg>")
    svg = "\n".join(parts)
    return {
        "theme": theme,
        "node_count": layout["node_count"],
        "max_depth": layout["max_depth"],
        "svg_bytes": len(svg.encode("utf-8")),
        "svg": svg,
    }


def render_org_markdown(root: dict[str, Any], title: str = "Organization Outline") -> dict[str, Any]:
    """Render an indented Markdown tree outline with subtree sizes."""
    if not isinstance(root, dict) or not str(root.get("name", "")).strip():
        raise ValueError("root must be a dict with a non-empty 'name'")
    lines = [f"# {title}", ""]

    def _emit(node: dict[str, Any], depth: int) -> None:
        indent = "  " * depth
        name = str(node.get("name", "")).strip()
        role = str(node.get("role", "")).strip()
        size = _subtree_size(node)
        role_txt = f" — *{role}*" if role else ""
        cnt_txt = f" ({size} nodes)" if size > 1 else ""
        lines.append(f"{indent}- **{name}**{role_txt}{cnt_txt}")
        for child in node.get("children") or []:
            if isinstance(child, dict):
                _emit(child, depth + 1)

    _emit(root, 0)
    return {"node_count": _subtree_size(root), "markdown": "\n".join(lines)}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations by name."""
    args = arguments or {}
    if name == "compute_tree_layout":
        return compute_tree_layout(
            root=args.get("root", {}),
            node_width=int(args.get("node_width", 170)),
            node_height=int(args.get("node_height", 62)),
            gap_x=int(args.get("gap_x", 28)),
            gap_y=int(args.get("gap_y", 54)),
        )
    if name == "audit_org_tree":
        return audit_org_tree(
            root=args.get("root", {}),
            max_span=int(args.get("max_span", 8)),
            max_depth=int(args.get("max_depth", 5)),
        )
    if name == "render_org_chart_svg":
        return render_org_chart_svg(
            root=args.get("root", {}),
            title=args.get("title", "Organization & Ownership Chart"),
            theme=args.get("theme", "light"),
        )
    if name == "render_org_markdown":
        return render_org_markdown(root=args.get("root", {}), title=args.get("title", "Organization Outline"))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="Team & Service Ownership Tree SVG Engine CLI")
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
