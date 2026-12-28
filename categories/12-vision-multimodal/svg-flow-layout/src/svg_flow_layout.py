"""Pure-stdlib Sugiyama-lite layered DAG auto-layout and accessible SVG renderer."""

from __future__ import annotations

import argparse
import html
import json
import sys
from typing import Any

PLUGIN_ID = "superai-svg-flow-layout"
_SVG_NS = "http://www.w3.org/2000/svg"

_THEMES: dict[str, dict[str, str]] = {
    "light": {
        "bg": "#ffffff",
        "node": "#f8fafc",
        "node_stroke": "#2563eb",
        "diamond": "#fffbeb",
        "diamond_stroke": "#d97706",
        "text": "#0f172a",
        "muted": "#64748b",
        "edge": "#475569",
        "cycle": "#dc2626",
    },
    "dark": {
        "bg": "#0f172a",
        "node": "#1e293b",
        "node_stroke": "#60a5fa",
        "diamond": "#451a03",
        "diamond_stroke": "#fbbf24",
        "text": "#f1f5f9",
        "muted": "#94a3b8",
        "edge": "#94a3b8",
        "cycle": "#f87171",
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "assign_layers",
        "description": "Assign topological ranks to graph nodes and detect feedback/cycle edges.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "nodes": {"type": "array"},
                "edges": {"type": "array"},
            },
            "required": ["nodes", "edges"],
        },
    },
    {
        "name": "minimize_crossings",
        "description": "Run barycenter sweeps across layers and report before/after edge crossings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "nodes": {"type": "array"},
                "edges": {"type": "array"},
                "sweeps": {"type": "integer"},
            },
            "required": ["nodes", "edges"],
        },
    },
    {
        "name": "compute_dag_layout",
        "description": "Compute layered node coordinates and edge waypoints for TB or LR layout.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "nodes": {"type": "array"},
                "edges": {"type": "array"},
                "direction": {"type": "string", "enum": ["TB", "LR"]},
                "node_width": {"type": "integer"},
                "node_height": {"type": "integer"},
            },
            "required": ["nodes", "edges"],
        },
    },
    {
        "name": "render_flow_svg",
        "description": "Render an accessible dark/light SVG flowchart from nodes and edges.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "nodes": {"type": "array"},
                "edges": {"type": "array"},
                "direction": {"type": "string", "enum": ["TB", "LR"]},
                "theme": {"type": "string", "enum": ["light", "dark"]},
                "title": {"type": "string"},
            },
            "required": ["nodes", "edges"],
        },
    },
    {
        "name": "analyze_dag_structure",
        "description": "Report sources, sinks, depth, max width, isolated nodes, and cycle edges.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "nodes": {"type": "array"},
                "edges": {"type": "array"},
            },
            "required": ["nodes", "edges"],
        },
    },
]


def _esc(val: Any) -> str:
    return html.escape(str(val), quote=True)


def _normalize_graph(nodes: list[Any], edges: list[Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    if not isinstance(nodes, list) or not nodes:
        raise ValueError("nodes must be a non-empty list")
    if not isinstance(edges, list):
        raise ValueError("edges must be a list")
    norm_nodes: list[dict[str, Any]] = []
    seen: set[str] = set()
    for idx, n in enumerate(nodes):
        if isinstance(n, str):
            nid, lbl, shape = n.strip(), n.strip(), "rect"
        elif isinstance(n, dict) and n.get("id"):
            nid = str(n["id"]).strip()
            lbl = str(n.get("label") or nid).strip()
            shape = str(n.get("shape") or "rect").strip().lower()
            if shape not in ("rect", "diamond", "pill"):
                shape = "rect"
        else:
            raise ValueError(f"nodes[{idx}] must be a string id or object with 'id'")
        if nid in seen:
            raise ValueError(f"Duplicate node id: {nid!r}")
        seen.add(nid)
        norm_nodes.append({"id": nid, "label": lbl, "shape": shape})

    norm_edges: list[dict[str, Any]] = []
    for idx, e in enumerate(edges):
        if isinstance(e, (list, tuple)) and len(e) >= 2:
            src, dst = str(e[0]).strip(), str(e[1]).strip()
            lbl = str(e[2]).strip() if len(e) >= 3 else ""
        elif isinstance(e, dict) and "from" in e and "to" in e:
            src, dst = str(e["from"]).strip(), str(e["to"]).strip()
            lbl = str(e.get("label", "")).strip()
        else:
            raise ValueError(f"edges[{idx}] must be [from, to] or {{'from', 'to'}}")
        if src not in seen or dst not in seen:
            raise ValueError(f"Edge {src!r}->{dst!r} references unknown node")
        norm_edges.append({"from": src, "to": dst, "label": lbl})
    return norm_nodes, norm_edges


def _find_feedback_edges(node_ids: list[str], edges: list[dict[str, Any]]) -> set[int]:
    adj: dict[str, list[tuple[str, int]]] = {nid: [] for nid in node_ids}
    for i, e in enumerate(edges):
        adj[e["from"]].append((e["to"], i))
    color: dict[str, int] = {}
    feedback: set[int] = set()

    def dfs(u: str) -> None:
        color[u] = 1
        for v, eidx in adj[u]:
            st = color.get(v, 0)
            if st == 1:
                feedback.add(eidx)
            elif st == 0:
                dfs(v)
        color[u] = 2

    for nid in node_ids:
        if color.get(nid, 0) == 0:
            dfs(nid)
    return feedback


def assign_layers(nodes: list[Any], edges: list[Any]) -> dict[str, Any]:
    """Assign longest-path topological ranks and report feedback/cycle edges."""
    norm_nodes, norm_edges = _normalize_graph(nodes, edges)
    node_ids = [n["id"] for n in norm_nodes]
    feedback = _find_feedback_edges(node_ids, norm_edges)
    dag_edges = [e for i, e in enumerate(norm_edges) if i not in feedback]

    indeg: dict[str, int] = {nid: 0 for nid in node_ids}
    adj: dict[str, list[str]] = {nid: [] for nid in node_ids}
    for e in dag_edges:
        adj[e["from"]].append(e["to"])
        indeg[e["to"]] += 1

    ranks: dict[str, int] = {nid: 0 for nid in node_ids}
    queue = [nid for nid in node_ids if indeg[nid] == 0]
    while queue:
        u = queue.pop(0)
        for v in adj[u]:
            ranks[v] = max(ranks[v], ranks[u] + 1)
            indeg[v] -= 1
            if indeg[v] == 0:
                queue.append(v)

    max_rank = max(ranks.values()) if ranks else 0
    layers: list[list[str]] = [[] for _ in range(max_rank + 1)]
    for nid in node_ids:
        layers[ranks[nid]].append(nid)
    return {
        "layer_count": len(layers),
        "ranks": ranks,
        "layers": layers,
        "feedback_edges": [norm_edges[i] for i in sorted(feedback)],
    }


def _count_layer_crossings(layers: list[list[str]], edges: list[dict[str, Any]]) -> int:
    pos: dict[str, tuple[int, int]] = {}
    for li, layer in enumerate(layers):
        for idx, nid in enumerate(layer):
            pos[nid] = (li, idx)
    crossings = 0
    for li in range(len(layers) - 1):
        pairs: list[tuple[int, int]] = []
        for e in edges:
            u, v = e["from"], e["to"]
            if pos[u][0] == li and pos[v][0] == li + 1:
                pairs.append((pos[u][1], pos[v][1]))
        for i in range(len(pairs)):
            for j in range(i + 1, len(pairs)):
                if (pairs[i][0] - pairs[j][0]) * (pairs[i][1] - pairs[j][1]) < 0:
                    crossings += 1
    return crossings


def minimize_crossings(nodes: list[Any], edges: list[Any], sweeps: int = 4) -> dict[str, Any]:
    """Run barycenter sweeps across layers to minimize edge crossings."""
    norm_nodes, norm_edges = _normalize_graph(nodes, edges)
    info = assign_layers(nodes, edges)
    layers = [list(ly) for ly in info["layers"]]
    before = _count_layer_crossings(layers, norm_edges)
    preds: dict[str, list[str]] = {n["id"]: [] for n in norm_nodes}
    succs: dict[str, list[str]] = {n["id"]: [] for n in norm_nodes}
    for e in norm_edges:
        preds[e["to"]].append(e["from"])
        succs[e["from"]].append(e["to"])

    for _ in range(max(1, min(16, int(sweeps)))):
        for li in range(1, len(layers)):
            prev_pos = {nid: i for i, nid in enumerate(layers[li - 1])}

            def bary_up(nid: str) -> float:
                pts = [prev_pos[p] for p in preds[nid] if p in prev_pos]
                return sum(pts) / len(pts) if pts else float(layers[li].index(nid))

            layers[li].sort(key=bary_up)
        for li in range(len(layers) - 2, -1, -1):
            next_pos = {nid: i for i, nid in enumerate(layers[li + 1])}

            def bary_dn(nid: str) -> float:
                pts = [next_pos[s] for s in succs[nid] if s in next_pos]
                return sum(pts) / len(pts) if pts else float(layers[li].index(nid))

            layers[li].sort(key=bary_dn)

    after = _count_layer_crossings(layers, norm_edges)
    return {
        "layer_count": len(layers),
        "crossings_before": before,
        "crossings_after": after,
        "layers": layers,
    }


def compute_dag_layout(
    nodes: list[Any],
    edges: list[Any],
    direction: str = "TB",
    node_width: int = 132,
    node_height: int = 46,
) -> dict[str, Any]:
    """Compute layered coordinates and edge routing endpoints."""
    if direction not in ("TB", "LR"):
        raise ValueError("direction must be 'TB' or 'LR'")
    norm_nodes, norm_edges = _normalize_graph(nodes, edges)
    node_lookup = {n["id"]: n for n in norm_nodes}
    ordered = minimize_crossings(nodes, edges)
    layers = ordered["layers"]
    feedback_pairs = {(e["from"], e["to"]) for e in assign_layers(nodes, edges)["feedback_edges"]}

    gap_x = 46
    gap_y = 64
    margin = 40
    max_in_layer = max(len(ly) for ly in layers)
    layout_nodes: dict[str, dict[str, Any]] = {}

    for li, layer in enumerate(layers):
        offset_slot = (max_in_layer - len(layer)) / 2.0
        for idx, nid in enumerate(layer):
            if direction == "TB":
                x = margin + (offset_slot + idx) * (node_width + gap_x)
                y = margin + 40 + li * (node_height + gap_y)
            else:
                x = margin + li * (node_width + gap_x + 20)
                y = margin + 40 + (offset_slot + idx) * (node_height + gap_y - 16)
            layout_nodes[nid] = {
                **node_lookup[nid],
                "layer": li,
                "x": round(x, 1),
                "y": round(y, 1),
                "width": node_width,
                "height": node_height,
            }

    routed_edges: list[dict[str, Any]] = []
    for e in norm_edges:
        s = layout_nodes[e["from"]]
        t = layout_nodes[e["to"]]
        if direction == "TB":
            x1, y1 = s["x"] + s["width"] / 2.0, s["y"] + s["height"]
            x2, y2 = t["x"] + t["width"] / 2.0, t["y"]
        else:
            x1, y1 = s["x"] + s["width"], s["y"] + s["height"] / 2.0
            x2, y2 = t["x"], t["y"] + t["height"] / 2.0
        routed_edges.append({
            **e,
            "is_feedback": (e["from"], e["to"]) in feedback_pairs,
            "x1": round(x1, 1),
            "y1": round(y1, 1),
            "x2": round(x2, 1),
            "y2": round(y2, 1),
        })

    w = int(max(n["x"] + n["width"] for n in layout_nodes.values()) + margin)
    h = int(max(n["y"] + n["height"] for n in layout_nodes.values()) + margin)
    return {
        "direction": direction,
        "width": w,
        "height": h,
        "layer_count": len(layers),
        "crossings_after": ordered["crossings_after"],
        "nodes": list(layout_nodes.values()),
        "edges": routed_edges,
    }


def render_flow_svg(
    nodes: list[Any],
    edges: list[Any],
    direction: str = "TB",
    theme: str = "light",
    title: str = "DAG Flowchart",
) -> dict[str, Any]:
    """Render an accessible dark/light SVG flowchart."""
    t_key = (theme or "light").strip().lower()
    if t_key not in _THEMES:
        raise ValueError("theme must be 'light' or 'dark'")
    th = _THEMES[t_key]
    lay = compute_dag_layout(nodes, edges, direction=direction)
    w, h = lay["width"], lay["height"]
    parts = [
        f'<svg xmlns="{_SVG_NS}" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-labelledby="fl-title fl-desc" style="font-family:system-ui,sans-serif;background:{th["bg"]}">',
        f'<title id="fl-title">{_esc(title)}</title>',
        f'<desc id="fl-desc">Layered {direction} flowchart with {len(lay["nodes"])} nodes and {len(lay["edges"])} edges.</desc>',
        '<defs>',
        f'<marker id="arrow" markerWidth="10" markerHeight="7" refX="9" refY="3.5" orient="auto"><polygon points="0 0, 10 3.5, 0 7" fill="{th["edge"]}"/></marker>',
        f'<marker id="arrow-cyc" markerWidth="10" markerHeight="7" refX="9" refY="3.5" orient="auto"><polygon points="0 0, 10 3.5, 0 7" fill="{th["cycle"]}"/></marker>',
        '</defs>',
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="{th["bg"]}"/>',
        f'<text x="20" y="30" fill="{th["text"]}" font-size="16" font-weight="700">{_esc(title)}</text>',
    ]
    for e in lay["edges"]:
        col = th["cycle"] if e["is_feedback"] else th["edge"]
        mark = "url(#arrow-cyc)" if e["is_feedback"] else "url(#arrow)"
        dash = ' stroke-dasharray="5,3"' if e["is_feedback"] else ""
        if direction == "TB":
            my = (e["y1"] + e["y2"]) / 2.0
            d = f"M {e['x1']} {e['y1']} C {e['x1']} {my:.1f}, {e['x2']} {my:.1f}, {e['x2']} {e['y2']}"
        else:
            mx = (e["x1"] + e["x2"]) / 2.0
            d = f"M {e['x1']} {e['y1']} C {mx:.1f} {e['y1']}, {mx:.1f} {e['y2']}, {e['x2']} {e['y2']}"
        tip = f"{e['from']} -> {e['to']}" + (f": {e['label']}" if e["label"] else "")
        parts.append(f'<path d="{d}" fill="none" stroke="{col}" stroke-width="1.7"{dash} marker-end="{mark}"><title>{_esc(tip)}</title></path>')
        if e["label"]:
            lx = (e["x1"] + e["x2"]) / 2.0
            ly = (e["y1"] + e["y2"]) / 2.0 - 5
            parts.append(f'<text x="{lx:.1f}" y="{ly:.1f}" text-anchor="middle" fill="{th["muted"]}" font-size="10">{_esc(e["label"])}</text>')

    for n in lay["nodes"]:
        x, y, nw, nh = n["x"], n["y"], n["width"], n["height"]
        cx, cy = x + nw / 2.0, y + nh / 2.0
        parts.append(f'<g><title>{_esc(n["label"])}</title>')
        if n["shape"] == "diamond":
            pts = f"{cx:.1f},{y:.1f} {x + nw:.1f},{cy:.1f} {cx:.1f},{y + nh:.1f} {x:.1f},{cy:.1f}"
            parts.append(f'<polygon points="{pts}" fill="{th["diamond"]}" stroke="{th["diamond_stroke"]}" stroke-width="1.6"/>')
        else:
            rx = nh / 2.0 if n["shape"] == "pill" else 7
            parts.append(f'<rect x="{x}" y="{y}" width="{nw}" height="{nh}" rx="{rx:.1f}" fill="{th["node"]}" stroke="{th["node_stroke"]}" stroke-width="1.6"/>')
        parts.append(f'<text x="{cx:.1f}" y="{cy + 4:.1f}" text-anchor="middle" fill="{th["text"]}" font-size="12" font-weight="500">{_esc(n["label"])}</text>')
        parts.append("</g>")
    parts.append("</svg>")
    return {
        "direction": direction,
        "theme": t_key,
        "width": w,
        "height": h,
        "node_count": len(lay["nodes"]),
        "edge_count": len(lay["edges"]),
        "accessible": True,
        "svg": "\n".join(parts),
    }


def analyze_dag_structure(nodes: list[Any], edges: list[Any]) -> dict[str, Any]:
    """Summarize DAG topology: sources, sinks, depth, width, isolated, cycles."""
    norm_nodes, norm_edges = _normalize_graph(nodes, edges)
    info = assign_layers(nodes, edges)
    node_ids = [n["id"] for n in norm_nodes]
    indeg = {nid: 0 for nid in node_ids}
    outdeg = {nid: 0 for nid in node_ids}
    for e in norm_edges:
        outdeg[e["from"]] += 1
        indeg[e["to"]] += 1
    sources = sorted(nid for nid in node_ids if indeg[nid] == 0 and outdeg[nid] > 0)
    sinks = sorted(nid for nid in node_ids if outdeg[nid] == 0 and indeg[nid] > 0)
    isolated = sorted(nid for nid in node_ids if indeg[nid] == 0 and outdeg[nid] == 0)
    return {
        "node_count": len(node_ids),
        "edge_count": len(norm_edges),
        "depth": info["layer_count"],
        "max_layer_width": max(len(ly) for ly in info["layers"]),
        "sources": sources,
        "sinks": sinks,
        "isolated": isolated,
        "has_cycle": len(info["feedback_edges"]) > 0,
        "feedback_edges": info["feedback_edges"],
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool invocation."""
    payload = args or {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "assign_layers":
            res = assign_layers(payload["nodes"], payload["edges"])
        elif name == "minimize_crossings":
            res = minimize_crossings(payload["nodes"], payload["edges"], sweeps=int(payload.get("sweeps", 4)))
        elif name == "compute_dag_layout":
            res = compute_dag_layout(
                payload["nodes"],
                payload["edges"],
                direction=str(payload.get("direction", "TB")),
                node_width=int(payload.get("node_width", 132)),
                node_height=int(payload.get("node_height", 46)),
            )
        elif name == "render_flow_svg":
            res = render_flow_svg(
                payload["nodes"],
                payload["edges"],
                direction=str(payload.get("direction", "TB")),
                theme=str(payload.get("theme", "light")),
                title=str(payload.get("title", "DAG Flowchart")),
            )
        elif name == "analyze_dag_structure":
            res = analyze_dag_structure(payload["nodes"], payload["edges"])
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Layered DAG flowchart auto-layout")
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
