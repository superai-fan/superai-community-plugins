"""Pure-stdlib squarified treemap layout solver and accessible hierarchical SVG generator."""

from __future__ import annotations

import argparse
import html
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-svg-treemap-gen"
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
        "palette": ["#3b82f6", "#10b981", "#f59e0b", "#8b5cf6", "#06b6d4", "#ec4899", "#84cc16"],
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_treemap_rects",
        "description": "Compute squarified or slice_and_dice treemap rectangles inside a viewport.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "items": {"type": "array", "items": {"type": "object"}},
                "width": {"type": "number"},
                "height": {"type": "number"},
                "algorithm": {"type": "string", "enum": ["squarified", "slice_and_dice"]},
            },
            "required": ["items", "width", "height"],
        },
    },
    {
        "name": "compute_hierarchy_totals",
        "description": "Sum hierarchical tree values and return flattened leaves with percentage shares.",
        "inputSchema": {
            "type": "object",
            "properties": {"root": {"type": "object"}},
            "required": ["root"],
        },
    },
    {
        "name": "render_treemap_svg",
        "description": "Render an accessible dark/light SVG treemap with group colors and label-fit suppression.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "items": {"type": "array", "items": {"type": "object"}},
                "width": {"type": "integer"},
                "height": {"type": "integer"},
                "title": {"type": "string"},
                "theme": {"type": "string", "enum": ["light", "dark"]},
            },
            "required": ["items"],
        },
    },
    {
        "name": "compare_aspect_ratios",
        "description": "Compare squarified vs slice_and_dice layout average and worst aspect ratios.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "items": {"type": "array", "items": {"type": "object"}},
                "width": {"type": "number"},
                "height": {"type": "number"},
            },
            "required": ["items", "width", "height"],
        },
    },
    {
        "name": "filter_top_groups",
        "description": "Collapse tail items below min_share into an 'Other' bucket.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "items": {"type": "array", "items": {"type": "object"}},
                "min_share": {"type": "number"},
                "other_label": {"type": "string"},
            },
            "required": ["items"],
        },
    },
]


def _esc(val: Any) -> str:
    return html.escape(str(val), quote=True)


def _normalize_items(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(items, list) or not items:
        raise ValueError("items must be a non-empty list")
    out: list[dict[str, Any]] = []
    for idx, raw in enumerate(items):
        if not isinstance(raw, dict):
            raise ValueError(f"items[{idx}] must be an object")
        val = float(raw["value"])
        if not math.isfinite(val) or val < 0:
            raise ValueError(f"items[{idx}].value must be a non-negative finite number")
        if val == 0:
            continue
        out.append({
            "label": str(raw.get("label") or raw.get("name") or f"Item {idx + 1}"),
            "value": val,
            "group": str(raw.get("group") or raw.get("category") or "Default"),
        })
    if not out:
        raise ValueError("At least one item must have a positive value")
    return out


def _worst_aspect(row_areas: list[float], side: float) -> float:
    if not row_areas or side <= 1e-9:
        return float("inf")
    s = sum(row_areas)
    w_max = max(row_areas)
    w_min = min(row_areas)
    s2 = side * side
    return max((s2 * w_max) / (s * s), (s * s) / (s2 * max(w_min, 1e-12)))


def _layout_squarified(items: list[dict[str, Any]], x: float, y: float, w: float, h: float) -> list[dict[str, Any]]:
    total = sum(it["value"] for it in items)
    scale = (w * h) / total
    ordered = sorted(
        [{**it, "area": it["value"] * scale} for it in items],
        key=lambda d: d["area"],
        reverse=True,
    )
    rects: list[dict[str, Any]] = []

    def layout_row(row: list[dict[str, Any]], rx: float, ry: float, rw: float, rh: float) -> tuple[float, float, float, float]:
        row_sum = sum(r["area"] for r in row)
        if rw >= rh:
            band_w = row_sum / max(rh, 1e-9)
            cy = ry
            for r in row:
                ch = r["area"] / max(band_w, 1e-9)
                rects.append({**r, "x": rx, "y": cy, "width": band_w, "height": ch})
                cy += ch
            return rx + band_w, ry, max(0.0, rw - band_w), rh
        band_h = row_sum / max(rw, 1e-9)
        cx = rx
        for r in row:
            cw = r["area"] / max(band_h, 1e-9)
            rects.append({**r, "x": cx, "y": ry, "width": cw, "height": band_h})
            cx += cw
        return rx, ry + band_h, rw, max(0.0, rh - band_h)

    rx, ry, rw, rh = x, y, w, h
    idx = 0
    current_row: list[dict[str, Any]] = []
    while idx < len(ordered):
        side = min(rw, rh)
        cand = ordered[idx]
        if not current_row:
            current_row.append(cand)
            idx += 1
            continue
        cur_areas = [r["area"] for r in current_row]
        if _worst_aspect(cur_areas + [cand["area"]], side) <= _worst_aspect(cur_areas, side):
            current_row.append(cand)
            idx += 1
        else:
            rx, ry, rw, rh = layout_row(current_row, rx, ry, rw, rh)
            current_row = []
    if current_row:
        layout_row(current_row, rx, ry, rw, rh)
    return rects


def _layout_slice_and_dice(items: list[dict[str, Any]], x: float, y: float, w: float, h: float) -> list[dict[str, Any]]:
    total = sum(it["value"] for it in items)
    rects: list[dict[str, Any]] = []
    if w >= h:
        cx = x
        for it in items:
            cw = (it["value"] / total) * w
            rects.append({**it, "x": cx, "y": y, "width": cw, "height": h})
            cx += cw
    else:
        cy = y
        for it in items:
            ch = (it["value"] / total) * h
            rects.append({**it, "x": x, "y": cy, "width": w, "height": ch})
            cy += ch
    return rects


def compute_treemap_rects(
    items: list[dict[str, Any]],
    width: float,
    height: float,
    algorithm: str = "squarified",
) -> dict[str, Any]:
    """Compute treemap rectangles inside [0, width] x [0, height]."""
    if algorithm not in ("squarified", "slice_and_dice"):
        raise ValueError("algorithm must be 'squarified' or 'slice_and_dice'")
    w, h = float(width), float(height)
    if w <= 0 or h <= 0:
        raise ValueError("width and height must be positive")
    norm = _normalize_items(items)
    total = sum(it["value"] for it in norm)
    raw_rects = _layout_squarified(norm, 0.0, 0.0, w, h) if algorithm == "squarified" else _layout_slice_and_dice(norm, 0.0, 0.0, w, h)
    aspects: list[float] = []
    out: list[dict[str, Any]] = []
    for r in raw_rects:
        rw, rh = r["width"], r["height"]
        asp = max(rw / max(rh, 1e-9), rh / max(rw, 1e-9))
        aspects.append(asp)
        out.append({
            "label": r["label"],
            "group": r["group"],
            "value": r["value"],
            "share": round(r["value"] / total, 4),
            "x": round(r["x"], 2),
            "y": round(r["y"], 2),
            "width": round(rw, 2),
            "height": round(rh, 2),
            "aspect_ratio": round(asp, 3),
        })
    return {
        "algorithm": algorithm,
        "width": w,
        "height": h,
        "total": round(total, 4),
        "rect_count": len(out),
        "mean_aspect_ratio": round(sum(aspects) / len(aspects), 3),
        "worst_aspect_ratio": round(max(aspects), 3),
        "rects": out,
    }


def compute_hierarchy_totals(root: dict[str, Any]) -> dict[str, Any]:
    """Sum nested tree nodes and return flattened leaves with shares."""
    if not isinstance(root, dict) or not root.get("name"):
        raise ValueError("root must be an object with 'name'")
    leaves: list[dict[str, Any]] = []

    def walk(node: dict[str, Any], path: list[str]) -> float:
        children = node.get("children")
        cur_name = str(node.get("name", "node"))
        cur_path = path + [cur_name]
        if children:
            return sum(walk(c, cur_path) for c in children)
        val = float(node.get("value", 0.0))
        if val < 0 or not math.isfinite(val):
            raise ValueError(f"Invalid leaf value at {'/'.join(cur_path)}")
        grp = path[1] if len(path) >= 2 else cur_name
        leaves.append({"label": cur_name, "group": grp, "path": "/".join(cur_path), "value": val})
        return val

    total = walk(root, [])
    if total <= 0:
        raise ValueError("Hierarchy total value must be positive")
    for lf in leaves:
        lf["share"] = round(lf["value"] / total, 4)
    return {"root_name": str(root["name"]), "total": round(total, 4), "leaf_count": len(leaves), "leaves": leaves}


def compare_aspect_ratios(items: list[dict[str, Any]], width: float, height: float) -> dict[str, Any]:
    """Benchmark squarified vs slice_and_dice layout aspect ratios."""
    sq = compute_treemap_rects(items, width, height, algorithm="squarified")
    sd = compute_treemap_rects(items, width, height, algorithm="slice_and_dice")
    winner = "squarified" if sq["mean_aspect_ratio"] <= sd["mean_aspect_ratio"] else "slice_and_dice"
    return {
        "winner": winner,
        "squarified": {"mean": sq["mean_aspect_ratio"], "worst": sq["worst_aspect_ratio"]},
        "slice_and_dice": {"mean": sd["mean_aspect_ratio"], "worst": sd["worst_aspect_ratio"]},
    }


def filter_top_groups(items: list[dict[str, Any]], min_share: float = 0.05, other_label: str = "Other") -> dict[str, Any]:
    """Collapse small tail items below min_share into an 'Other' bucket."""
    norm = _normalize_items(items)
    total = sum(it["value"] for it in norm)
    kept: list[dict[str, Any]] = []
    other_sum = 0.0
    collapsed = 0
    for it in norm:
        if it["value"] / total < float(min_share):
            other_sum += it["value"]
            collapsed += 1
        else:
            kept.append(it)
    if other_sum > 0:
        kept.append({"label": other_label, "value": round(other_sum, 4), "group": other_label})
    return {"original_count": len(norm), "collapsed_count": collapsed, "items": kept}


def render_treemap_svg(
    items: list[dict[str, Any]],
    width: int = 680,
    height: int = 420,
    title: str = "Treemap",
    theme: str = "light",
) -> dict[str, Any]:
    """Render an accessible dark/light squarified treemap SVG."""
    t_key = (theme or "light").strip().lower()
    if t_key not in _THEMES:
        raise ValueError("theme must be 'light' or 'dark'")
    th = _THEMES[t_key]
    w, h = max(240, int(width)), max(180, int(height))
    pad, top = 16, 48
    layout = compute_treemap_rects(items, w - pad * 2, h - top - pad, algorithm="squarified")
    groups: list[str] = []
    for r in layout["rects"]:
        if r["group"] not in groups:
            groups.append(r["group"])
    cmap = {g: th["palette"][i % len(th["palette"])] for i, g in enumerate(groups)}

    parts = [
        f'<svg xmlns="{_SVG_NS}" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-labelledby="tm-title tm-desc" style="font-family:system-ui,sans-serif;background:{th["bg"]}">',
        f'<title id="tm-title">{_esc(title)}</title>',
        f'<desc id="tm-desc">Squarified treemap with {layout["rect_count"]} rectangles totaling {layout["total"]:g}.</desc>',
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="{th["bg"]}"/>',
        f'<text x="{pad}" y="30" fill="{th["text"]}" font-size="16" font-weight="700">{_esc(title)}</text>',
    ]
    for r in layout["rects"]:
        rx, ry, rw, rh = pad + r["x"], top + r["y"], r["width"], r["height"]
        col = cmap[r["group"]]
        tip = f"{r['label']} [{r['group']}]: {r['value']:g} ({r['share'] * 100:.1f}%)"
        parts.append(f'<rect x="{rx:.1f}" y="{ry:.1f}" width="{rw:.1f}" height="{rh:.1f}" rx="2" fill="{col}" fill-opacity="0.88" stroke="{th["border"]}" stroke-width="1.6"><title>{_esc(tip)}</title></rect>')
        # Label-fit suppression for small cells.
        if rw >= 54 and rh >= 32:
            parts.append(f'<text x="{rx + 8:.1f}" y="{ry + 18:.1f}" fill="#ffffff" font-size="11.5" font-weight="600">{_esc(r["label"][:int(rw // 7)])}</text>')
            if rh >= 44:
                parts.append(f'<text x="{rx + 8:.1f}" y="{ry + 33:.1f}" fill="#ffffff" fill-opacity="0.88" font-size="10">{r["share"] * 100:.1f}%</text>')
    parts.append("</svg>")
    return {
        "rect_count": layout["rect_count"],
        "width": w,
        "height": h,
        "theme": t_key,
        "mean_aspect_ratio": layout["mean_aspect_ratio"],
        "accessible": True,
        "svg": "\n".join(parts),
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool invocation."""
    payload = args or {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "compute_treemap_rects":
            res = compute_treemap_rects(
                payload["items"],
                payload["width"],
                payload["height"],
                algorithm=str(payload.get("algorithm", "squarified")),
            )
        elif name == "compute_hierarchy_totals":
            res = compute_hierarchy_totals(payload["root"])
        elif name == "render_treemap_svg":
            res = render_treemap_svg(
                payload["items"],
                width=int(payload.get("width", 680)),
                height=int(payload.get("height", 420)),
                title=str(payload.get("title", "Treemap")),
                theme=str(payload.get("theme", "light")),
            )
        elif name == "compare_aspect_ratios":
            res = compare_aspect_ratios(payload["items"], payload["width"], payload["height"])
        elif name == "filter_top_groups":
            res = filter_top_groups(
                payload["items"],
                min_share=float(payload.get("min_share", 0.05)),
                other_label=str(payload.get("other_label", "Other")),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Squarified treemap SVG generator")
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
