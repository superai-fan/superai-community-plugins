"""Pure-Python 3.12 stdlib Mermaid subset parser & standalone SVG renderer."""

from __future__ import annotations

import argparse
from collections import deque
import html
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-mermaid-svg-render"

_THEMES: dict[str, dict[str, str]] = {
    "light": {
        "bg": "#ffffff",
        "node_fill": "#f8fafc",
        "node_stroke": "#334155",
        "text": "#0f172a",
        "edge": "#475569",
        "accent": "#2563eb",
    },
    "dark": {
        "bg": "#0f172a",
        "node_fill": "#1e293b",
        "node_stroke": "#64748b",
        "text": "#f1f5f9",
        "edge": "#94a3b8",
        "accent": "#38bdf8",
    },
    "ocean": {
        "bg": "#f0f9ff",
        "node_fill": "#e0f2fe",
        "node_stroke": "#0369a1",
        "text": "#0c4a6e",
        "edge": "#0284c7",
        "accent": "#0ea5e9",
    },
}

_NODE_TOKEN_RE = re.compile(r"^([A-Za-z0-9_]+)(?:\[(.*?)\]|\((.*?)\)|\{(.*?)\})?$")
_FLOW_EDGE_RE = re.compile(
    r"^\s*([A-Za-z0-9_]+(?:\[.*?\]|\(.*?\)|\{.*?\})?)\s*"
    r"(-->|---|-.->)\s*(?:\|([^|]+)\|\s*)?"
    r"([A-Za-z0-9_]+(?:\[.*?\]|\(.*?\)|\{.*?\})?)\s*$"
)
_SEQ_PARTICIPANT_RE = re.compile(r"^\s*(participant|actor)\s+([A-Za-z0-9_]+)(?:\s+as\s+(.+))?\s*$")
_SEQ_MSG_RE = re.compile(r"^\s*([A-Za-z0-9_]+)\s*(-->>|->>|-->|->)\s*([A-Za-z0-9_]+)\s*:\s*(.+?)\s*$")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_mermaid",
        "description": "Parse a Mermaid flowchart (LR/TD/TB) or sequenceDiagram into structured JSON.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string", "description": "Mermaid diagram definition text."}
            },
            "required": ["source"],
            "additionalProperties": False,
        },
    },
    {
        "name": "render_mermaid_svg",
        "description": "Render a Mermaid flowchart or sequenceDiagram into standalone vector SVG.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string", "description": "Mermaid diagram definition text."},
                "theme": {"type": "string", "description": "Color theme: light, dark, or ocean."},
            },
            "required": ["source"],
            "additionalProperties": False,
        },
    },
]


def _parse_node_token(token: str) -> tuple[str, str | None, str]:
    m = _NODE_TOKEN_RE.match(token.strip())
    if not m:
        raise ValueError(f"Invalid flowchart node token: {token!r}")
    node_id, rect, round_, diam = m.groups()
    if rect is not None:
        return node_id, rect.strip(), "rect"
    if round_ is not None:
        return node_id, round_.strip(), "round"
    if diam is not None:
        return node_id, diam.strip(), "diamond"
    return node_id, None, "rect"


def _parse_flowchart(direction: str, lines: list[str]) -> dict[str, Any]:
    nodes: dict[str, dict[str, str]] = {}
    edges: list[dict[str, str]] = []

    def _upsert(node_id: str, label: str | None, shape: str) -> None:
        if node_id not in nodes:
            nodes[node_id] = {"id": node_id, "label": label or node_id, "shape": shape}
        elif label is not None:
            nodes[node_id]["label"] = label
            nodes[node_id]["shape"] = shape

    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("%%"):
            continue
        em = _FLOW_EDGE_RE.match(line)
        if em:
            src_tok, arrow, edge_label, dst_tok = em.groups()
            sid, slabel, sshape = _parse_node_token(src_tok)
            did, dlabel, dshape = _parse_node_token(dst_tok)
            _upsert(sid, slabel, sshape)
            _upsert(did, dlabel, dshape)
            edges.append({
                "source": sid,
                "target": did,
                "label": (edge_label or "").strip(),
                "style": "dashed" if arrow == "-.->" else "solid",
                "arrow": arrow != "---",
            })
        else:
            nid, nlabel, nshape = _parse_node_token(line)
            _upsert(nid, nlabel, nshape)

    if not nodes:
        raise ValueError("Flowchart contains no nodes")
    return {
        "kind": "flowchart",
        "direction": "TD" if direction == "TB" else direction,
        "nodes": list(nodes.values()),
        "edges": edges,
    }


def _parse_sequence(lines: list[str]) -> dict[str, Any]:
    participants: dict[str, dict[str, str]] = {}
    messages: list[dict[str, Any]] = []

    def _ensure(pid: str, label: str | None = None, kind: str = "participant") -> None:
        if pid not in participants:
            participants[pid] = {"id": pid, "label": label or pid, "kind": kind}
        elif label is not None:
            participants[pid]["label"] = label

    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("%%"):
            continue
        pm = _SEQ_PARTICIPANT_RE.match(line)
        if pm:
            pkind, pid, alias = pm.groups()
            _ensure(pid, alias.strip() if alias else pid, pkind)
            continue
        mm = _SEQ_MSG_RE.match(line)
        if mm:
            src, arrow, dst, text = mm.groups()
            _ensure(src)
            _ensure(dst)
            messages.append({
                "source": src,
                "target": dst,
                "text": text.strip(),
                "dashed": arrow.startswith("--"),
            })
            continue
        raise ValueError(f"Unsupported sequenceDiagram line: {line!r}")

    if not participants:
        raise ValueError("Sequence diagram contains no participants")
    return {
        "kind": "sequence",
        "participants": list(participants.values()),
        "messages": messages,
    }


def parse_mermaid(source: str) -> dict[str, Any]:
    if not isinstance(source, str) or not source.strip():
        raise ValueError("Mermaid source must be a non-empty string")
    lines = [ln for ln in source.splitlines() if ln.strip() and not ln.strip().startswith("%%")]
    header = lines[0].strip()
    fm = re.match(r"^(?:flowchart|graph)\s+(LR|TD|TB)$", header)
    if fm:
        return _parse_flowchart(fm.group(1), lines[1:])
    if header == "sequenceDiagram":
        return _parse_sequence(lines[1:])
    raise ValueError(f"Unsupported Mermaid diagram header: {header!r}")


def _assign_layers(nodes: list[dict[str, str]], edges: list[dict[str, str]]) -> dict[str, int]:
    ids = [n["id"] for n in nodes]
    indeg = {nid: 0 for nid in ids}
    adj: dict[str, list[str]] = {nid: [] for nid in ids}
    for e in edges:
        adj[e["source"]].append(e["target"])
        indeg[e["target"]] += 1

    layer = {nid: 0 for nid in ids}
    q = deque(nid for nid in ids if indeg[nid] == 0)
    visited = 0
    while q:
        u = q.popleft()
        visited += 1
        for v in adj[u]:
            if layer[u] + 1 > layer[v]:
                layer[v] = layer[u] + 1
            indeg[v] -= 1
            if indeg[v] == 0:
                q.append(v)
    if visited < len(ids):
        for i, nid in enumerate(ids):
            if indeg[nid] > 0:
                layer[nid] = i
    return layer


def _render_flowchart_svg(ast: dict[str, Any], palette: dict[str, str]) -> dict[str, Any]:
    nodes = ast["nodes"]
    edges = ast["edges"]
    is_lr = ast["direction"] == "LR"
    layers = _assign_layers(nodes, edges)
    grouped: dict[int, list[dict[str, str]]] = {}
    for n in nodes:
        grouped.setdefault(layers[n["id"]], []).append(n)

    node_w, node_h = 132, 46
    gap_main, gap_cross = 68, 36
    pad = 28

    positions: dict[str, tuple[float, float]] = {}
    max_layer = max(grouped.keys())
    max_count = max(len(v) for v in grouped.values())

    for l_idx, items in grouped.items():
        for i, n in enumerate(items):
            if is_lr:
                x = pad + l_idx * (node_w + gap_main)
                y = pad + i * (node_h + gap_cross)
            else:
                x = pad + i * (node_w + gap_cross)
                y = pad + l_idx * (node_h + gap_main)
            positions[n["id"]] = (x, y)

    if is_lr:
        width = pad * 2 + (max_layer + 1) * node_w + max_layer * gap_main
        height = pad * 2 + max_count * node_h + max(0, max_count - 1) * gap_cross
    else:
        width = pad * 2 + max_count * node_w + max(0, max_count - 1) * gap_cross
        height = pad * 2 + (max_layer + 1) * node_h + max_layer * gap_main

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        f'<defs><marker id="arrow" markerWidth="10" markerHeight="10" refX="8" refY="3" orient="auto">'
        f'<path d="M0,0 L0,6 L9,3 z" fill="{palette["edge"]}"/></marker></defs>',
        f'<rect width="{width}" height="{height}" rx="8" fill="{palette["bg"]}"/>',
    ]

    for e in edges:
        sx, sy = positions[e["source"]]
        dx, dy = positions[e["target"]]
        if is_lr:
            x1, y1 = sx + node_w, sy + node_h / 2
            x2, y2 = dx, dy + node_h / 2
        else:
            x1, y1 = sx + node_w / 2, sy + node_h
            x2, y2 = dx + node_w / 2, dy
        dash = ' stroke-dasharray="6,4"' if e["style"] == "dashed" else ""
        marker = ' marker-end="url(#arrow)"' if e["arrow"] else ""
        parts.append(
            f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" '
            f'stroke="{palette["edge"]}" stroke-width="1.8"{dash}{marker}/>'
        )
        if e["label"]:
            mx, my = (x1 + x2) / 2, (y1 + y2) / 2 - 6
            parts.append(
                f'<text x="{mx:.1f}" y="{my:.1f}" fill="{palette["text"]}" '
                f'font-family="system-ui,sans-serif" font-size="11" text-anchor="middle">'
                f'{html.escape(e["label"])}</text>'
            )

    for n in nodes:
        x, y = positions[n["id"]]
        label = html.escape(n["label"])
        if n["shape"] == "diamond":
            cx, cy = x + node_w / 2, y + node_h / 2
            pts = f"{cx:.1f},{y:.1f} {x+node_w:.1f},{cy:.1f} {cx:.1f},{y+node_h:.1f} {x:.1f},{cy:.1f}"
            parts.append(
                f'<polygon points="{pts}" fill="{palette["node_fill"]}" '
                f'stroke="{palette["accent"]}" stroke-width="1.8"/>'
            )
        else:
            rx = "22" if n["shape"] == "round" else "8"
            parts.append(
                f'<rect x="{x:.1f}" y="{y:.1f}" width="{node_w}" height="{node_h}" rx="{rx}" '
                f'fill="{palette["node_fill"]}" stroke="{palette["node_stroke"]}" stroke-width="1.6"/>'
            )
        parts.append(
            f'<text x="{x + node_w / 2:.1f}" y="{y + node_h / 2 + 4:.1f}" fill="{palette["text"]}" '
            f'font-family="system-ui,sans-serif" font-size="12" text-anchor="middle">{label}</text>'
        )

    parts.append("</svg>")
    svg = "".join(parts)
    return {"svg": svg, "width": width, "height": height, "kind": "flowchart"}


def _render_sequence_svg(ast: dict[str, Any], palette: dict[str, str]) -> dict[str, Any]:
    participants = ast["participants"]
    messages = ast["messages"]
    box_w, box_h = 116, 36
    gap_x, step_y = 48, 44
    pad = 28
    width = pad * 2 + len(participants) * box_w + max(0, len(participants) - 1) * gap_x
    height = pad * 2 + box_h + 24 + max(1, len(messages)) * step_y + 20

    xs: dict[str, float] = {}
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        f'<defs><marker id="arrow" markerWidth="10" markerHeight="10" refX="8" refY="3" orient="auto">'
        f'<path d="M0,0 L0,6 L9,3 z" fill="{palette["accent"]}"/></marker></defs>',
        f'<rect width="{width}" height="{height}" rx="8" fill="{palette["bg"]}"/>',
    ]

    for i, p in enumerate(participants):
        x = pad + i * (box_w + gap_x)
        cx = x + box_w / 2
        xs[p["id"]] = cx
        parts.append(
            f'<line x1="{cx:.1f}" y1="{pad + box_h}" x2="{cx:.1f}" y2="{height - pad}" '
            f'stroke="{palette["node_stroke"]}" stroke-width="1.2" stroke-dasharray="4,4"/>'
        )
        parts.append(
            f'<rect x="{x:.1f}" y="{pad}" width="{box_w}" height="{box_h}" rx="6" '
            f'fill="{palette["node_fill"]}" stroke="{palette["accent"]}" stroke-width="1.6"/>'
        )
        parts.append(
            f'<text x="{cx:.1f}" y="{pad + 22}" fill="{palette["text"]}" '
            f'font-family="system-ui,sans-serif" font-size="12" text-anchor="middle">'
            f'{html.escape(p["label"])}</text>'
        )

    for idx, m in enumerate(messages):
        y = pad + box_h + 36 + idx * step_y
        x1, x2 = xs[m["source"]], xs[m["target"]]
        dash = ' stroke-dasharray="5,4"' if m["dashed"] else ""
        parts.append(
            f'<line x1="{x1:.1f}" y1="{y:.1f}" x2="{x2:.1f}" y2="{y:.1f}" '
            f'stroke="{palette["accent"]}" stroke-width="1.6"{dash} marker-end="url(#arrow)"/>'
        )
        parts.append(
            f'<text x="{(x1 + x2) / 2:.1f}" y="{y - 8:.1f}" fill="{palette["text"]}" '
            f'font-family="system-ui,sans-serif" font-size="11" text-anchor="middle">'
            f'{html.escape(m["text"])}</text>'
        )

    parts.append("</svg>")
    svg = "".join(parts)
    return {"svg": svg, "width": width, "height": height, "kind": "sequence"}


def render_mermaid_svg(source: str, theme: str = "light") -> dict[str, Any]:
    if theme not in _THEMES:
        raise ValueError(f"Unsupported theme {theme!r}; expected one of {sorted(_THEMES)}")
    ast = parse_mermaid(source)
    palette = _THEMES[theme]
    rendered = _render_flowchart_svg(ast, palette) if ast["kind"] == "flowchart" else _render_sequence_svg(ast, palette)
    rendered["theme"] = theme
    return rendered


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    args = arguments or {}
    try:
        if tool_name == "parse_mermaid":
            return {"ok": True, "result": parse_mermaid(args["source"])}
        if tool_name == "render_mermaid_svg":
            return {"ok": True, "result": render_mermaid_svg(args["source"], str(args.get("theme", "light")))}
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (KeyError, ValueError, TypeError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SuperAI Mermaid SVG Renderer CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Either --list-tools or --tool is required")
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 1
    result = handle_tool(ns.tool, parsed_args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
