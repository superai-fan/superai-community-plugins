"""Pure-SVG proportional Sankey flow diagram validator, analyzer, and renderer."""

from __future__ import annotations

import argparse
from collections import defaultdict, deque
import html
import json
import sys
from typing import Any

PLUGIN_ID = "superai-svg-sankey-flow"

_THEMES: dict[str, dict[str, Any]] = {
    "light": {
        "bg": "#ffffff",
        "text": "#0f172a",
        "muted": "#475569",
        "palette": ["#2563eb", "#0d9488", "#d97706", "#7c3aed", "#dc2626", "#059669", "#0284c7"],
    },
    "dark": {
        "bg": "#0f172a",
        "text": "#f8fafc",
        "muted": "#94a3b8",
        "palette": ["#60a5fa", "#2dd4bf", "#fbbf24", "#a78bfa", "#f87171", "#34d399", "#38bdf8"],
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_sankey_flows",
        "description": "Validate Sankey links for positive weights, DAG acyclicity, and intermediate flow conservation.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "links": {"type": "array", "items": {"type": "object"}},
                "tolerance": {"type": "number"},
            },
            "required": ["links"],
        },
    },
    {
        "name": "render_sankey_svg",
        "description": "Render a zero-CDN multi-stage Sankey flow diagram SVG with Bezier ribbons.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "links": {"type": "array", "items": {"type": "object"}},
                "title": {"type": "string"},
                "unit": {"type": "string"},
                "width": {"type": "integer"},
                "height": {"type": "integer"},
                "theme": {"type": "string", "enum": ["light", "dark"]},
            },
            "required": ["links"],
        },
    },
    {
        "name": "summarize_sankey_metrics",
        "description": "Compute source/sink nodes, total flow, and top flow edges for a Sankey network.",
        "inputSchema": {
            "type": "object",
            "properties": {"links": {"type": "array", "items": {"type": "object"}}},
            "required": ["links"],
        },
    },
    {
        "name": "render_sankey_markdown",
        "description": "Emit a Markdown summary table of all directed Sankey edges and node shares.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "links": {"type": "array", "items": {"type": "object"}},
                "title": {"type": "string"},
                "unit": {"type": "string"},
            },
            "required": ["links"],
        },
    },
]


def _normalize_links(links: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(links, list) or not links:
        raise ValueError("links must be a non-empty list")
    norm: list[dict[str, Any]] = []
    for idx, raw in enumerate(links):
        if not isinstance(raw, dict):
            raise ValueError(f"link at index {idx} must be a dict")
        src = str(raw.get("source") or "").strip()
        dst = str(raw.get("target") or "").strip()
        val = float(raw.get("value", 0))
        if not src or not dst:
            raise ValueError(f"link at index {idx} missing source or target")
        if val <= 0:
            raise ValueError(f"link {src} -> {dst} value must be > 0")
        norm.append({"source": src, "target": dst, "value": val})
    return norm


def _graph_stats(links: list[dict[str, Any]]) -> dict[str, Any]:
    nodes: list[str] = []
    seen: set[str] = set()
    inflow: dict[str, float] = defaultdict(float)
    outflow: dict[str, float] = defaultdict(float)
    adj: dict[str, list[str]] = defaultdict(list)
    indeg: dict[str, int] = defaultdict(int)

    for lk in links:
        for n in (lk["source"], lk["target"]):
            if n not in seen:
                seen.add(n)
                nodes.append(n)
        outflow[lk["source"]] += lk["value"]
        inflow[lk["target"]] += lk["value"]
        adj[lk["source"]].append(lk["target"])
        indeg[lk["target"]] += 1
        indeg.setdefault(lk["source"], indeg[lk["source"]])

    sources = [n for n in nodes if inflow[n] == 0.0 and outflow[n] > 0.0]
    sinks = [n for n in nodes if outflow[n] == 0.0 and inflow[n] > 0.0]
    intermediates = [n for n in nodes if inflow[n] > 0.0 and outflow[n] > 0.0]
    return {
        "nodes": nodes,
        "inflow": inflow,
        "outflow": outflow,
        "adj": adj,
        "indeg": indeg,
        "sources": sources,
        "sinks": sinks,
        "intermediates": intermediates,
    }


def _assign_layers(stats: dict[str, Any]) -> tuple[dict[str, int], list[str]]:
    indeg = dict(stats["indeg"])
    layer: dict[str, int] = {n: 0 for n in stats["nodes"]}
    q = deque(n for n in stats["nodes"] if indeg.get(n, 0) == 0)
    visited = 0
    while q:
        cur = q.popleft()
        visited += 1
        for nxt in stats["adj"].get(cur, []):
            layer[nxt] = max(layer[nxt], layer[cur] + 1)
            indeg[nxt] -= 1
            if indeg[nxt] == 0:
                q.append(nxt)
    cycle_nodes = sorted(n for n, d in indeg.items() if d > 0)
    return layer, cycle_nodes


def validate_sankey_flows(links: list[dict[str, Any]], tolerance: float = 0.01) -> dict[str, Any]:
    """Check acyclicity, self-loops, and intermediate-node flow conservation."""
    norm = _normalize_links(links)
    stats = _graph_stats(norm)
    _, cycle_nodes = _assign_layers(stats)
    issues: list[dict[str, str]] = []

    for lk in norm:
        if lk["source"] == lk["target"]:
            issues.append({"severity": "error", "code": "self_loop", "message": f"Self-loop on node '{lk['source']}'"})
    if cycle_nodes:
        issues.append({"severity": "error", "code": "cycle_detected", "message": f"Cycle involving: {', '.join(cycle_nodes)}"})

    imbalanced: list[str] = []
    for node in stats["intermediates"]:
        diff = abs(stats["inflow"][node] - stats["outflow"][node])
        if diff > tolerance:
            imbalanced.append(node)
            issues.append(
                {
                    "severity": "warning",
                    "code": "flow_imbalance",
                    "message": f"Node '{node}' inflow ({stats['inflow'][node]:g}) != outflow ({stats['outflow'][node]:g})",
                }
            )

    errors = sum(1 for i in issues if i["severity"] == "error")
    return {
        "valid": errors == 0,
        "node_count": len(stats["nodes"]),
        "link_count": len(norm),
        "imbalanced_nodes": imbalanced,
        "cycle_nodes": cycle_nodes,
        "error_count": errors,
        "warning_count": len(issues) - errors,
        "issues": issues,
    }


def summarize_sankey_metrics(links: list[dict[str, Any]]) -> dict[str, Any]:
    """Return flow totals, source/sink breakdown, and largest edges."""
    norm = _normalize_links(links)
    stats = _graph_stats(norm)
    source_total = sum(stats["outflow"][s] for s in stats["sources"])
    sink_total = sum(stats["inflow"][s] for s in stats["sinks"])
    top_links = sorted(norm, key=lambda x: x["value"], reverse=True)[:5]
    return {
        "node_count": len(stats["nodes"]),
        "link_count": len(norm),
        "sources": stats["sources"],
        "sinks": stats["sinks"],
        "source_total": round(source_total, 2),
        "sink_total": round(sink_total, 2),
        "top_links": top_links,
    }


def render_sankey_svg(
    links: list[dict[str, Any]],
    title: str = "Sankey Flow Diagram",
    unit: str = "",
    width: int = 720,
    height: int = 420,
    theme: str = "light",
) -> dict[str, Any]:
    """Render a standalone zero-CDN multi-stage Sankey flow diagram SVG."""
    if theme not in _THEMES:
        raise ValueError(f"Unsupported theme: {theme}")
    norm = _normalize_links(links)
    stats = _graph_stats(norm)
    layer_map, cycle_nodes = _assign_layers(stats)
    if cycle_nodes:
        raise ValueError(f"Cannot render cyclic graph: {', '.join(cycle_nodes)}")

    pal = _THEMES[theme]
    colors = pal["palette"]
    esc = html.escape

    max_layer = max(layer_map.values(), default=0)
    col_nodes: dict[int, list[str]] = defaultdict(list)
    for n in stats["nodes"]:
        col_nodes[layer_map[n]].append(n)

    pad_x = 110.0
    pad_top = 60.0
    pad_bot = 28.0
    node_w = 18.0
    gap = 16.0
    inner_h = max(120.0, height - pad_top - pad_bot)
    inner_w = max(120.0, width - pad_x * 2 - node_w)

    # Choose vertical scale fitting every column cleanly.
    scale_candidates: list[float] = []
    for li in range(max_layer + 1):
        ns = col_nodes[li]
        col_val = sum(max(stats["inflow"][n], stats["outflow"][n]) for n in ns) or 1.0
        avail = max(40.0, inner_h - gap * max(0, len(ns) - 1))
        scale_candidates.append(avail / col_val)
    scale = min(scale_candidates) if scale_candidates else 1.0

    node_color = {n: colors[i % len(colors)] for i, n in enumerate(stats["nodes"])}
    node_pos: dict[str, dict[str, float]] = {}

    for li in range(max_layer + 1):
        ns = col_nodes[li]
        x = pad_x + (inner_w * li / max_layer if max_layer > 0 else inner_w / 2.0)
        tot_h = sum(max(6.0, max(stats["inflow"][n], stats["outflow"][n]) * scale) for n in ns) + gap * max(0, len(ns) - 1)
        y = pad_top + max(0.0, (inner_h - tot_h) / 2.0)
        for n in ns:
            nh = max(6.0, max(stats["inflow"][n], stats["outflow"][n]) * scale)
            node_pos[n] = {"x": x, "y": y, "h": nh, "out_off": 0.0, "in_off": 0.0}
            y += nh + gap

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-label="{esc(title)}">',
        f'<rect width="{width}" height="{height}" rx="12" fill="{pal["bg"]}"/>',
        f'<text x="20" y="34" font-family="system-ui, sans-serif" font-size="18" font-weight="700" fill="{pal["text"]}">{esc(title)}</text>',
    ]

    # Draw Bezier ribbons behind nodes.
    for lk in norm:
        sp = node_pos[lk["source"]]
        dp = node_pos[lk["target"]]
        rh = max(2.0, lk["value"] * scale)
        sy = sp["y"] + sp["out_off"]
        dy = dp["y"] + dp["in_off"]
        sp["out_off"] += rh
        dp["in_off"] += rh
        x1 = sp["x"] + node_w
        x2 = dp["x"]
        cx = (x1 + x2) / 2.0
        d = (
            f"M {x1:.1f} {sy:.1f} C {cx:.1f} {sy:.1f}, {cx:.1f} {dy:.1f}, {x2:.1f} {dy:.1f} "
            f"L {x2:.1f} {dy + rh:.1f} C {cx:.1f} {dy + rh:.1f}, {cx:.1f} {sy + rh:.1f}, {x1:.1f} {sy + rh:.1f} Z"
        )
        tip = f"{lk['source']} -> {lk['target']}: {lk['value']:g}{unit}"
        parts.append(
            f'<path d="{d}" fill="{node_color[lk["source"]]}" fill-opacity="0.38"><title>{esc(tip)}</title></path>'
        )

    # Draw node rectangles and labels.
    for n in stats["nodes"]:
        p = node_pos[n]
        val = max(stats["inflow"][n], stats["outflow"][n])
        fill = node_color[n]
        parts.append(
            f'<rect x="{p["x"]:.1f}" y="{p["y"]:.1f}" width="{node_w:.0f}" height="{p["h"]:.1f}" rx="3" fill="{fill}">'
            f'<title>{esc(n)}: {val:g}{esc(unit)}</title></rect>'
        )
        if layer_map[n] == 0:
            tx, anchor = p["x"] - 8, "end"
        else:
            tx, anchor = p["x"] + node_w + 8, "start"
        parts.append(
            f'<text x="{tx:.1f}" y="{p["y"] + p["h"] / 2 + 4:.1f}" text-anchor="{anchor}" '
            f'font-family="system-ui, sans-serif" font-size="11" font-weight="600" fill="{pal["text"]}">'
            f'{esc(n[:16])} ({val:g}{esc(unit)})</text>'
        )

    parts.append("</svg>")
    return {
        "width": width,
        "height": height,
        "node_count": len(stats["nodes"]),
        "link_count": len(norm),
        "svg": "\n".join(parts),
    }


def render_sankey_markdown(
    links: list[dict[str, Any]],
    title: str = "Sankey Flow Breakdown",
    unit: str = "",
) -> dict[str, Any]:
    """Emit a Markdown edge table with share of source outflow."""
    norm = _normalize_links(links)
    stats = _graph_stats(norm)
    lines = [
        f"# {title}",
        "",
        f"- **Nodes:** {len(stats['nodes'])} | **Edges:** {len(norm)}",
        "",
        "| Source | Target | Value | % of Source |",
        "| --- | --- | ---: | ---: |",
    ]
    for lk in norm:
        src_tot = stats["outflow"][lk["source"]] or 1.0
        pct = (lk["value"] / src_tot) * 100.0
        lines.append(f"| {lk['source']} | {lk['target']} | {lk['value']:g}{unit} | {pct:.1f}% |")
    return {"link_count": len(norm), "markdown": "\n".join(lines) + "\n"}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations."""
    args = arguments or {}
    if name == "validate_sankey_flows":
        return validate_sankey_flows(args.get("links", []), tolerance=float(args.get("tolerance", 0.01)))
    if name == "render_sankey_svg":
        return render_sankey_svg(
            args.get("links", []),
            title=str(args.get("title", "Sankey Flow Diagram")),
            unit=str(args.get("unit", "")),
            width=int(args.get("width", 720)),
            height=int(args.get("height", 420)),
            theme=str(args.get("theme", "light")),
        )
    if name == "summarize_sankey_metrics":
        return summarize_sankey_metrics(args.get("links", []))
    if name == "render_sankey_markdown":
        return render_sankey_markdown(
            args.get("links", []),
            title=str(args.get("title", "Sankey Flow Breakdown")),
            unit=str(args.get("unit", "")),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Sankey flow SVG renderer CLI")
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
