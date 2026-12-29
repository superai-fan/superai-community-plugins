"""Pure-stdlib hierarchical radial sunburst chart SVG generator."""

from __future__ import annotations

import argparse
import html
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-svg-sunburst-gen"
_SVG_NS = "http://www.w3.org/2000/svg"

_THEMES: dict[str, dict[str, Any]] = {
    "light": {
        "bg": "#ffffff",
        "text": "#0f172a",
        "muted": "#64748b",
        "border": "#ffffff",
        "palette": ["#2563eb", "#059669", "#d97706", "#7c3aed", "#0891b2", "#db2777", "#65a30d"],
    },
    "dark": {
        "bg": "#0f172a",
        "text": "#f1f5f9",
        "muted": "#94a3b8",
        "border": "#0f172a",
        "palette": ["#60a5fa", "#34d399", "#fbbf24", "#a78bfa", "#22d3ee", "#f472b6", "#a3e635"],
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_sunburst_arcs",
        "description": "Compute radial angular arc partitions for a hierarchical tree.",
        "inputSchema": {
            "type": "object",
            "properties": {"root": {"type": "object"}},
            "required": ["root"],
        },
    },
    {
        "name": "compute_hierarchy_summary",
        "description": "Summarize total value, depth, leaf count, and top-level branch shares.",
        "inputSchema": {
            "type": "object",
            "properties": {"root": {"type": "object"}},
            "required": ["root"],
        },
    },
    {
        "name": "render_sunburst_svg",
        "description": "Render an accessible dark/light multi-ring radial sunburst chart SVG.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "root": {"type": "object"},
                "title": {"type": "string"},
                "theme": {"type": "string", "enum": ["light", "dark"]},
                "width": {"type": "integer"},
                "height": {"type": "integer"},
            },
            "required": ["root"],
        },
    },
    {
        "name": "prune_small_branches",
        "description": "Collapse small leaves below min_share into an Other bucket.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "root": {"type": "object"},
                "min_share": {"type": "number"},
                "other_label": {"type": "string"},
            },
            "required": ["root"],
        },
    },
    {
        "name": "export_sunburst_table",
        "description": "Flatten sunburst arcs into rows with depth, share %, and angular span.",
        "inputSchema": {
            "type": "object",
            "properties": {"root": {"type": "object"}},
            "required": ["root"],
        },
    },
]


def _esc(val: Any) -> str:
    return html.escape(str(val), quote=True)


def _norm_tree(node: Any) -> dict[str, Any]:
    if not isinstance(node, dict):
        raise ValueError("Tree node must be an object")
    name = str(node.get("name") or node.get("label") or "Node")
    children_raw = node.get("children")
    if children_raw:
        if not isinstance(children_raw, list):
            raise ValueError(f"children at {name!r} must be a list")
        children = [_norm_tree(c) for c in children_raw]
        total = sum(c["value"] for c in children)
        return {"name": name, "value": total, "children": children}
    val = float(node.get("value", 0.0))
    if not math.isfinite(val) or val < 0:
        raise ValueError(f"Invalid value at leaf {name!r}")
    return {"name": name, "value": val, "children": []}


def compute_sunburst_arcs(root: dict[str, Any]) -> dict[str, Any]:
    """Compute recursive angular partitions for a hierarchical tree."""
    tree = _norm_tree(root)
    if tree["value"] <= 0:
        raise ValueError("Root total value must be positive")
    total = tree["value"]
    arcs: list[dict[str, Any]] = []
    max_depth = 0

    def walk(node: dict[str, Any], depth: int, a0: float, a1: float, top_idx: int) -> None:
        nonlocal max_depth
        if depth > 0:
            max_depth = max(max_depth, depth)
            arcs.append({
                "name": node["name"],
                "depth": depth,
                "top_group_index": top_idx,
                "value": round(node["value"], 4),
                "share_pct": round((node["value"] / total) * 100.0, 2),
                "start_rad": round(a0, 5),
                "end_rad": round(a1, 5),
                "span_deg": round(math.degrees(a1 - a0), 2),
            })
        span = a1 - a0
        cur = a0
        for ci, ch in enumerate(node["children"]):
            if ch["value"] <= 0:
                continue
            ch_span = span * (ch["value"] / node["value"])
            grp = ci if depth == 0 else top_idx
            walk(ch, depth + 1, cur, cur + ch_span, grp)
            cur += ch_span

    walk(tree, 0, -math.pi / 2.0, 1.5 * math.pi, 0)
    return {
        "root_name": tree["name"],
        "total": round(total, 4),
        "max_depth": max_depth,
        "arc_count": len(arcs),
        "arcs": arcs,
    }


def compute_hierarchy_summary(root: dict[str, Any]) -> dict[str, Any]:
    """Summarize hierarchy total, depth, leaf count, and top branches."""
    tree = _norm_tree(root)
    if tree["value"] <= 0:
        raise ValueError("Root total value must be positive")
    leaves = [0]
    max_d = [0]

    def walk(n: dict[str, Any], d: int) -> None:
        max_d[0] = max(max_d[0], d)
        if not n["children"]:
            leaves[0] += 1
        for c in n["children"]:
            walk(c, d + 1)

    walk(tree, 0)
    branches = sorted(
        [{"name": c["name"], "value": round(c["value"], 4), "share_pct": round(c["value"] / tree["value"] * 100.0, 2)} for c in tree["children"]],
        key=lambda x: x["value"],
        reverse=True,
    )
    return {
        "root_name": tree["name"],
        "total": round(tree["value"], 4),
        "max_depth": max_d[0],
        "leaf_count": leaves[0],
        "top_branches": branches,
    }


def prune_small_branches(
    root: dict[str, Any],
    min_share: float = 0.05,
    other_label: str = "Other",
) -> dict[str, Any]:
    """Collapse sibling nodes below min_share of global total into an Other bucket."""
    tree = _norm_tree(root)
    total = tree["value"]
    if total <= 0:
        raise ValueError("Root total value must be positive")
    collapsed = [0]

    def prune(node: dict[str, Any]) -> dict[str, Any]:
        if not node["children"]:
            return {"name": node["name"], "value": node["value"]}
        kept: list[dict[str, Any]] = []
        other_sum = 0.0
        for ch in node["children"]:
            if ch["value"] / total < float(min_share):
                other_sum += ch["value"]
                collapsed[0] += 1
            else:
                kept.append(prune(ch))
        if other_sum > 0:
            kept.append({"name": other_label, "value": round(other_sum, 4)})
        return {"name": node["name"], "children": kept}

    pruned = prune(tree)
    return {"collapsed_count": collapsed[0], "root": pruned}


def export_sunburst_table(root: dict[str, Any]) -> dict[str, Any]:
    """Flatten sunburst arcs into tabular rows."""
    data = compute_sunburst_arcs(root)
    rows = [
        {"name": a["name"], "depth": a["depth"], "value": a["value"], "share_pct": a["share_pct"], "span_deg": a["span_deg"]}
        for a in data["arcs"]
    ]
    return {"row_count": len(rows), "rows": rows}


def _ring_arc_path(cx: float, cy: float, r_in: float, r_out: float, a0: float, a1: float) -> str:
    if a1 - a0 >= 2.0 * math.pi - 1e-4:
        a1 = a0 + 2.0 * math.pi - 1e-3
    large = 1 if (a1 - a0) > math.pi else 0
    ox1, oy1 = cx + r_out * math.cos(a0), cy + r_out * math.sin(a0)
    ox2, oy2 = cx + r_out * math.cos(a1), cy + r_out * math.sin(a1)
    ix2, iy2 = cx + r_in * math.cos(a1), cy + r_in * math.sin(a1)
    ix1, iy1 = cx + r_in * math.cos(a0), cy + r_in * math.sin(a0)
    return (
        f"M {ox1:.2f} {oy1:.2f} A {r_out:.2f} {r_out:.2f} 0 {large} 1 {ox2:.2f} {oy2:.2f} "
        f"L {ix2:.2f} {iy2:.2f} A {r_in:.2f} {r_in:.2f} 0 {large} 0 {ix1:.2f} {iy1:.2f} Z"
    )


def render_sunburst_svg(
    root: dict[str, Any],
    title: str = "Sunburst Chart",
    theme: str = "light",
    width: int = 620,
    height: int = 440,
) -> dict[str, Any]:
    """Render an accessible dark/light multi-ring radial sunburst chart SVG."""
    t_key = (theme or "light").strip().lower()
    if t_key not in _THEMES:
        raise ValueError("theme must be 'light' or 'dark'")
    th = _THEMES[t_key]
    data = compute_sunburst_arcs(root)
    w, h = max(340, int(width)), max(300, int(height))
    legend_w = 155.0
    cx = (w - legend_w) / 2.0
    cy = 48.0 + (h - 64.0) / 2.0
    max_r = max(80.0, min(w - legend_w - 40.0, h - 96.0) / 2.0)
    inner_r = max_r * 0.30
    ring_w = (max_r - inner_r) / max(1, data["max_depth"])

    parts = [
        f'<svg xmlns="{_SVG_NS}" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-labelledby="sb-title sb-desc" style="font-family:system-ui,sans-serif;background:{th["bg"]}">',
        f'<title id="sb-title">{_esc(title)}</title>',
        f'<desc id="sb-desc">Sunburst chart with {data["arc_count"]} arcs totaling {data["total"]:g}.</desc>',
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="{th["bg"]}"/>',
        f'<text x="20" y="30" fill="{th["text"]}" font-size="16" font-weight="700">{_esc(title)}</text>',
    ]
    for arc in data["arcs"]:
        r_in = inner_r + (arc["depth"] - 1) * ring_w
        r_out = r_in + ring_w - 1.5
        col = th["palette"][arc["top_group_index"] % len(th["palette"])]
        opacity = max(0.38, 1.0 - (arc["depth"] - 1) * 0.22)
        d = _ring_arc_path(cx, cy, r_in, r_out, arc["start_rad"], arc["end_rad"])
        tip = f"{arc['name']} (depth {arc['depth']}): {arc['value']:g} ({arc['share_pct']:.1f}%)"
        parts.append(f'<path d="{d}" fill="{col}" fill-opacity="{opacity:.2f}" stroke="{th["border"]}" stroke-width="1.3"><title>{_esc(tip)}</title></path>')

    parts.append(f'<text x="{cx:.1f}" y="{cy - 2:.1f}" text-anchor="middle" fill="{th["text"]}" font-size="18" font-weight="700">{data["total"]:g}</text>')
    parts.append(f'<text x="{cx:.1f}" y="{cy + 14:.1f}" text-anchor="middle" fill="{th["muted"]}" font-size="10.5">{_esc(data["root_name"])}</text>')

    top_arcs = [a for a in data["arcs"] if a["depth"] == 1]
    lx = w - legend_w + 8.0
    ly = max(64.0, cy - len(top_arcs) * 11.0)
    for idx, ta in enumerate(top_arcs):
        col = th["palette"][ta["top_group_index"] % len(th["palette"])]
        ry = ly + idx * 22.0
        parts.append(f'<rect x="{lx:.1f}" y="{ry - 9:.1f}" width="11" height="11" rx="2" fill="{col}"/>')
        parts.append(f'<text x="{lx + 16:.1f}" y="{ry + 1:.1f}" fill="{th["text"]}" font-size="11">{_esc(ta["name"])} ({ta["share_pct"]:.0f}%)</text>')

    parts.append("</svg>")
    return {
        "arc_count": data["arc_count"],
        "max_depth": data["max_depth"],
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
        if name == "compute_sunburst_arcs":
            res = compute_sunburst_arcs(payload["root"])
        elif name == "compute_hierarchy_summary":
            res = compute_hierarchy_summary(payload["root"])
        elif name == "render_sunburst_svg":
            res = render_sunburst_svg(
                payload["root"],
                title=str(payload.get("title", "Sunburst Chart")),
                theme=str(payload.get("theme", "light")),
                width=int(payload.get("width", 620)),
                height=int(payload.get("height", 440)),
            )
        elif name == "prune_small_branches":
            res = prune_small_branches(payload["root"], min_share=float(payload.get("min_share", 0.05)), other_label=str(payload.get("other_label", "Other")))
        elif name == "export_sunburst_table":
            res = export_sunburst_table(payload["root"])
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Radial sunburst chart SVG generator")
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
