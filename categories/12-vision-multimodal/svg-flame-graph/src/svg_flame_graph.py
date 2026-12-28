"""Pure-stdlib folded-stack flamegraph and icicle chart SVG generator."""

from __future__ import annotations

import argparse
import html
import json
import sys
from typing import Any

PLUGIN_ID = "superai-svg-flame-graph"
_SVG_NS = "http://www.w3.org/2000/svg"

_THEMES: dict[str, dict[str, Any]] = {
    "light": {
        "bg": "#ffffff",
        "stroke": "#ffffff",
        "text": "#0f172a",
        "frame_text": "#0f172a",
        "muted": "#64748b",
        "dim": "#cbd5e1",
        "highlight": "#7c3aed",
        "flame": ["#fed7aa", "#fdba74", "#fb923c", "#f97316", "#ea580c", "#facc15"],
        "icicle": ["#bfdbfe", "#93c5fd", "#60a5fa", "#38bdf8", "#22d3ee", "#5eead4"],
    },
    "dark": {
        "bg": "#0f172a",
        "stroke": "#0f172a",
        "text": "#f1f5f9",
        "frame_text": "#0f172a",
        "muted": "#94a3b8",
        "dim": "#334155",
        "highlight": "#e879f9",
        "flame": ["#fde047", "#facc15", "#fb923c", "#f97316", "#ef4444", "#fb7185"],
        "icicle": ["#67e8f9", "#38bdf8", "#60a5fa", "#818cf8", "#a78bfa", "#34d399"],
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_folded_stacks",
        "description": "Parse folded-stack lines ('a;b;c 42') into a hierarchical sample tree with self/total counts.",
        "inputSchema": {
            "type": "object",
            "properties": {"folded": {"type": "string"}},
            "required": ["folded"],
        },
    },
    {
        "name": "build_flame_frames",
        "description": "Lay out width-proportional frames for flame (bottom-up) or icicle (top-down) charts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "folded": {"type": "string"},
                "layout": {"type": "string", "enum": ["flame", "icicle"]},
                "min_pct": {"type": "number"},
            },
            "required": ["folded"],
        },
    },
    {
        "name": "search_stack_frames",
        "description": "Find frames matching a case-insensitive substring and compute matched sample share.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "folded": {"type": "string"},
                "query": {"type": "string"},
            },
            "required": ["folded", "query"],
        },
    },
    {
        "name": "summarize_hotspots",
        "description": "Rank top-K self-time hotspot functions and deepest call stack paths.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "folded": {"type": "string"},
                "top_k": {"type": "integer"},
            },
            "required": ["folded"],
        },
    },
    {
        "name": "render_flame_svg",
        "description": "Render an accessible dark/light flamegraph or icicle chart SVG with optional search highlighting.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "folded": {"type": "string"},
                "layout": {"type": "string", "enum": ["flame", "icicle"]},
                "search": {"type": "string"},
                "title": {"type": "string"},
                "theme": {"type": "string", "enum": ["light", "dark"]},
                "width": {"type": "integer"},
                "min_pct": {"type": "number"},
            },
            "required": ["folded"],
        },
    },
]


def _esc(val: Any) -> str:
    return html.escape(str(val), quote=True)


def _truncate(label: str, px_width: float) -> str:
    max_chars = int((px_width - 8) / 6.2)
    if max_chars <= 2:
        return ""
    if len(label) <= max_chars:
        return label
    return label[: max_chars - 1] + "…"


def _parse_lines(folded: str) -> list[tuple[list[str], int]]:
    if not isinstance(folded, str) or not folded.strip():
        raise ValueError("folded must be a non-empty string of 'a;b;c count' lines")
    entries: list[tuple[list[str], int]] = []
    for raw_line in folded.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.rsplit(None, 1)
        if len(parts) != 2:
            raise ValueError(f"Malformed folded stack line: {line!r}")
        stack_str, count_str = parts
        count = int(count_str)
        if count <= 0:
            raise ValueError(f"Sample count must be positive: {line!r}")
        frames = [f.strip() for f in stack_str.split(";") if f.strip()]
        if not frames:
            raise ValueError(f"Empty stack path: {line!r}")
        entries.append((frames, count))
    if not entries:
        raise ValueError("No valid folded stack entries found")
    return entries


def _build_tree(entries: list[tuple[list[str], int]]) -> dict[str, Any]:
    root: dict[str, Any] = {"name": "all", "total": 0, "self": 0, "children": {}}
    for frames, count in entries:
        root["total"] += count
        node = root
        for fn in frames:
            child = node["children"].setdefault(fn, {"name": fn, "total": 0, "self": 0, "children": {}})
            child["total"] += count
            node = child
        node["self"] += count
    return root


def _node_to_json(node: dict[str, Any]) -> dict[str, Any]:
    children = [_node_to_json(c) for c in sorted(node["children"].values(), key=lambda x: (-x["total"], x["name"]))]
    return {"name": node["name"], "total": node["total"], "self": node["self"], "children": children}


def parse_folded_stacks(folded: str) -> dict[str, Any]:
    """Parse folded-stack text into a hierarchical sample tree."""
    entries = _parse_lines(folded)
    tree = _build_tree(entries)
    max_depth = max(len(frames) for frames, _ in entries)
    return {
        "line_count": len(entries),
        "total_samples": tree["total"],
        "max_depth": max_depth,
        "tree": _node_to_json(tree),
    }


def build_flame_frames(
    folded: str,
    layout: str = "flame",
    min_pct: float = 0.0,
) -> dict[str, Any]:
    """Compute proportional frame coordinates for flame or icicle layout."""
    lay = (layout or "flame").strip().lower()
    if lay not in {"flame", "icicle"}:
        raise ValueError("layout must be 'flame' or 'icicle'")
    entries = _parse_lines(folded)
    root = _build_tree(entries)
    total = root["total"]
    min_p = max(0.0, float(min_pct))
    frames_out: list[dict[str, Any]] = []
    max_depth = 0

    def _walk(node: dict[str, Any], x0: float, depth: int) -> None:
        nonlocal max_depth
        pct = (node["total"] / total) * 100.0
        if depth > 0 and pct < min_p:
            return
        max_depth = max(max_depth, depth)
        w_frac = node["total"] / total
        frames_out.append({
            "name": node["name"],
            "depth": depth,
            "x_frac": round(x0, 6),
            "w_frac": round(w_frac, 6),
            "total": node["total"],
            "self": node["self"],
            "pct": round(pct, 2),
        })
        cursor = x0
        for child in sorted(node["children"].values(), key=lambda c: c["name"]):
            cw = child["total"] / total
            _walk(child, cursor, depth + 1)
            cursor += cw

    _walk(root, 0.0, 0)
    return {
        "layout": lay,
        "total_samples": total,
        "max_depth": max_depth,
        "frame_count": len(frames_out),
        "frames": frames_out,
    }


def search_stack_frames(folded: str, query: str) -> dict[str, Any]:
    """Highlight frames matching a case-insensitive substring and compute merged share."""
    q = str(query or "").strip().lower()
    if not q:
        raise ValueError("query must be a non-empty substring")
    entries = _parse_lines(folded)
    total = sum(c for _, c in entries)
    matched_samples = 0
    matched_names: dict[str, int] = {}
    for frames, count in entries:
        hit = False
        for fn in frames:
            if q in fn.lower():
                hit = True
                matched_names[fn] = matched_names.get(fn, 0) + count
        if hit:
            matched_samples += count
    ranked = [{"name": k, "samples": v, "pct": round((v / total) * 100.0, 2)} for k, v in sorted(matched_names.items(), key=lambda kv: (-kv[1], kv[0]))]
    return {
        "query": query,
        "total_samples": total,
        "matched_samples": matched_samples,
        "matched_pct": round((matched_samples / total) * 100.0, 2),
        "matched_functions": ranked,
    }


def summarize_hotspots(folded: str, top_k: int = 5) -> dict[str, Any]:
    """Rank top-K self-time hotspot functions and deepest call stack paths."""
    entries = _parse_lines(folded)
    total = sum(c for _, c in entries)
    self_map: dict[str, int] = {}
    for frames, count in entries:
        leaf = frames[-1]
        self_map[leaf] = self_map.get(leaf, 0) + count
    k = max(1, min(len(self_map), int(top_k)))
    hotspots = [
        {"name": fn, "self_samples": cnt, "pct": round((cnt / total) * 100.0, 2)}
        for fn, cnt in sorted(self_map.items(), key=lambda kv: (-kv[1], kv[0]))[:k]
    ]
    deepest = sorted(entries, key=lambda e: (-len(e[0]), -e[1]))[0]
    return {
        "total_samples": total,
        "unique_leaves": len(self_map),
        "hotspots": hotspots,
        "deepest_stack": {"depth": len(deepest[0]), "samples": deepest[1], "path": ";".join(deepest[0])},
    }


def render_flame_svg(
    folded: str,
    layout: str = "flame",
    search: str | None = None,
    title: str = "Flame Graph",
    theme: str = "light",
    width: int = 760,
    min_pct: float = 0.0,
) -> dict[str, Any]:
    """Render an accessible dark/light flamegraph or icicle chart SVG."""
    t_key = (theme or "light").strip().lower()
    if t_key not in _THEMES:
        raise ValueError("theme must be 'light' or 'dark'")
    th = _THEMES[t_key]
    data = build_flame_frames(folded, layout=layout, min_pct=min_pct)
    pal = th[data["layout"]]
    q = (search or "").strip().lower()
    match_pct: float | None = None
    if q:
        match_pct = search_stack_frames(folded, q)["matched_pct"]

    w = max(360, int(width))
    pad_x, top_pad, bot_pad = 16.0, 58.0, 28.0
    row_h = 22.0
    row_gap = 2.0
    levels = data["max_depth"] + 1
    h = int(top_pad + levels * (row_h + row_gap) + bot_pad)
    inner_w = w - pad_x * 2

    subtitle = f"{data['total_samples']} samples | {data['frame_count']} frames | layout: {data['layout']}"
    if match_pct is not None:
        subtitle += f" | matched '{search}': {match_pct}%"

    parts = [
        f'<svg xmlns="{_SVG_NS}" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-labelledby="fg-title fg-desc" style="font-family:system-ui,sans-serif;background:{th["bg"]}">',
        f'<title id="fg-title">{_esc(title)}</title>',
        f'<desc id="fg-desc">{_esc(subtitle)}</desc>',
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="{th["bg"]}"/>',
        f'<text x="16" y="26" fill="{th["text"]}" font-size="16" font-weight="700">{_esc(title)}</text>',
        f'<text x="16" y="43" fill="{th["muted"]}" font-size="10.5">{_esc(subtitle)}</text>',
    ]

    for fr in data["frames"]:
        fx = pad_x + fr["x_frac"] * inner_w
        fw = max(1.0, fr["w_frac"] * inner_w)
        if data["layout"] == "flame":
            fy = top_pad + (data["max_depth"] - fr["depth"]) * (row_h + row_gap)
        else:
            fy = top_pad + fr["depth"] * (row_h + row_gap)

        if q:
            hit = q in fr["name"].lower()
            fill = th["highlight"] if hit else th["dim"]
            txt_col = "#ffffff" if hit else th["muted"]
        else:
            fill = pal[fr["depth"] % len(pal)]
            txt_col = th["frame_text"]

        tip = f"{fr['name']} ({fr['total']} samples, {fr['pct']}%, self {fr['self']})"
        parts.append(f'<g><title>{_esc(tip)}</title><rect x="{fx:.1f}" y="{fy:.1f}" width="{fw:.1f}" height="{row_h:.1f}" rx="2" fill="{fill}" stroke="{th["stroke"]}" stroke-width="0.8"/>')
        lbl = _truncate(fr["name"], fw)
        if lbl:
            parts.append(f'<text x="{fx + 4:.1f}" y="{fy + 14.5:.1f}" fill="{txt_col}" font-size="10.5" font-weight="500">{_esc(lbl)}</text>')
        parts.append("</g>")

    parts.append("</svg>")
    return {
        "layout": data["layout"],
        "total_samples": data["total_samples"],
        "frame_count": data["frame_count"],
        "matched_pct": match_pct,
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
        if name == "parse_folded_stacks":
            res = parse_folded_stacks(payload["folded"])
        elif name == "build_flame_frames":
            res = build_flame_frames(
                payload["folded"],
                layout=str(payload.get("layout", "flame")),
                min_pct=float(payload.get("min_pct", 0.0)),
            )
        elif name == "search_stack_frames":
            res = search_stack_frames(payload["folded"], payload["query"])
        elif name == "summarize_hotspots":
            res = summarize_hotspots(payload["folded"], top_k=int(payload.get("top_k", 5)))
        elif name == "render_flame_svg":
            res = render_flame_svg(
                payload["folded"],
                layout=str(payload.get("layout", "flame")),
                search=payload.get("search"),
                title=str(payload.get("title", "Flame Graph")),
                theme=str(payload.get("theme", "light")),
                width=int(payload.get("width", 760)),
                min_pct=float(payload.get("min_pct", 0.0)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Folded-stack flamegraph SVG generator")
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
