"""Pure-stdlib deterministic Fruchterman-Reingold force layout and SVG network renderer."""

from __future__ import annotations

import argparse
import html
import json
import math
import random
import sys
from typing import Any

PLUGIN_ID = "superai-svg-network-force"
_SVG_NS = "http://www.w3.org/2000/svg"

_THEMES: dict[str, dict[str, Any]] = {
    "light": {
        "bg": "#ffffff",
        "edge": "#94a3b8",
        "node_stroke": "#ffffff",
        "text": "#0f172a",
        "muted": "#64748b",
        "palette": ["#2563eb", "#059669", "#d97706", "#7c3aed", "#0891b2", "#db2777", "#65a30d"],
    },
    "dark": {
        "bg": "#0f172a",
        "edge": "#475569",
        "node_stroke": "#0f172a",
        "text": "#f1f5f9",
        "muted": "#94a3b8",
        "palette": ["#60a5fa", "#34d399", "#fbbf24", "#a78bfa", "#22d3ee", "#f472b6", "#a3e635"],
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_force_layout",
        "description": "Compute deterministic Fruchterman-Reingold (x, y) node coordinates.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "nodes": {"type": "array"},
                "links": {"type": "array"},
                "width": {"type": "integer"},
                "height": {"type": "integer"},
                "iterations": {"type": "integer"},
                "seed": {"type": "integer"},
            },
            "required": ["nodes", "links"],
        },
    },
    {
        "name": "compute_network_metrics",
        "description": "Compute degree stats, density, components, clustering coefficient, and hub node.",
        "inputSchema": {
            "type": "object",
            "properties": {"nodes": {"type": "array"}, "links": {"type": "array"}},
            "required": ["nodes", "links"],
        },
    },
    {
        "name": "detect_clusters_lpa",
        "description": "Detect graph communities via deterministic label propagation.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "nodes": {"type": "array"},
                "links": {"type": "array"},
                "max_iter": {"type": "integer"},
            },
            "required": ["nodes", "links"],
        },
    },
    {
        "name": "render_network_svg",
        "description": "Render an accessible dark/light clustered node-link SVG graph.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "nodes": {"type": "array"},
                "links": {"type": "array"},
                "title": {"type": "string"},
                "theme": {"type": "string", "enum": ["light", "dark"]},
                "width": {"type": "integer"},
                "height": {"type": "integer"},
                "iterations": {"type": "integer"},
                "seed": {"type": "integer"},
            },
            "required": ["nodes", "links"],
        },
    },
    {
        "name": "export_graph_json",
        "description": "Export node coordinates, community IDs, and links as JSON.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "nodes": {"type": "array"},
                "links": {"type": "array"},
                "width": {"type": "integer"},
                "height": {"type": "integer"},
                "seed": {"type": "integer"},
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
    norm_n: list[dict[str, str]] = []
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
        norm_n.append({"id": nid, "label": lbl})

    norm_l: list[dict[str, Any]] = []
    for idx, raw in enumerate(links):
        if isinstance(raw, (list, tuple)) and len(raw) >= 2:
            src, dst = str(raw[0]).strip(), str(raw[1]).strip()
            weight = float(raw[2]) if len(raw) >= 3 else 1.0
        elif isinstance(raw, dict) and ("source" in raw or "from" in raw) and ("target" in raw or "to" in raw):
            src = str(raw.get("source") or raw.get("from")).strip()
            dst = str(raw.get("target") or raw.get("to")).strip()
            weight = float(raw.get("weight", 1.0))
        else:
            raise ValueError(f"links[{idx}] must be [src, dst] or object with source/target")
        if src not in seen or dst not in seen:
            raise ValueError(f"Link {src!r}->{dst!r} references unknown node")
        if src == dst:
            continue
        norm_l.append({"source": src, "target": dst, "weight": max(0.2, weight)})
    return norm_n, norm_l


def _build_adj(node_ids: list[str], links: list[dict[str, Any]]) -> dict[str, set[str]]:
    adj: dict[str, set[str]] = {nid: set() for nid in node_ids}
    for lk in links:
        adj[lk["source"]].add(lk["target"])
        adj[lk["target"]].add(lk["source"])
    return adj


def compute_network_metrics(nodes: list[Any], links: list[Any]) -> dict[str, Any]:
    """Compute degree stats, density, components, clustering coefficient, and hub."""
    norm_n, norm_l = _normalize(nodes, links)
    ids = [n["id"] for n in norm_n]
    adj = _build_adj(ids, norm_l)
    n = len(ids)
    undirected_edges = sum(len(vs) for vs in adj.values()) // 2
    density = (2.0 * undirected_edges) / (n * (n - 1)) if n > 1 else 0.0

    # Connected components
    visited: set[str] = set()
    comps = 0
    for nid in ids:
        if nid in visited:
            continue
        comps += 1
        stack = [nid]
        visited.add(nid)
        while stack:
            u = stack.pop()
            for v in adj[u]:
                if v not in visited:
                    visited.add(v)
                    stack.append(v)

    # Local clustering coefficient average
    coeffs: list[float] = []
    for u in ids:
        nbrs = list(adj[u])
        k = len(nbrs)
        if k < 2:
            coeffs.append(0.0)
            continue
        tri = 0
        for i in range(k):
            for j in range(i + 1, k):
                if nbrs[j] in adj[nbrs[i]]:
                    tri += 1
        coeffs.append((2.0 * tri) / (k * (k - 1)))

    degrees = {nid: len(adj[nid]) for nid in ids}
    hub = max(degrees.items(), key=lambda kv: kv[1])[0] if degrees else None
    return {
        "node_count": n,
        "edge_count": undirected_edges,
        "density": round(density, 4),
        "component_count": comps,
        "avg_clustering": round(sum(coeffs) / max(1, n), 4),
        "hub_node": hub,
        "degrees": degrees,
    }


def detect_clusters_lpa(nodes: list[Any], links: list[Any], max_iter: int = 12) -> dict[str, Any]:
    """Deterministic weighted label-propagation community clustering.

    Edge votes incorporate link weight plus shared-neighbor cohesion so dense
    cliques resist flooding across single-edge bridges.
    """
    norm_n, norm_l = _normalize(nodes, links)
    ids = [n["id"] for n in norm_n]
    adj = _build_adj(ids, norm_l)
    edge_w: dict[tuple[str, str], float] = {}
    for lk in norm_l:
        u, v, w = lk["source"], lk["target"], float(lk["weight"])
        key = (u, v) if u < v else (v, u)
        edge_w[key] = edge_w.get(key, 0.0) + w
    # Boost intra-community edges by common-neighbor count (reduces to link weight on trees)
    vote_w: dict[tuple[str, str], float] = {}
    for (u, v), w in edge_w.items():
        shared = len(adj[u] & adj[v])
        vote_w[(u, v)] = w * (1.0 + shared)

    labels = {nid: i for i, nid in enumerate(ids)}

    for _ in range(max(1, min(30, int(max_iter)))):
        changed = False
        for u in ids:
            nbrs = sorted(adj[u])
            if not nbrs:
                continue
            tally: dict[int, float] = {}
            for v in nbrs:
                lv = labels[v]
                key = (u, v) if u < v else (v, u)
                tally[lv] = tally.get(lv, 0.0) + vote_w[key]
            cur_lbl = labels[u]
            best_lbl = sorted(
                tally.items(),
                key=lambda kv: (-round(kv[1], 9), 0 if kv[0] == cur_lbl else 1, kv[0]),
            )[0][0]
            if best_lbl != cur_lbl:
                labels[u] = best_lbl
                changed = True
        if not changed:
            break

    uniq = sorted(set(labels.values()))
    remap = {old: idx for idx, old in enumerate(uniq)}
    assigned = {nid: remap[lbl] for nid, lbl in labels.items()}
    return {"cluster_count": len(uniq), "clusters": assigned}


def compute_force_layout(
    nodes: list[Any],
    links: list[Any],
    width: int = 640,
    height: int = 440,
    iterations: int = 60,
    seed: int = 42,
) -> dict[str, Any]:
    """Compute deterministic Fruchterman-Reingold force-directed coordinates."""
    norm_n, norm_l = _normalize(nodes, links)
    w, h = max(240, int(width)), max(200, int(height))
    pad = 48.0
    iw, ih = w - pad * 2, h - pad * 2
    n = len(norm_n)
    rng = random.Random(int(seed))
    pos = {nd["id"]: [pad + rng.random() * iw, pad + rng.random() * ih] for nd in norm_n}
    ids = [nd["id"] for nd in norm_n]
    area = max(1000.0, iw * ih)
    k = math.sqrt(area / max(1, n))
    temp = min(iw, ih) / 6.0
    iters = max(10, min(200, int(iterations)))
    cooling = temp / iters

    for _ in range(iters):
        disp = {nid: [0.0, 0.0] for nid in ids}
        for i in range(n):
            u = ids[i]
            for j in range(i + 1, n):
                v = ids[j]
                dx = pos[u][0] - pos[v][0]
                dy = pos[u][1] - pos[v][1]
                dist = max(0.01, math.hypot(dx, dy))
                force = (k * k) / dist
                fx, fy = (dx / dist) * force, (dy / dist) * force
                disp[u][0] += fx
                disp[u][1] += fy
                disp[v][0] -= fx
                disp[v][1] -= fy
        for lk in norm_l:
            u, v = lk["source"], lk["target"]
            dx = pos[u][0] - pos[v][0]
            dy = pos[u][1] - pos[v][1]
            dist = max(0.01, math.hypot(dx, dy))
            force = (dist * dist) / k
            fx, fy = (dx / dist) * force, (dy / dist) * force
            disp[u][0] -= fx
            disp[u][1] -= fy
            disp[v][0] += fx
            disp[v][1] += fy
        for u in ids:
            dx, dy = disp[u]
            d = max(0.01, math.hypot(dx, dy))
            step = min(d, temp)
            pos[u][0] = max(pad, min(w - pad, pos[u][0] + (dx / d) * step))
            pos[u][1] = max(pad + 18, min(h - pad, pos[u][1] + (dy / d) * step))
        temp = max(0.5, temp - cooling)

    coords = [
        {"id": nd["id"], "label": nd["label"], "x": round(pos[nd["id"]][0], 1), "y": round(pos[nd["id"]][1], 1)}
        for nd in norm_n
    ]
    return {"width": w, "height": h, "iterations": iters, "seed": int(seed), "nodes": coords}


def export_graph_json(
    nodes: list[Any],
    links: list[Any],
    width: int = 640,
    height: int = 440,
    seed: int = 42,
) -> dict[str, Any]:
    """Export laid-out node coordinates, community IDs, and links."""
    lay = compute_force_layout(nodes, links, width=width, height=height, seed=seed)
    cl = detect_clusters_lpa(nodes, links)["clusters"]
    metrics = compute_network_metrics(nodes, links)
    _, norm_l = _normalize(nodes, links)
    enriched = [
        {**nd, "cluster": cl[nd["id"]], "degree": metrics["degrees"][nd["id"]]}
        for nd in lay["nodes"]
    ]
    return {"width": lay["width"], "height": lay["height"], "nodes": enriched, "links": norm_l}


def render_network_svg(
    nodes: list[Any],
    links: list[Any],
    title: str = "Network Topology",
    theme: str = "light",
    width: int = 640,
    height: int = 440,
    iterations: int = 60,
    seed: int = 42,
) -> dict[str, Any]:
    """Render an accessible dark/light force-directed node-link SVG graph."""
    t_key = (theme or "light").strip().lower()
    if t_key not in _THEMES:
        raise ValueError("theme must be 'light' or 'dark'")
    th = _THEMES[t_key]
    lay = compute_force_layout(nodes, links, width=width, height=height, iterations=iterations, seed=seed)
    cl_info = detect_clusters_lpa(nodes, links)
    metrics = compute_network_metrics(nodes, links)
    _, norm_l = _normalize(nodes, links)
    pos = {nd["id"]: (nd["x"], nd["y"]) for nd in lay["nodes"]}
    max_deg = max(metrics["degrees"].values(), default=1) or 1
    w, h = lay["width"], lay["height"]

    parts = [
        f'<svg xmlns="{_SVG_NS}" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-labelledby="nw-title nw-desc" style="font-family:system-ui,sans-serif;background:{th["bg"]}">',
        f'<title id="nw-title">{_esc(title)}</title>',
        f'<desc id="nw-desc">Network graph with {metrics["node_count"]} nodes, {metrics["edge_count"]} edges, and {cl_info["cluster_count"]} clusters.</desc>',
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="{th["bg"]}"/>',
        f'<text x="20" y="28" fill="{th["text"]}" font-size="16" font-weight="700">{_esc(title)}</text>',
        f'<text x="20" y="44" fill="{th["muted"]}" font-size="10.5">{metrics["node_count"]} nodes | {metrics["edge_count"]} edges | {cl_info["cluster_count"]} clusters</text>',
    ]
    for lk in norm_l:
        x1, y1 = pos[lk["source"]]
        x2, y2 = pos[lk["target"]]
        sw = min(4.0, 1.0 + lk["weight"] * 0.5)
        parts.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{th["edge"]}" stroke-opacity="0.6" stroke-width="{sw:.1f}"><title>{_esc(lk["source"])} - {_esc(lk["target"])}</title></line>')

    for nd in lay["nodes"]:
        cid = cl_info["clusters"][nd["id"]]
        deg = metrics["degrees"][nd["id"]]
        col = th["palette"][cid % len(th["palette"])]
        r = 7.0 + (deg / max_deg) * 11.0
        tip = f"{nd['label']} (cluster {cid}, degree {deg})"
        parts.append(f'<circle cx="{nd["x"]}" cy="{nd["y"]}" r="{r:.1f}" fill="{col}" stroke="{th["node_stroke"]}" stroke-width="1.8"><title>{_esc(tip)}</title></circle>')
        parts.append(f'<text x="{nd["x"]}" y="{nd["y"] + r + 13:.1f}" text-anchor="middle" fill="{th["text"]}" font-size="10.5" font-weight="500">{_esc(nd["label"])}</text>')

    parts.append("</svg>")
    return {
        "node_count": metrics["node_count"],
        "edge_count": metrics["edge_count"],
        "cluster_count": cl_info["cluster_count"],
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
        if name == "compute_force_layout":
            res = compute_force_layout(
                payload["nodes"], payload["links"],
                width=int(payload.get("width", 640)), height=int(payload.get("height", 440)),
                iterations=int(payload.get("iterations", 60)), seed=int(payload.get("seed", 42)),
            )
        elif name == "compute_network_metrics":
            res = compute_network_metrics(payload["nodes"], payload["links"])
        elif name == "detect_clusters_lpa":
            res = detect_clusters_lpa(payload["nodes"], payload["links"], max_iter=int(payload.get("max_iter", 12)))
        elif name == "render_network_svg":
            res = render_network_svg(
                payload["nodes"], payload["links"],
                title=str(payload.get("title", "Network Topology")), theme=str(payload.get("theme", "light")),
                width=int(payload.get("width", 640)), height=int(payload.get("height", 440)),
                iterations=int(payload.get("iterations", 60)), seed=int(payload.get("seed", 42)),
            )
        elif name == "export_graph_json":
            res = export_graph_json(
                payload["nodes"], payload["links"],
                width=int(payload.get("width", 640)), height=int(payload.get("height", 440)),
                seed=int(payload.get("seed", 42)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Force-directed network SVG generator")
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
