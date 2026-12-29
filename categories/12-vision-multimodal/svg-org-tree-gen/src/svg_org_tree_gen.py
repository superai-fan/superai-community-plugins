"""Pure-stdlib Reingold-Tilford-lite tidy-tree layout and accessible SVG renderer."""

from __future__ import annotations

import argparse
import html
import json
import sys
from typing import Any

PLUGIN_ID = "superai-svg-org-tree-gen"
_SVG_NS = "http://www.w3.org/2000/svg"

_THEMES: dict[str, dict[str, str]] = {
    "light": {
        "bg": "#ffffff",
        "card": "#f8fafc",
        "root_card": "#eff6ff",
        "stroke": "#94a3b8",
        "root_stroke": "#2563eb",
        "edge": "#64748b",
        "text": "#0f172a",
        "muted": "#64748b",
        "badge_bg": "#dbeafe",
        "badge_fg": "#1e40af",
    },
    "dark": {
        "bg": "#0f172a",
        "card": "#1e293b",
        "root_card": "#172554",
        "stroke": "#475569",
        "root_stroke": "#60a5fa",
        "edge": "#64748b",
        "text": "#f1f5f9",
        "muted": "#94a3b8",
        "badge_bg": "#1e3a8a",
        "badge_fg": "#bfdbfe",
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_tree_metrics",
        "description": "Compute node/leaf counts, max depth, branching factor, and span of control.",
        "inputSchema": {
            "type": "object",
            "properties": {"root": {"type": "object"}},
            "required": ["root"],
        },
    },
    {
        "name": "compute_tidy_layout",
        "description": "Compute Reingold-Tilford-lite tidy-tree coordinates with optional max_depth collapsing.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "root": {"type": "object"},
                "max_depth": {"type": "integer"},
                "node_width": {"type": "integer"},
                "node_height": {"type": "integer"},
            },
            "required": ["root"],
        },
    },
    {
        "name": "render_org_tree_svg",
        "description": "Render an accessible dark/light org-chart or decision-tree SVG.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "root": {"type": "object"},
                "title": {"type": "string"},
                "max_depth": {"type": "integer"},
                "theme": {"type": "string", "enum": ["light", "dark"]},
            },
            "required": ["root"],
        },
    },
    {
        "name": "find_tree_path",
        "description": "Find the breadcrumb path from root to a target node id or label.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "root": {"type": "object"},
                "target": {"type": "string"},
            },
            "required": ["root", "target"],
        },
    },
    {
        "name": "flatten_tree_table",
        "description": "Flatten hierarchy into rows with depth, parent, child count, and collapsed flag.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "root": {"type": "object"},
                "max_depth": {"type": "integer"},
            },
            "required": ["root"],
        },
    },
]


def _esc(val: Any) -> str:
    return html.escape(str(val), quote=True)


def _normalize_node(raw: Any, auto_idx: list[int]) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ValueError("Tree node must be an object")
    auto_idx[0] += 1
    nid = str(raw.get("id") or f"n{auto_idx[0]}").strip()
    label = str(raw.get("label") or raw.get("name") or nid).strip()
    role = str(raw.get("role") or raw.get("subtitle") or "").strip()
    children_raw = raw.get("children") or []
    if not isinstance(children_raw, list):
        raise ValueError(f"Node {nid!r} children must be a list")
    children = [_normalize_node(c, auto_idx) for c in children_raw]
    return {"id": nid, "label": label, "role": role, "children": children}


def _count_descendants(node: dict[str, Any]) -> int:
    return sum(1 + _count_descendants(c) for c in node["children"])


def compute_tree_metrics(root: dict[str, Any]) -> dict[str, Any]:
    """Compute node/leaf counts, depth, branching factor, and span of control."""
    tree = _normalize_node(root, [0])
    total = 0
    leaves = 0
    max_depth = 0
    leaf_depths: list[int] = []
    max_branch = 0
    spans: dict[str, int] = {}

    def walk(node: dict[str, Any], depth: int) -> None:
        nonlocal total, leaves, max_depth, max_branch
        total += 1
        max_depth = max(max_depth, depth)
        ch = node["children"]
        if not ch:
            leaves += 1
            leaf_depths.append(depth)
            return
        max_branch = max(max_branch, len(ch))
        spans[node["id"]] = len(ch)
        for c in ch:
            walk(c, depth + 1)

    walk(tree, 0)
    balance_ratio = round(min(leaf_depths) / max(1, max(leaf_depths)), 3) if leaf_depths else 1.0
    avg_span = round(sum(spans.values()) / len(spans), 2) if spans else 0.0
    return {
        "node_count": total,
        "leaf_count": leaves,
        "max_depth": max_depth,
        "max_branching": max_branch,
        "avg_span_of_control": avg_span,
        "balance_ratio": balance_ratio,
        "span_by_manager": spans,
    }


def compute_tidy_layout(
    root: dict[str, Any],
    max_depth: int | None = None,
    node_width: int = 138,
    node_height: int = 50,
) -> dict[str, Any]:
    """Compute Reingold-Tilford-lite tidy-tree coordinates."""
    tree = _normalize_node(root, [0])
    gap_x = 24
    gap_y = 56
    margin = 36
    nw = max(84, int(node_width))
    nh = max(36, int(node_height))

    nodes_out: list[dict[str, Any]] = []
    edges_out: list[dict[str, Any]] = []
    leaf_cursor = [0.0]

    def place(node: dict[str, Any], depth: int) -> float:
        is_collapsed = max_depth is not None and depth >= max_depth and bool(node["children"])
        hidden_count = _count_descendants(node) if is_collapsed else 0
        if not node["children"] or is_collapsed:
            cx = margin + leaf_cursor[0] * (nw + gap_x) + nw / 2.0
            leaf_cursor[0] += 1.0
        else:
            child_xs = [place(c, depth + 1) for c in node["children"]]
            cx = (child_xs[0] + child_xs[-1]) / 2.0
            for c_idx, ch in enumerate(node["children"]):
                edges_out.append({
                    "from": node["id"],
                    "to": ch["id"],
                    "x1": round(cx, 1),
                    "y1": round(margin + 42 + depth * (nh + gap_y) + nh, 1),
                    "x2": round(child_xs[c_idx], 1),
                    "y2": round(margin + 42 + (depth + 1) * (nh + gap_y), 1),
                })

        y = margin + 42 + depth * (nh + gap_y)
        nodes_out.append({
            "id": node["id"],
            "label": node["label"],
            "role": node["role"],
            "depth": depth,
            "x": round(cx - nw / 2.0, 1),
            "y": round(y, 1),
            "width": nw,
            "height": nh,
            "collapsed": is_collapsed,
            "hidden_descendants": hidden_count,
        })
        return cx

    place(tree, 0)
    w = int(max(n["x"] + n["width"] for n in nodes_out) + margin)
    h = int(max(n["y"] + n["height"] for n in nodes_out) + margin)
    return {
        "width": w,
        "height": h,
        "node_count": len(nodes_out),
        "edge_count": len(edges_out),
        "nodes": nodes_out,
        "edges": edges_out,
    }


def find_tree_path(root: dict[str, Any], target: str) -> dict[str, Any]:
    """Find breadcrumb path from root to target node id or label."""
    tree = _normalize_node(root, [0])
    needle = str(target).strip().lower()

    def search(node: dict[str, Any], path: list[dict[str, str]]) -> list[dict[str, str]] | None:
        cur = path + [{"id": node["id"], "label": node["label"]}]
        if node["id"].lower() == needle or node["label"].lower() == needle:
            return cur
        for c in node["children"]:
            hit = search(c, cur)
            if hit is not None:
                return hit
        return None

    found = search(tree, [])
    return {
        "found": found is not None,
        "target": target,
        "depth": (len(found) - 1) if found else None,
        "path": found or [],
        "breadcrumb": " > ".join(p["label"] for p in found) if found else "",
    }


def flatten_tree_table(root: dict[str, Any], max_depth: int | None = None) -> dict[str, Any]:
    """Flatten hierarchy into indented rows with parent and child metadata."""
    tree = _normalize_node(root, [0])
    rows: list[dict[str, Any]] = []

    def walk(node: dict[str, Any], depth: int, parent: str | None) -> None:
        collapsed = max_depth is not None and depth >= max_depth and bool(node["children"])
        rows.append({
            "id": node["id"],
            "label": node["label"],
            "role": node["role"],
            "depth": depth,
            "parent": parent,
            "direct_children": len(node["children"]),
            "collapsed": collapsed,
        })
        if not collapsed:
            for c in node["children"]:
                walk(c, depth + 1, node["id"])

    walk(tree, 0, None)
    return {"row_count": len(rows), "rows": rows}


def render_org_tree_svg(
    root: dict[str, Any],
    title: str = "Organization Tree",
    max_depth: int | None = None,
    theme: str = "light",
) -> dict[str, Any]:
    """Render an accessible dark/light org-chart or decision-tree SVG."""
    t_key = (theme or "light").strip().lower()
    if t_key not in _THEMES:
        raise ValueError("theme must be 'light' or 'dark'")
    th = _THEMES[t_key]
    lay = compute_tidy_layout(root, max_depth=max_depth)
    w, h = lay["width"], lay["height"]
    parts = [
        f'<svg xmlns="{_SVG_NS}" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-labelledby="ot-title ot-desc" style="font-family:system-ui,sans-serif;background:{th["bg"]}">',
        f'<title id="ot-title">{_esc(title)}</title>',
        f'<desc id="ot-desc">Hierarchical tree with {lay["node_count"]} visible nodes.</desc>',
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="{th["bg"]}"/>',
        f'<text x="24" y="32" fill="{th["text"]}" font-size="16" font-weight="700">{_esc(title)}</text>',
    ]
    for e in lay["edges"]:
        mid_y = (e["y1"] + e["y2"]) / 2.0
        d = f"M {e['x1']} {e['y1']} L {e['x1']} {mid_y:.1f} L {e['x2']} {mid_y:.1f} L {e['x2']} {e['y2']}"
        parts.append(f'<path d="{d}" fill="none" stroke="{th["edge"]}" stroke-width="1.5"/>')

    for n in lay["nodes"]:
        x, y, nw, nh = n["x"], n["y"], n["width"], n["height"]
        is_root = n["depth"] == 0
        fill = th["root_card"] if is_root else th["card"]
        stroke = th["root_stroke"] if is_root else th["stroke"]
        tip = n["label"] + (f" ({n['role']})" if n["role"] else "")
        parts.append(f'<g><title>{_esc(tip)}</title>')
        parts.append(f'<rect x="{x}" y="{y}" width="{nw}" height="{nh}" rx="7" fill="{fill}" stroke="{stroke}" stroke-width="1.6"/>')
        ly = y + 22 if n["role"] else y + nh / 2.0 + 4.0
        parts.append(f'<text x="{x + nw / 2:.1f}" y="{ly:.1f}" text-anchor="middle" fill="{th["text"]}" font-size="11.5" font-weight="600">{_esc(n["label"])}</text>')
        if n["role"]:
            parts.append(f'<text x="{x + nw / 2:.1f}" y="{y + 38}" text-anchor="middle" fill="{th["muted"]}" font-size="9.5">{_esc(n["role"])}</text>')
        if n["collapsed"] and n["hidden_descendants"] > 0:
            badge = f"+{n['hidden_descendants']}"
            bx, by = x + nw / 2.0, y + nh
            parts.append(f'<rect x="{bx - 16:.1f}" y="{by - 8:.1f}" width="32" height="16" rx="8" fill="{th["badge_bg"]}"/>')
            parts.append(f'<text x="{bx:.1f}" y="{by + 3.5:.1f}" text-anchor="middle" fill="{th["badge_fg"]}" font-size="9.5" font-weight="700">{badge}</text>')
        parts.append("</g>")

    parts.append("</svg>")
    return {
        "node_count": lay["node_count"],
        "edge_count": lay["edge_count"],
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
        if name == "compute_tree_metrics":
            res = compute_tree_metrics(payload["root"])
        elif name == "compute_tidy_layout":
            res = compute_tidy_layout(
                payload["root"],
                max_depth=payload.get("max_depth"),
                node_width=int(payload.get("node_width", 138)),
                node_height=int(payload.get("node_height", 50)),
            )
        elif name == "render_org_tree_svg":
            res = render_org_tree_svg(
                payload["root"],
                title=str(payload.get("title", "Organization Tree")),
                max_depth=payload.get("max_depth"),
                theme=str(payload.get("theme", "light")),
            )
        elif name == "find_tree_path":
            res = find_tree_path(payload["root"], str(payload["target"]))
        elif name == "flatten_tree_table":
            res = flatten_tree_table(payload["root"], max_depth=payload.get("max_depth"))
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Tidy org-chart and tree SVG generator")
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
