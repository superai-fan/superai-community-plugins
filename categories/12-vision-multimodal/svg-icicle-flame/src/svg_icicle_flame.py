"""Pure-stdlib top-down partitioned icicle tree-map explorer SVG generator."""

from __future__ import annotations

import argparse
import html
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-svg-icicle-flame"
_SVG_NS = "http://www.w3.org/2000/svg"

_THEMES: dict[str, dict[str, Any]] = {
    "light": {
        "bg": "#ffffff",
        "stroke": "#ffffff",
        "text": "#0f172a",
        "frame_text": "#0f172a",
        "muted": "#64748b",
        "palette": ["#93c5fd", "#6ee7b7", "#fcd34d", "#c4b5fd", "#67e8f9", "#f9a8d4"],
    },
    "dark": {
        "bg": "#0f172a",
        "stroke": "#0f172a",
        "text": "#f1f5f9",
        "frame_text": "#0f172a",
        "muted": "#94a3b8",
        "palette": ["#60a5fa", "#34d399", "#fbbf24", "#a78bfa", "#22d3ee", "#f472b6"],
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_icicle_partition",
        "description": "Compute proportional (x_frac, w_frac, depth) icicle partitions from a hierarchical tree.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tree": {"type": "object"},
                "min_pct": {"type": "number"},
            },
            "required": ["tree"],
        },
    },
    {
        "name": "find_heavy_subtrees",
        "description": "Rank top-K largest non-root subtrees or leaves and concentration share.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tree": {"type": "object"},
                "top_k": {"type": "integer"},
                "leaves_only": {"type": "boolean"},
            },
            "required": ["tree"],
        },
    },
    {
        "name": "summarize_tree_balance",
        "description": "Compute max depth, leaf count, branching factor, and leaf size skew.",
        "inputSchema": {
            "type": "object",
            "properties": {"tree": {"type": "object"}},
            "required": ["tree"],
        },
    },
    {
        "name": "render_icicle_svg",
        "description": "Render an accessible dark/light top-down icicle partition explorer SVG.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tree": {"type": "object"},
                "title": {"type": "string"},
                "theme": {"type": "string", "enum": ["light", "dark"]},
                "width": {"type": "integer"},
                "min_pct": {"type": "number"},
            },
            "required": ["tree"],
        },
    },
    {
        "name": "export_icicle_markdown",
        "description": "Export largest partitions as a Markdown inventory table.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tree": {"type": "object"},
                "top_k": {"type": "integer"},
            },
            "required": ["tree"],
        },
    },
]


def _esc(val: Any) -> str:
    return html.escape(str(val), quote=True)


def _fmt_num(val: float) -> str:
    if abs(val) >= 100:
        return f"{val:.0f}"
    return f"{val:.2f}".rstrip("0").rstrip(".") or "0"


def _truncate(label: str, px_width: float) -> str:
    max_chars = int((px_width - 8) / 6.3)
    if max_chars <= 2:
        return ""
    if len(label) <= max_chars:
        return label
    return label[: max_chars - 1] + "…"


def _validate_tree(node: Any) -> dict[str, Any]:
    if not isinstance(node, dict):
        raise ValueError("tree must be a node object with 'name' and 'size' or 'children'")
    name = str(node.get("name") or "").strip()
    if not name:
        raise ValueError("Every tree node must have a non-empty 'name'")
    raw_children = node.get("children")
    if raw_children:
        if not isinstance(raw_children, list):
            raise ValueError(f"Node {name!r} children must be a list")
        children = [_validate_tree(ch) for ch in raw_children]
        total = sum(ch["total"] for ch in children)
        own = max(0.0, float(node.get("size", 0.0)))
        if not math.isfinite(own):
            raise ValueError(f"Node {name!r} has non-finite size")
        total += own
        return {"name": name, "own": own, "total": total, "children": children}
    size = float(node.get("size", 0.0))
    if not math.isfinite(size) or size < 0:
        raise ValueError(f"Leaf node {name!r} size must be non-negative and finite")
    return {"name": name, "own": size, "total": size, "children": []}


def compute_icicle_partition(tree: dict[str, Any], min_pct: float = 0.0) -> dict[str, Any]:
    """Compute recursive top-down proportional icicle rectangles."""
    norm = _validate_tree(tree)
    grand = norm["total"]
    if grand <= 0:
        raise ValueError("Tree total size must be greater than zero")
    min_p = max(0.0, float(min_pct))
    rects: list[dict[str, Any]] = []
    max_depth = 0

    def _walk(node: dict[str, Any], x0: float, depth: int, path: str) -> None:
        nonlocal max_depth
        pct = (node["total"] / grand) * 100.0
        if depth > 0 and pct < min_p:
            return
        max_depth = max(max_depth, depth)
        w_frac = node["total"] / grand
        rects.append({
            "name": node["name"],
            "path": path,
            "depth": depth,
            "x_frac": round(x0, 6),
            "w_frac": round(w_frac, 6),
            "size": round(node["total"], 4),
            "pct": round(pct, 2),
            "is_leaf": len(node["children"]) == 0,
        })
        cursor = x0
        for ch in sorted(node["children"], key=lambda c: (-c["total"], c["name"])):
            cw = ch["total"] / grand
            _walk(ch, cursor, depth + 1, f"{path}/{ch['name']}")
            cursor += cw

    _walk(norm, 0.0, 0, norm["name"])
    return {
        "root_name": norm["name"],
        "total_size": round(grand, 4),
        "max_depth": max_depth,
        "rect_count": len(rects),
        "rects": rects,
    }


def find_heavy_subtrees(
    tree: dict[str, Any],
    top_k: int = 5,
    leaves_only: bool = False,
) -> dict[str, Any]:
    """Rank top-K largest non-root nodes or leaves."""
    part = compute_icicle_partition(tree)
    cands = [r for r in part["rects"] if r["depth"] > 0 and (not leaves_only or r["is_leaf"])]
    cands.sort(key=lambda r: (-r["size"], r["path"]))
    k = max(1, min(len(cands), int(top_k))) if cands else 0
    picked = cands[:k]
    return {
        "total_size": part["total_size"],
        "leaves_only": bool(leaves_only),
        "top_share_pct": round(sum(r["pct"] for r in picked), 2),
        "items": picked,
    }


def summarize_tree_balance(tree: dict[str, Any]) -> dict[str, Any]:
    """Compute max depth, leaf count, branching factor, and leaf size skew."""
    part = compute_icicle_partition(tree)
    leaves = [r for r in part["rects"] if r["is_leaf"]]
    internals = [r for r in part["rects"] if not r["is_leaf"]]
    avg_branch = ((len(part["rects"]) - 1) / len(internals)) if internals else 0.0
    leaf_sizes = [l["size"] for l in leaves if l["size"] > 0]
    skew = (max(leaf_sizes) / min(leaf_sizes)) if len(leaf_sizes) >= 2 else 1.0
    return {
        "total_size": part["total_size"],
        "node_count": part["rect_count"],
        "leaf_count": len(leaves),
        "max_depth": part["max_depth"],
        "avg_branching_factor": round(avg_branch, 2),
        "leaf_size_skew": round(skew, 3),
    }


def export_icicle_markdown(tree: dict[str, Any], top_k: int = 8) -> dict[str, Any]:
    """Export top partitions as Markdown table."""
    heavy = find_heavy_subtrees(tree, top_k=top_k, leaves_only=False)
    md = ["| Path | Depth | Size | Share |", "| --- | ---: | ---: | ---: |"]
    for item in heavy["items"]:
        md.append(f"| {item['path']} | {item['depth']} | {_fmt_num(item['size'])} | {item['pct']:.2f}% |")
    return {"total_size": heavy["total_size"], "markdown": "\n".join(md)}


def render_icicle_svg(
    tree: dict[str, Any],
    title: str = "Icicle Partition Explorer",
    theme: str = "light",
    width: int = 760,
    min_pct: float = 0.0,
) -> dict[str, Any]:
    """Render an accessible dark/light top-down icicle partition explorer SVG."""
    t_key = (theme or "light").strip().lower()
    if t_key not in _THEMES:
        raise ValueError("theme must be 'light' or 'dark'")
    th = _THEMES[t_key]
    part = compute_icicle_partition(tree, min_pct=min_pct)
    w = max(420, int(width))
    pad_x, top, bot = 18.0, 58.0, 24.0
    row_h = 30.0
    row_gap = 3.0
    levels = part["max_depth"] + 1
    h = int(top + levels * (row_h + row_gap) + bot)
    inner_w = w - pad_x * 2

    parts = [
        f'<svg xmlns="{_SVG_NS}" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-labelledby="ic-title ic-desc" style="font-family:system-ui,sans-serif;background:{th["bg"]}">',
        f'<title id="ic-title">{_esc(title)}</title>',
        f'<desc id="ic-desc">Icicle partition chart of {_esc(part["root_name"])} totaling {_fmt_num(part["total_size"])} across {part["rect_count"]} nodes.</desc>',
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="{th["bg"]}"/>',
        f'<text x="18" y="26" fill="{th["text"]}" font-size="16" font-weight="700">{_esc(title)}</text>',
        f'<text x="18" y="43" fill="{th["muted"]}" font-size="10.5">root: {_esc(part["root_name"])} | total: {_fmt_num(part["total_size"])} | nodes: {part["rect_count"]} | depth: {part["max_depth"]}</text>',
    ]

    for r in part["rects"]:
        rx = pad_x + r["x_frac"] * inner_w
        rw = max(1.5, r["w_frac"] * inner_w)
        ry = top + r["depth"] * (row_h + row_gap)
        col = th["palette"][r["depth"] % len(th["palette"])]
        tip = f"{r['path']}: {_fmt_num(r['size'])} ({r['pct']:.1f}%)"
        parts.append(f'<g><title>{_esc(tip)}</title>')
        parts.append(f'<rect x="{rx:.1f}" y="{ry:.1f}" width="{rw:.1f}" height="{row_h:.1f}" rx="2.5" fill="{col}" fill-opacity="0.9" stroke="{th["stroke"]}" stroke-width="1"/>')
        lbl = _truncate(f"{r['name']} ({r['pct']:.0f}%)" if rw > 96 else r["name"], rw)
        if lbl:
            parts.append(f'<text x="{rx + 5:.1f}" y="{ry + 19:.1f}" fill="{th["frame_text"]}" font-size="10.5" font-weight="600">{_esc(lbl)}</text>')
        parts.append("</g>")

    parts.append("</svg>")
    return {
        "root_name": part["root_name"],
        "total_size": part["total_size"],
        "rect_count": part["rect_count"],
        "max_depth": part["max_depth"],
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
        if name == "compute_icicle_partition":
            res = compute_icicle_partition(payload["tree"], min_pct=float(payload.get("min_pct", 0.0)))
        elif name == "find_heavy_subtrees":
            res = find_heavy_subtrees(
                payload["tree"], top_k=int(payload.get("top_k", 5)), leaves_only=bool(payload.get("leaves_only", False))
            )
        elif name == "summarize_tree_balance":
            res = summarize_tree_balance(payload["tree"])
        elif name == "render_icicle_svg":
            res = render_icicle_svg(
                payload["tree"],
                title=str(payload.get("title", "Icicle Partition Explorer")),
                theme=str(payload.get("theme", "light")),
                width=int(payload.get("width", 760)),
                min_pct=float(payload.get("min_pct", 0.0)),
            )
        elif name == "export_icicle_markdown":
            res = export_icicle_markdown(payload["tree"], top_k=int(payload.get("top_k", 8)))
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Icicle partition explorer SVG generator")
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
