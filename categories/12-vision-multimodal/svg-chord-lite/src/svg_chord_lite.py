"""Pure-stdlib Sankey-lite flow and proportional ribbon SVG generator."""

from __future__ import annotations

import argparse
import html
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-svg-chord-lite"
_SVG_NS = "http://www.w3.org/2000/svg"

_THEMES: dict[str, dict[str, Any]] = {
    "light": {
        "bg": "#ffffff",
        "text": "#0f172a",
        "muted": "#64748b",
        "palette": ["#2563eb", "#059669", "#d97706", "#7c3aed", "#0891b2", "#db2777", "#65a30d"],
    },
    "dark": {
        "bg": "#0f172a",
        "text": "#f1f5f9",
        "muted": "#94a3b8",
        "palette": ["#60a5fa", "#34d399", "#fbbf24", "#a78bfa", "#22d3ee", "#f472b6", "#a3e635"],
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_flow_summary",
        "description": "Compute per-node inflow/outflow balances, total volume, and top flows.",
        "inputSchema": {
            "type": "object",
            "properties": {"flows": {"type": "array", "items": {"type": "object"}}},
            "required": ["flows"],
        },
    },
    {
        "name": "compute_sankey_layout",
        "description": "Compute node columns, heights, and proportional ribbon anchor coordinates.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "flows": {"type": "array", "items": {"type": "object"}},
                "width": {"type": "integer"},
                "height": {"type": "integer"},
            },
            "required": ["flows"],
        },
    },
    {
        "name": "render_sankey_svg",
        "description": "Render an accessible dark/light Sankey-lite flow ribbon SVG diagram.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "flows": {"type": "array", "items": {"type": "object"}},
                "title": {"type": "string"},
                "theme": {"type": "string", "enum": ["light", "dark"]},
                "width": {"type": "integer"},
                "height": {"type": "integer"},
            },
            "required": ["flows"],
        },
    },
    {
        "name": "detect_flow_leaks",
        "description": "Flag intermediate nodes whose inflow and outflow are unbalanced.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "flows": {"type": "array", "items": {"type": "object"}},
                "tolerance": {"type": "number"},
            },
            "required": ["flows"],
        },
    },
    {
        "name": "filter_small_flows",
        "description": "Collapse small flows below min_value into an aggregated Other bucket.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "flows": {"type": "array", "items": {"type": "object"}},
                "min_value": {"type": "number"},
                "other_label": {"type": "string"},
            },
            "required": ["flows", "min_value"],
        },
    },
]


def _esc(val: Any) -> str:
    return html.escape(str(val), quote=True)


def _normalize_flows(flows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(flows, list) or not flows:
        raise ValueError("flows must be a non-empty list")
    out: list[dict[str, Any]] = []
    for idx, raw in enumerate(flows):
        if not isinstance(raw, dict):
            raise ValueError(f"flows[{idx}] must be an object")
        src = str(raw.get("source") or raw.get("from") or "").strip()
        dst = str(raw.get("target") or raw.get("to") or "").strip()
        if not src or not dst:
            raise ValueError(f"flows[{idx}] requires 'source' and 'target'")
        if src == dst:
            raise ValueError(f"Self-flow is not supported: {src!r}")
        val = float(raw["value"])
        if not math.isfinite(val) or val <= 0:
            raise ValueError(f"flows[{idx}].value must be a positive finite number")
        out.append({"source": src, "target": dst, "value": val})
    return out


def compute_flow_summary(flows: list[dict[str, Any]]) -> dict[str, Any]:
    """Summarize inflow/outflow balances and top flows."""
    norm = _normalize_flows(flows)
    inflow: dict[str, float] = {}
    outflow: dict[str, float] = {}
    names: list[str] = []
    for f in norm:
        for n in (f["source"], f["target"]):
            if n not in names:
                names.append(n)
        outflow[f["source"]] = outflow.get(f["source"], 0.0) + f["value"]
        inflow[f["target"]] = inflow.get(f["target"], 0.0) + f["value"]

    nodes = []
    for n in names:
        inf, outf = inflow.get(n, 0.0), outflow.get(n, 0.0)
        role = "source" if inf == 0 else ("sink" if outf == 0 else "intermediate")
        nodes.append({"name": n, "role": role, "inflow": round(inf, 4), "outflow": round(outf, 4), "net": round(inf - outf, 4)})
    top_flows = sorted(norm, key=lambda x: x["value"], reverse=True)[:5]
    return {
        "node_count": len(nodes),
        "flow_count": len(norm),
        "total_volume": round(sum(f["value"] for f in norm), 4),
        "nodes": nodes,
        "top_flows": top_flows,
    }


def detect_flow_leaks(flows: list[dict[str, Any]], tolerance: float = 1e-6) -> dict[str, Any]:
    """Detect intermediate nodes with unbalanced inflow vs outflow."""
    summary = compute_flow_summary(flows)
    leaks = []
    for n in summary["nodes"]:
        if n["role"] == "intermediate" and abs(n["net"]) > float(tolerance):
            leaks.append({
                "node": n["name"],
                "inflow": n["inflow"],
                "outflow": n["outflow"],
                "delta": n["net"],
                "kind": "loss" if n["net"] > 0 else "gain",
            })
    return {"balanced": len(leaks) == 0, "leak_count": len(leaks), "leaks": leaks}


def filter_small_flows(
    flows: list[dict[str, Any]],
    min_value: float,
    other_label: str = "Other",
) -> dict[str, Any]:
    """Collapse flows smaller than min_value into an aggregated Other flow."""
    norm = _normalize_flows(flows)
    thr = float(min_value)
    kept: list[dict[str, Any]] = []
    grouped: dict[tuple[str, str], float] = {}
    collapsed = 0
    for f in norm:
        if f["value"] < thr:
            key = (f["source"], other_label)
            grouped[key] = grouped.get(key, 0.0) + f["value"]
            collapsed += 1
        else:
            kept.append(f)
    for (src, dst), val in grouped.items():
        if src != dst:
            kept.append({"source": src, "target": dst, "value": round(val, 4)})
    return {"original_count": len(norm), "collapsed_count": collapsed, "flows": kept}


def _assign_columns(flows: list[dict[str, Any]], names: list[str]) -> dict[str, int]:
    indeg = {n: 0 for n in names}
    adj: dict[str, list[str]] = {n: [] for n in names}
    for f in flows:
        adj[f["source"]].append(f["target"])
        indeg[f["target"]] += 1
    col = {n: 0 for n in names}
    q = [n for n in names if indeg[n] == 0]
    visited = 0
    while q and visited < len(names) * 4:
        u = q.pop(0)
        visited += 1
        for v in adj[u]:
            if col[v] < col[u] + 1:
                col[v] = col[u] + 1
            indeg[v] -= 1
            if indeg[v] == 0:
                q.append(v)
    return col


def compute_sankey_layout(
    flows: list[dict[str, Any]],
    width: int = 720,
    height: int = 420,
) -> dict[str, Any]:
    """Compute node rectangles and proportional ribbon endpoints."""
    norm = _normalize_flows(flows)
    summary = compute_flow_summary(norm)
    names = [n["name"] for n in summary["nodes"]]
    node_val = {n["name"]: max(n["inflow"], n["outflow"]) for n in summary["nodes"]}
    cols = _assign_columns(norm, names)
    max_col = max(cols.values()) if cols else 0

    w = max(360, int(width))
    h = max(240, int(height))
    pad_x, pad_top, pad_bot = 110.0, 62.0, 28.0
    node_w = 18.0
    gap_y = 14.0
    inner_w = max(80.0, w - pad_x * 2 - node_w)
    inner_h = max(80.0, h - pad_top - pad_bot)

    by_col: list[list[str]] = [[] for _ in range(max_col + 1)]
    for n in names:
        by_col[cols[n]].append(n)

    # Determine a global scale so every column fits vertically.
    scale = float("inf")
    for grp in by_col:
        tot = sum(node_val[n] for n in grp)
        avail = max(20.0, inner_h - gap_y * max(0, len(grp) - 1))
        scale = min(scale, avail / max(tot, 1e-9))

    layout_nodes: dict[str, dict[str, Any]] = {}
    for ci, grp in enumerate(by_col):
        x = pad_x + (inner_w * ci / max(1, max_col)) if max_col > 0 else pad_x
        tot_h = sum(node_val[n] * scale for n in grp) + gap_y * max(0, len(grp) - 1)
        cy = pad_top + (inner_h - tot_h) / 2.0
        for n in grp:
            nh = max(6.0, node_val[n] * scale)
            layout_nodes[n] = {"name": n, "column": ci, "x": round(x, 1), "y": round(cy, 1), "width": node_w, "height": round(nh, 1), "value": round(node_val[n], 4)}
            cy += nh + gap_y

    out_offset = {n: layout_nodes[n]["y"] for n in names}
    in_offset = {n: layout_nodes[n]["y"] for n in names}
    ribbons: list[dict[str, Any]] = []
    for f in norm:
        bh = max(2.0, f["value"] * scale)
        sn = layout_nodes[f["source"]]
        tn = layout_nodes[f["target"]]
        y1 = out_offset[f["source"]] + bh / 2.0
        y2 = in_offset[f["target"]] + bh / 2.0
        out_offset[f["source"]] += bh
        in_offset[f["target"]] += bh
        ribbons.append({
            "source": f["source"],
            "target": f["target"],
            "value": f["value"],
            "x1": round(sn["x"] + node_w, 1),
            "y1": round(y1, 1),
            "x2": round(tn["x"], 1),
            "y2": round(y2, 1),
            "thickness": round(bh, 2),
        })

    return {
        "width": w,
        "height": h,
        "column_count": max_col + 1,
        "nodes": list(layout_nodes.values()),
        "ribbons": ribbons,
    }


def render_sankey_svg(
    flows: list[dict[str, Any]],
    title: str = "Flow Diagram",
    theme: str = "light",
    width: int = 720,
    height: int = 420,
) -> dict[str, Any]:
    """Render an accessible dark/light Sankey-lite flow ribbon SVG."""
    t_key = (theme or "light").strip().lower()
    if t_key not in _THEMES:
        raise ValueError("theme must be 'light' or 'dark'")
    th = _THEMES[t_key]
    lay = compute_sankey_layout(flows, width=width, height=height)
    w, h = lay["width"], lay["height"]
    color_map = {n["name"]: th["palette"][i % len(th["palette"])] for i, n in enumerate(lay["nodes"])}

    parts = [
        f'<svg xmlns="{_SVG_NS}" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-labelledby="sk-title sk-desc" style="font-family:system-ui,sans-serif;background:{th["bg"]}">',
        f'<title id="sk-title">{_esc(title)}</title>',
        f'<desc id="sk-desc">Sankey flow diagram with {len(lay["nodes"])} nodes and {len(lay["ribbons"])} ribbons.</desc>',
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="{th["bg"]}"/>',
        f'<text x="20" y="30" fill="{th["text"]}" font-size="16" font-weight="700">{_esc(title)}</text>',
    ]
    for rb in lay["ribbons"]:
        mx = (rb["x1"] + rb["x2"]) / 2.0
        col = color_map[rb["source"]]
        d = f"M {rb['x1']} {rb['y1']} C {mx:.1f} {rb['y1']}, {mx:.1f} {rb['y2']}, {rb['x2']} {rb['y2']}"
        tip = f"{rb['source']} -> {rb['target']}: {rb['value']:g}"
        parts.append(f'<path d="{d}" fill="none" stroke="{col}" stroke-opacity="0.38" stroke-width="{rb["thickness"]:.1f}"><title>{_esc(tip)}</title></path>')

    for nd in lay["nodes"]:
        col = color_map[nd["name"]]
        tip = f"{nd['name']}: {nd['value']:g}"
        parts.append(f'<rect x="{nd["x"]}" y="{nd["y"]}" width="{nd["width"]}" height="{nd["height"]}" rx="3" fill="{col}"><title>{_esc(tip)}</title></rect>')
        if nd["column"] == 0:
            tx, anchor = nd["x"] - 8, "end"
        else:
            tx, anchor = nd["x"] + nd["width"] + 8, "start"
        ty = nd["y"] + nd["height"] / 2.0 + 4.0
        parts.append(f'<text x="{tx:.1f}" y="{ty:.1f}" text-anchor="{anchor}" fill="{th["text"]}" font-size="11.5">{_esc(nd["name"])} ({nd["value"]:g})</text>')

    parts.append("</svg>")
    return {
        "node_count": len(lay["nodes"]),
        "ribbon_count": len(lay["ribbons"]),
        "theme": t_key,
        "width": w,
        "height": h,
        "accessible": True,
        "svg": "\n".join(parts),
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool invocation."""
    payload = args or {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "compute_flow_summary":
            res = compute_flow_summary(payload["flows"])
        elif name == "compute_sankey_layout":
            res = compute_sankey_layout(payload["flows"], width=int(payload.get("width", 720)), height=int(payload.get("height", 420)))
        elif name == "render_sankey_svg":
            res = render_sankey_svg(
                payload["flows"],
                title=str(payload.get("title", "Flow Diagram")),
                theme=str(payload.get("theme", "light")),
                width=int(payload.get("width", 720)),
                height=int(payload.get("height", 420)),
            )
        elif name == "detect_flow_leaks":
            res = detect_flow_leaks(payload["flows"], tolerance=float(payload.get("tolerance", 1e-6)))
        elif name == "filter_small_flows":
            res = filter_small_flows(payload["flows"], payload["min_value"], other_label=str(payload.get("other_label", "Other")))
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Sankey-lite flow ribbon SVG generator")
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
