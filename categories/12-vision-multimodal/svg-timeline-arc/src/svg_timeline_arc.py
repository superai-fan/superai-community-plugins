"""Pure-stdlib curved arc-diagram SVG generator for ordered events and dependencies."""

from __future__ import annotations

import argparse
import html
import json
import sys
from typing import Any

PLUGIN_ID = "superai-svg-timeline-arc"
_SVG_NS = "http://www.w3.org/2000/svg"

_THEMES: dict[str, dict[str, str]] = {
    "light": {
        "bg": "#ffffff",
        "baseline": "#cbd5e1",
        "node": "#2563eb",
        "node_stroke": "#ffffff",
        "fwd": "#059669",
        "back": "#dc2626",
        "text": "#0f172a",
        "muted": "#64748b",
    },
    "dark": {
        "bg": "#0f172a",
        "baseline": "#334155",
        "node": "#60a5fa",
        "node_stroke": "#0f172a",
        "fwd": "#34d399",
        "back": "#f87171",
        "text": "#f1f5f9",
        "muted": "#94a3b8",
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_arc_metrics",
        "description": "Compute node degrees, hub node, forward/backward arc counts, and span stats.",
        "inputSchema": {
            "type": "object",
            "properties": {"nodes": {"type": "array"}, "links": {"type": "array"}},
            "required": ["nodes", "links"],
        },
    },
    {
        "name": "compute_arc_layout",
        "description": "Compute 1D baseline node coordinates, degree-scaled radii, and arc geometry.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "nodes": {"type": "array"},
                "links": {"type": "array"},
                "spacing": {"type": "integer"},
            },
            "required": ["nodes", "links"],
        },
    },
    {
        "name": "render_arc_svg",
        "description": "Render an accessible dark/light curved arc-diagram SVG.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "nodes": {"type": "array"},
                "links": {"type": "array"},
                "title": {"type": "string"},
                "theme": {"type": "string", "enum": ["light", "dark"]},
                "spacing": {"type": "integer"},
            },
            "required": ["nodes", "links"],
        },
    },
    {
        "name": "reorder_linear_layout",
        "description": "Apply greedy local swaps to reduce total arc span length.",
        "inputSchema": {
            "type": "object",
            "properties": {"nodes": {"type": "array"}, "links": {"type": "array"}},
            "required": ["nodes", "links"],
        },
    },
    {
        "name": "find_long_range_arcs",
        "description": "Identify links whose linear index span is >= min_span.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "nodes": {"type": "array"},
                "links": {"type": "array"},
                "min_span": {"type": "integer"},
            },
            "required": ["nodes", "links"],
        },
    },
]


def _esc(val: Any) -> str:
    return html.escape(str(val), quote=True)


def _normalize(nodes: list[Any], links: list[Any]) -> tuple[list[dict[str, str]], list[dict[str, Any]]]:
    if not isinstance(nodes, list) or not nodes:
        raise ValueError("nodes must be a non-empty list")
    if not isinstance(links, list):
        raise ValueError("links must be a list")
    norm_nodes: list[dict[str, str]] = []
    seen: set[str] = set()
    for idx, raw in enumerate(nodes):
        if isinstance(raw, str):
            nid, lbl = raw.strip(), raw.strip()
        elif isinstance(raw, dict) and (raw.get("id") or raw.get("label")):
            nid = str(raw.get("id") or raw.get("label")).strip()
            lbl = str(raw.get("label") or nid).strip()
        else:
            raise ValueError(f"nodes[{idx}] must be a string or object with 'id'")
        if nid in seen:
            raise ValueError(f"Duplicate node id: {nid!r}")
        seen.add(nid)
        norm_nodes.append({"id": nid, "label": lbl})

    norm_links: list[dict[str, Any]] = []
    for idx, raw in enumerate(links):
        if isinstance(raw, (list, tuple)) and len(raw) >= 2:
            src, dst = str(raw[0]).strip(), str(raw[1]).strip()
            weight = float(raw[2]) if len(raw) >= 3 else 1.0
            lbl = ""
        elif isinstance(raw, dict) and ("from" in raw or "source" in raw) and ("to" in raw or "target" in raw):
            src = str(raw.get("from") or raw.get("source")).strip()
            dst = str(raw.get("to") or raw.get("target")).strip()
            weight = float(raw.get("weight", 1.0))
            lbl = str(raw.get("label", "")).strip()
        else:
            raise ValueError(f"links[{idx}] must be [src, dst] or object with source/target")
        if src not in seen or dst not in seen:
            raise ValueError(f"Link {src!r}->{dst!r} references unknown node")
        norm_links.append({"source": src, "target": dst, "weight": max(0.5, weight), "label": lbl})
    return norm_nodes, norm_links


def compute_arc_metrics(nodes: list[Any], links: list[Any]) -> dict[str, Any]:
    """Compute degrees, hub node, forward/backward arc counts, and span stats."""
    norm_n, norm_l = _normalize(nodes, links)
    pos = {n["id"]: i for i, n in enumerate(norm_n)}
    deg = {n["id"]: 0 for n in norm_n}
    fwd = 0
    bwd = 0
    spans: list[int] = []
    for lk in norm_l:
        deg[lk["source"]] += 1
        deg[lk["target"]] += 1
        s_i, t_i = pos[lk["source"]], pos[lk["target"]]
        spans.append(abs(t_i - s_i))
        if t_i > s_i:
            fwd += 1
        elif t_i < s_i:
            bwd += 1
    hub = max(deg.items(), key=lambda kv: kv[1])[0] if deg else None
    return {
        "node_count": len(norm_n),
        "arc_count": len(norm_l),
        "forward_arcs": fwd,
        "backward_arcs": bwd,
        "total_span": sum(spans),
        "avg_span": round(sum(spans) / len(spans), 2) if spans else 0.0,
        "max_span": max(spans) if spans else 0,
        "hub_node": hub,
        "degrees": deg,
    }


def find_long_range_arcs(nodes: list[Any], links: list[Any], min_span: int = 2) -> dict[str, Any]:
    """Return arcs whose index span is >= min_span."""
    norm_n, norm_l = _normalize(nodes, links)
    pos = {n["id"]: i for i, n in enumerate(norm_n)}
    thr = max(1, int(min_span))
    hits = []
    for lk in norm_l:
        sp = abs(pos[lk["target"]] - pos[lk["source"]])
        if sp >= thr:
            hits.append({**lk, "span": sp, "direction": "forward" if pos[lk["target"]] > pos[lk["source"]] else "backward"})
    hits.sort(key=lambda x: x["span"], reverse=True)
    return {"min_span": thr, "count": len(hits), "arcs": hits}


def reorder_linear_layout(nodes: list[Any], links: list[Any]) -> dict[str, Any]:
    """Greedy pairwise swap optimization to minimize total arc span."""
    norm_n, norm_l = _normalize(nodes, links)
    order = [n["id"] for n in norm_n]

    def total_span(seq: list[str]) -> int:
        p = {nid: i for i, nid in enumerate(seq)}
        return sum(abs(p[lk["target"]] - p[lk["source"]]) for lk in norm_l)

    before = total_span(order)
    improved = True
    passes = 0
    while improved and passes < 8:
        improved = False
        passes += 1
        cur_best = total_span(order)
        for i in range(len(order)):
            for j in range(i + 1, len(order)):
                order[i], order[j] = order[j], order[i]
                cand = total_span(order)
                if cand < cur_best:
                    cur_best = cand
                    improved = True
                else:
                    order[i], order[j] = order[j], order[i]
    after = total_span(order)
    return {
        "span_before": before,
        "span_after": after,
        "span_reduction": before - after,
        "ordered_ids": order,
    }


def compute_arc_layout(
    nodes: list[Any],
    links: list[Any],
    spacing: int = 84,
) -> dict[str, Any]:
    """Compute 1D node positions, radii, and semicircular arc heights."""
    norm_n, norm_l = _normalize(nodes, links)
    metrics = compute_arc_metrics(nodes, links)
    sp = max(44, min(180, int(spacing)))
    max_deg = max(metrics["degrees"].values(), default=1) or 1
    margin_x = 56
    max_span = max(1, metrics["max_span"])
    arc_cap_h = max(48, int((max_span * sp) / 2.0))
    has_back = metrics["backward_arcs"] > 0
    base_y = 64 + arc_cap_h
    bottom_pad = (arc_cap_h // 2 + 52) if has_back else 58
    h = base_y + bottom_pad
    w = margin_x * 2 + max(1, len(norm_n) - 1) * sp

    layout_nodes = []
    x_map: dict[str, float] = {}
    for i, n in enumerate(norm_n):
        cx = margin_x + i * sp
        x_map[n["id"]] = cx
        deg = metrics["degrees"][n["id"]]
        r = 5.5 + (deg / max_deg) * 6.5
        layout_nodes.append({**n, "index": i, "x": cx, "y": base_y, "radius": round(r, 1), "degree": deg})

    layout_arcs = []
    for lk in norm_l:
        x1, x2 = x_map[lk["source"]], x_map[lk["target"]]
        if x1 == x2:
            continue
        is_fwd = x2 > x1
        rx = abs(x2 - x1) / 2.0
        ry = rx * (0.95 if is_fwd else 0.52)
        layout_arcs.append({
            **lk,
            "x1": x1,
            "x2": x2,
            "y": base_y,
            "rx": round(rx, 1),
            "ry": round(ry, 1),
            "direction": "forward" if is_fwd else "backward",
        })

    return {
        "width": w,
        "height": h,
        "baseline_y": base_y,
        "nodes": layout_nodes,
        "arcs": layout_arcs,
    }


def render_arc_svg(
    nodes: list[Any],
    links: list[Any],
    title: str = "Arc Diagram",
    theme: str = "light",
    spacing: int = 84,
) -> dict[str, Any]:
    """Render an accessible dark/light curved arc-diagram SVG."""
    t_key = (theme or "light").strip().lower()
    if t_key not in _THEMES:
        raise ValueError("theme must be 'light' or 'dark'")
    th = _THEMES[t_key]
    lay = compute_arc_layout(nodes, links, spacing=spacing)
    w, h, by = lay["width"], lay["height"], lay["baseline_y"]

    parts = [
        f'<svg xmlns="{_SVG_NS}" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-labelledby="ad-title ad-desc" style="font-family:system-ui,sans-serif;background:{th["bg"]}">',
        f'<title id="ad-title">{_esc(title)}</title>',
        f'<desc id="ad-desc">Arc diagram with {len(lay["nodes"])} nodes and {len(lay["arcs"])} links.</desc>',
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="{th["bg"]}"/>',
        f'<text x="20" y="30" fill="{th["text"]}" font-size="16" font-weight="700">{_esc(title)}</text>',
        f'<line x1="28" y1="{by}" x2="{w - 28}" y2="{by}" stroke="{th["baseline"]}" stroke-width="1.3"/>',
    ]
    for arc in lay["arcs"]:
        is_fwd = arc["direction"] == "forward"
        col = th["fwd"] if is_fwd else th["back"]
        sweep = 1 if is_fwd else 0
        # For forward (left->right) sweep=1 curves upward above baseline; for backward (right->left) sweep=0 curves downward.
        d = f"M {arc['x1']} {by} A {arc['rx']} {arc['ry']} 0 0 {sweep} {arc['x2']} {by}"
        dash = "" if is_fwd else ' stroke-dasharray="4,2"'
        tip = f"{arc['source']} -> {arc['target']}" + (f": {arc['label']}" if arc["label"] else "")
        sw = min(4.5, 1.2 + arc["weight"] * 0.5)
        parts.append(f'<path d="{d}" fill="none" stroke="{col}" stroke-opacity="0.72" stroke-width="{sw:.1f}"{dash}><title>{_esc(tip)}</title></path>')

    for nd in lay["nodes"]:
        tip = f"{nd['label']} (degree {nd['degree']})"
        parts.append(f'<circle cx="{nd["x"]}" cy="{by}" r="{nd["radius"]}" fill="{th["node"]}" stroke="{th["node_stroke"]}" stroke-width="1.5"><title>{_esc(tip)}</title></circle>')
        parts.append(f'<text x="{nd["x"]}" y="{by + 28}" text-anchor="middle" fill="{th["text"]}" font-size="10.5" font-weight="500">{_esc(nd["label"])}</text>')

    parts.append("</svg>")
    return {
        "node_count": len(lay["nodes"]),
        "arc_count": len(lay["arcs"]),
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
        if name == "compute_arc_metrics":
            res = compute_arc_metrics(payload["nodes"], payload["links"])
        elif name == "compute_arc_layout":
            res = compute_arc_layout(payload["nodes"], payload["links"], spacing=int(payload.get("spacing", 84)))
        elif name == "render_arc_svg":
            res = render_arc_svg(
                payload["nodes"], payload["links"],
                title=str(payload.get("title", "Arc Diagram")),
                theme=str(payload.get("theme", "light")),
                spacing=int(payload.get("spacing", 84)),
            )
        elif name == "reorder_linear_layout":
            res = reorder_linear_layout(payload["nodes"], payload["links"])
        elif name == "find_long_range_arcs":
            res = find_long_range_arcs(payload["nodes"], payload["links"], min_span=int(payload.get("min_span", 2)))
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Curved arc-diagram SVG generator")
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
