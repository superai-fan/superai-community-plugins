"""Pure-stdlib agglomerative hierarchical clustering and dendrogram SVG generator."""

from __future__ import annotations

import argparse
import html
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-svg-dendrogram"
_SVG_NS = "http://www.w3.org/2000/svg"

_THEMES: dict[str, dict[str, Any]] = {
    "light": {
        "bg": "#ffffff",
        "grid": "#e2e8f0",
        "trunk": "#64748b",
        "cut": "#dc2626",
        "text": "#0f172a",
        "muted": "#64748b",
        "palette": ["#2563eb", "#059669", "#d97706", "#7c3aed", "#0891b2", "#db2777"],
    },
    "dark": {
        "bg": "#0f172a",
        "grid": "#334155",
        "trunk": "#94a3b8",
        "cut": "#f87171",
        "text": "#f1f5f9",
        "muted": "#94a3b8",
        "palette": ["#60a5fa", "#34d399", "#fbbf24", "#a78bfa", "#22d3ee", "#f472b6"],
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_agglomerative_tree",
        "description": "Run single, complete, or average linkage clustering from vectors or distance matrix.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "vectors": {"type": "object"},
                "labels": {"type": "array"},
                "dist_matrix": {"type": "array"},
                "linkage": {"type": "string", "enum": ["single", "complete", "average"]},
            },
        },
    },
    {
        "name": "cut_dendrogram_clusters",
        "description": "Cut hierarchical tree at cut_height or into k clusters.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "vectors": {"type": "object"},
                "labels": {"type": "array"},
                "dist_matrix": {"type": "array"},
                "linkage": {"type": "string", "enum": ["single", "complete", "average"]},
                "cut_height": {"type": "number"},
                "k": {"type": "integer"},
            },
        },
    },
    {
        "name": "compute_cophenetic_corr",
        "description": "Compute cophenetic correlation coefficient measuring tree faithfulness.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "vectors": {"type": "object"},
                "labels": {"type": "array"},
                "dist_matrix": {"type": "array"},
                "linkage": {"type": "string", "enum": ["single", "complete", "average"]},
            },
        },
    },
    {
        "name": "render_dendrogram_svg",
        "description": "Render an accessible dark/light hierarchical dendrogram SVG with optional cut line.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "vectors": {"type": "object"},
                "labels": {"type": "array"},
                "dist_matrix": {"type": "array"},
                "linkage": {"type": "string", "enum": ["single", "complete", "average"]},
                "cut_height": {"type": "number"},
                "k": {"type": "integer"},
                "title": {"type": "string"},
                "theme": {"type": "string", "enum": ["light", "dark"]},
                "width": {"type": "integer"},
                "height": {"type": "integer"},
            },
        },
    },
    {
        "name": "export_merge_markdown",
        "description": "Export agglomerative merge steps as a Markdown table.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "vectors": {"type": "object"},
                "labels": {"type": "array"},
                "dist_matrix": {"type": "array"},
                "linkage": {"type": "string", "enum": ["single", "complete", "average"]},
            },
        },
    },
]


def _esc(val: Any) -> str:
    return html.escape(str(val), quote=True)


def _fmt_num(val: float) -> str:
    return f"{val:.2f}".rstrip("0").rstrip(".") or "0"


def _build_distance_matrix(
    vectors: dict[str, list[float]] | None,
    labels: list[str] | None,
    dist_matrix: list[list[float]] | None,
) -> tuple[list[str], list[list[float]]]:
    if vectors is not None:
        if not isinstance(vectors, dict) or len(vectors) < 2:
            raise ValueError("vectors must contain at least 2 named numeric lists")
        names = [str(k).strip() for k in vectors.keys()]
        vecs = [[float(x) for x in vectors[k]] for k in vectors.keys()]
        dim = len(vecs[0])
        if dim == 0 or any(len(v) != dim for v in vecs):
            raise ValueError("All vectors must have equal non-zero length")
        n = len(names)
        mat = [[0.0] * n for _ in range(n)]
        for i in range(n):
            for j in range(i + 1, n):
                d = math.sqrt(sum((a - b) ** 2 for a, b in zip(vecs[i], vecs[j])))
                mat[i][j] = d
                mat[j][i] = d
        return names, mat

    if dist_matrix is not None and labels is not None:
        n = len(labels)
        if n < 2 or len(dist_matrix) != n:
            raise ValueError("dist_matrix must be NxN matching labels length (>= 2)")
        mat = []
        for i, row in enumerate(dist_matrix):
            if len(row) != n:
                raise ValueError(f"dist_matrix[{i}] must have length {n}")
            mat.append([max(0.0, float(v)) for v in row])
        return [str(x).strip() for x in labels], mat

    raise ValueError("Provide either 'vectors' or both 'labels' and 'dist_matrix'")


def _cluster_pair_dist(c1: list[int], c2: list[int], dmat: list[list[float]], linkage: str) -> float:
    vals = [dmat[i][j] for i in c1 for j in c2]
    if linkage == "single":
        return min(vals)
    if linkage == "complete":
        return max(vals)
    return sum(vals) / len(vals)


def _run_clustering(
    vectors: dict[str, list[float]] | None = None,
    labels: list[str] | None = None,
    dist_matrix: list[list[float]] | None = None,
    linkage: str = "average",
) -> tuple[list[str], list[list[float]], list[dict[str, Any]], dict[int, dict[str, Any]]]:
    lk = (linkage or "average").strip().lower()
    if lk not in {"single", "complete", "average"}:
        raise ValueError("linkage must be 'single', 'complete', or 'average'")
    names, dmat = _build_distance_matrix(vectors, labels, dist_matrix)
    n = len(names)
    nodes: dict[int, dict[str, Any]] = {
        i: {"id": i, "label": names[i], "members": [i], "height": 0.0, "left": None, "right": None}
        for i in range(n)
    }
    active = list(range(n))
    merges: list[dict[str, Any]] = []
    next_id = n

    while len(active) > 1:
        best_pair = (active[0], active[1])
        best_d = _cluster_pair_dist(nodes[active[0]]["members"], nodes[active[1]]["members"], dmat, lk)
        for ai in range(len(active)):
            for aj in range(ai + 1, len(active)):
                u, v = active[ai], active[aj]
                d = _cluster_pair_dist(nodes[u]["members"], nodes[v]["members"], dmat, lk)
                if d < best_d - 1e-12:
                    best_d = d
                    best_pair = (u, v)
        u, v = best_pair
        new_members = nodes[u]["members"] + nodes[v]["members"]
        nodes[next_id] = {
            "id": next_id,
            "label": f"C{next_id - n + 1}",
            "members": new_members,
            "height": round(best_d, 6),
            "left": u,
            "right": v,
        }
        merges.append({
            "step": next_id - n + 1,
            "cluster_id": next_id,
            "left": u,
            "right": v,
            "height": round(best_d, 4),
            "size": len(new_members),
        })
        active.remove(u)
        active.remove(v)
        active.append(next_id)
        next_id += 1

    return names, dmat, merges, nodes


def _leaf_order(node_id: int, nodes: dict[int, dict[str, Any]]) -> list[int]:
    node = nodes[node_id]
    if node["left"] is None:
        return [node_id]
    return _leaf_order(node["left"], nodes) + _leaf_order(node["right"], nodes)


def compute_agglomerative_tree(
    vectors: dict[str, list[float]] | None = None,
    labels: list[str] | None = None,
    dist_matrix: list[list[float]] | None = None,
    linkage: str = "average",
) -> dict[str, Any]:
    """Run agglomerative clustering and return merge steps and ordered leaves."""
    names, _dmat, merges, nodes = _run_clustering(vectors, labels, dist_matrix, linkage=linkage)
    root_id = max(nodes.keys())
    order_ids = _leaf_order(root_id, nodes)
    return {
        "linkage": (linkage or "average").strip().lower(),
        "leaf_count": len(names),
        "max_height": round(nodes[root_id]["height"], 4),
        "leaf_order": [names[i] for i in order_ids],
        "merges": merges,
    }


def cut_dendrogram_clusters(
    vectors: dict[str, list[float]] | None = None,
    labels: list[str] | None = None,
    dist_matrix: list[list[float]] | None = None,
    linkage: str = "average",
    cut_height: float | None = None,
    k: int | None = None,
) -> dict[str, Any]:
    """Cut dendrogram at cut_height or into target k clusters."""
    names, _dmat, merges, nodes = _run_clustering(vectors, labels, dist_matrix, linkage=linkage)
    n = len(names)
    if k is not None:
        target_k = max(1, min(n, int(k)))
        num_merges = n - target_k
        used_merges = merges[:num_merges]
        if num_merges == 0:
            eff_cut = 0.0
        elif num_merges >= len(merges):
            eff_cut = merges[-1]["height"] + 0.1
        else:
            eff_cut = 0.5 * (merges[num_merges - 1]["height"] + merges[num_merges]["height"])
    elif cut_height is not None:
        eff_cut = max(0.0, float(cut_height))
        used_merges = [m for m in merges if m["height"] <= eff_cut + 1e-9]
    else:
        eff_cut = merges[-1]["height"] * 0.55 if merges else 0.0
        used_merges = [m for m in merges if m["height"] <= eff_cut + 1e-9]

    active = set(range(n))
    for m in used_merges:
        active.discard(m["left"])
        active.discard(m["right"])
        active.add(m["cluster_id"])

    assignments: dict[str, int] = {}
    for cid_idx, root in enumerate(sorted(active)):
        for leaf_i in _leaf_order(root, nodes):
            assignments[names[leaf_i]] = cid_idx
    return {
        "cut_height": round(eff_cut, 4),
        "cluster_count": len(active),
        "assignments": assignments,
    }


def compute_cophenetic_corr(
    vectors: dict[str, list[float]] | None = None,
    labels: list[str] | None = None,
    dist_matrix: list[list[float]] | None = None,
    linkage: str = "average",
) -> dict[str, Any]:
    """Compute cophenetic correlation between original distances and merge heights."""
    names, dmat, merges, nodes = _run_clustering(vectors, labels, dist_matrix, linkage=linkage)
    n = len(names)
    orig: list[float] = []
    coph: list[float] = []
    cmat = [[0.0] * n for _ in range(n)]
    for m in merges:
        lm = nodes[m["left"]]["members"]
        rm = nodes[m["right"]]["members"]
        for i in lm:
            for j in rm:
                cmat[i][j] = m["height"]
                cmat[j][i] = m["height"]
    for i in range(n):
        for j in range(i + 1, n):
            orig.append(dmat[i][j])
            coph.append(cmat[i][j])
    if len(orig) < 2:
        return {"leaf_count": n, "cophenetic_r": 1.0}
    mo, mc = sum(orig) / len(orig), sum(coph) / len(coph)
    num = sum((a - mo) * (b - mc) for a, b in zip(orig, coph))
    den = math.sqrt(sum((a - mo) ** 2 for a in orig) * sum((b - mc) ** 2 for b in coph))
    r = (num / den) if den > 1e-12 else 1.0
    return {"leaf_count": n, "linkage": (linkage or "average").strip().lower(), "cophenetic_r": round(r, 4)}


def export_merge_markdown(
    vectors: dict[str, list[float]] | None = None,
    labels: list[str] | None = None,
    dist_matrix: list[list[float]] | None = None,
    linkage: str = "average",
) -> dict[str, Any]:
    """Export merge steps as Markdown table."""
    tree = compute_agglomerative_tree(vectors, labels, dist_matrix, linkage=linkage)
    md = ["| Step | Left ID | Right ID | Height | Size |", "| ---: | ---: | ---: | ---: | ---: |"]
    for m in tree["merges"]:
        md.append(f"| {m['step']} | {m['left']} | {m['right']} | {m['height']:.4f} | {m['size']} |")
    return {"leaf_count": tree["leaf_count"], "markdown": "\n".join(md)}


def render_dendrogram_svg(
    vectors: dict[str, list[float]] | None = None,
    labels: list[str] | None = None,
    dist_matrix: list[list[float]] | None = None,
    linkage: str = "average",
    cut_height: float | None = None,
    k: int | None = None,
    title: str = "Hierarchical Dendrogram",
    theme: str = "light",
    width: int = 720,
    height: int = 420,
) -> dict[str, Any]:
    """Render an accessible dark/light hierarchical dendrogram SVG with cut line."""
    t_key = (theme or "light").strip().lower()
    if t_key not in _THEMES:
        raise ValueError("theme must be 'light' or 'dark'")
    th = _THEMES[t_key]
    names, _dmat, merges, nodes = _run_clustering(vectors, labels, dist_matrix, linkage=linkage)
    cut_info = cut_dendrogram_clusters(vectors, labels, dist_matrix, linkage=linkage, cut_height=cut_height, k=k)
    root_id = max(nodes.keys())
    order_ids = _leaf_order(root_id, nodes)
    max_h = max(1e-4, nodes[root_id]["height"], cut_info["cut_height"]) * 1.12

    w, h = max(440, int(width)), max(320, int(height))
    left, right, top, bottom = 58.0, 32.0, 62.0, 74.0
    plot_w = w - left - right
    plot_h = h - top - bottom
    n = len(names)
    step_x = plot_w / max(1, n - 1)

    leaf_x = {nid: left + idx * step_x for idx, nid in enumerate(order_ids)}
    node_x: dict[int, float] = dict(leaf_x)
    for m in merges:
        node_x[m["cluster_id"]] = 0.5 * (node_x[m["left"]] + node_x[m["right"]])

    def sy(dist: float) -> float:
        return top + plot_h - (dist / max_h) * plot_h

    assign = cut_info["assignments"]
    parts = [
        f'<svg xmlns="{_SVG_NS}" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-labelledby="dd-title dd-desc" style="font-family:system-ui,sans-serif;background:{th["bg"]}">',
        f'<title id="dd-title">{_esc(title)}</title>',
        f'<desc id="dd-desc">Dendrogram for {n} items using {linkage} linkage cut into {cut_info["cluster_count"]} clusters.</desc>',
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="{th["bg"]}"/>',
        f'<text x="20" y="28" fill="{th["text"]}" font-size="16" font-weight="700">{_esc(title)}</text>',
        f'<text x="20" y="45" fill="{th["muted"]}" font-size="10.5">{n} leaves | linkage: {linkage} | cut: {cut_info["cut_height"]:.2f} ({cut_info["cluster_count"]} clusters)</text>',
    ]

    # Distance grid ticks
    for ti in range(5):
        dv = (ti / 4.0) * max_h
        gy = sy(dv)
        parts.append(f'<line x1="{left:.1f}" y1="{gy:.1f}" x2="{left + plot_w:.1f}" y2="{gy:.1f}" stroke="{th["grid"]}" stroke-width="1"/>')
        parts.append(f'<text x="{left - 8:.1f}" y="{gy + 3.5:.1f}" text-anchor="end" fill="{th["muted"]}" font-size="9">{_fmt_num(dv)}</text>')

    # Branches
    for m in merges:
        cid, u, v, mh = m["cluster_id"], m["left"], m["right"], m["height"]
        x1, y1 = node_x[u], sy(nodes[u]["height"])
        x2, y2 = node_x[v], sy(nodes[v]["height"])
        ym = sy(mh)
        c_set = {assign[names[i]] for i in nodes[cid]["members"]}
        col = th["palette"][next(iter(c_set)) % len(th["palette"])] if (mh <= cut_info["cut_height"] + 1e-9 and len(c_set) == 1) else th["trunk"]
        tip = f"merge #{m['step']}: height={mh:.3f}, size={m['size']}"
        parts.append(
            f'<path d="M{x1:.1f} {y1:.1f} V{ym:.1f} H{x2:.1f} V{y2:.1f}" fill="none" stroke="{col}" stroke-width="2.0" stroke-linejoin="round"><title>{_esc(tip)}</title></path>'
        )

    # Dashed cut-height line
    cy = sy(cut_info["cut_height"])
    parts.append(f'<line x1="{left:.1f}" y1="{cy:.1f}" x2="{left + plot_w:.1f}" y2="{cy:.1f}" stroke="{th["cut"]}" stroke-width="1.4" stroke-dasharray="5 4"/>')
    parts.append(f'<text x="{left + plot_w - 4:.1f}" y="{cy - 5:.1f}" text-anchor="end" fill="{th["cut"]}" font-size="9" font-weight="600">cut {cut_info["cut_height"]:.2f}</text>')

    # Leaf labels & cluster dots
    for nid in order_ids:
        lx = leaf_x[nid]
        nm = names[nid]
        cid = assign[nm]
        col = th["palette"][cid % len(th["palette"])]
        parts.append(f'<circle cx="{lx:.1f}" cy="{top + plot_h:.1f}" r="3.6" fill="{col}"><title>{_esc(nm)} (cluster {cid})</title></circle>')
        short = nm if len(nm) <= 10 else nm[:9] + "…"
        parts.append(f'<text x="{lx:.1f}" y="{top + plot_h + 18:.1f}" text-anchor="middle" fill="{th["text"]}" font-size="9.5" font-weight="600">{_esc(short)}</text>')
        parts.append(f'<text x="{lx:.1f}" y="{top + plot_h + 30:.1f}" text-anchor="middle" fill="{th["muted"]}" font-size="8.5">c{cid}</text>')

    parts.append("</svg>")
    return {
        "leaf_count": n,
        "cluster_count": cut_info["cluster_count"],
        "cut_height": cut_info["cut_height"],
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
        common = dict(
            vectors=payload.get("vectors"),
            labels=payload.get("labels"),
            dist_matrix=payload.get("dist_matrix"),
            linkage=str(payload.get("linkage", "average")),
        )
        if name == "compute_agglomerative_tree":
            res = compute_agglomerative_tree(**common)
        elif name == "cut_dendrogram_clusters":
            res = cut_dendrogram_clusters(**common, cut_height=payload.get("cut_height"), k=payload.get("k"))
        elif name == "compute_cophenetic_corr":
            res = compute_cophenetic_corr(**common)
        elif name == "render_dendrogram_svg":
            res = render_dendrogram_svg(
                **common,
                cut_height=payload.get("cut_height"),
                k=payload.get("k"),
                title=str(payload.get("title", "Hierarchical Dendrogram")),
                theme=str(payload.get("theme", "light")),
                width=int(payload.get("width", 720)), height=int(payload.get("height", 420)),
            )
        elif name == "export_merge_markdown":
            res = export_merge_markdown(**common)
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Hierarchical dendrogram SVG generator")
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
