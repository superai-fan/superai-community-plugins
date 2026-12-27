"""Pure-stdlib CSS Flexbox-lite and 2D Grid box-model constraint layout solver."""

from __future__ import annotations

import argparse
import html
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-box-layout-solver"
_SVG_NS = "http://www.w3.org/2000/svg"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "solve_flex_layout",
        "description": "Solve Flexbox-lite row/column box constraints with grow, shrink, min/max, gap, and padding.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "width": {"type": "number"},
                "height": {"type": "number"},
                "items": {"type": "array", "items": {"type": "object"}},
                "direction": {"type": "string", "enum": ["row", "column"]},
                "gap": {"type": "number"},
                "padding": {"type": "number"},
                "justify_content": {"type": "string", "enum": ["start", "center", "end", "space-between", "space-around"]},
                "align_items": {"type": "string", "enum": ["stretch", "start", "center", "end"]},
            },
            "required": ["width", "height", "items"],
        },
    },
    {
        "name": "solve_grid_2d",
        "description": "Solve 2D grid tracks (numeric px or '<n>fr' strings) with col_span/row_span.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "width": {"type": "number"},
                "height": {"type": "number"},
                "columns": {"type": "array"},
                "rows": {"type": "array"},
                "items": {"type": "array", "items": {"type": "object"}},
                "gap": {"type": "number"},
                "padding": {"type": "number"},
            },
            "required": ["width", "height", "columns", "rows", "items"],
        },
    },
    {
        "name": "audit_layout_rects",
        "description": "Audit resolved layout rects for overflow, overlap, clipping, and zero-area collapses.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "container_width": {"type": "number"},
                "container_height": {"type": "number"},
                "rects": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["container_width", "container_height", "rects"],
        },
    },
    {
        "name": "render_wireframe_svg",
        "description": "Render an accessible dark/light SVG wireframe for container and resolved child rects.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "container_width": {"type": "number"},
                "container_height": {"type": "number"},
                "rects": {"type": "array", "items": {"type": "object"}},
                "padding": {"type": "number"},
                "theme": {"type": "string", "enum": ["light", "dark"]},
                "title": {"type": "string"},
            },
            "required": ["container_width", "container_height", "rects"],
        },
    },
    {
        "name": "compare_viewports",
        "description": "Evaluate the same flex layout across multiple viewport widths.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "viewports": {"type": "array", "items": {"type": "number"}},
                "height": {"type": "number"},
                "items": {"type": "array", "items": {"type": "object"}},
                "gap": {"type": "number"},
                "padding": {"type": "number"},
            },
            "required": ["viewports", "height", "items"],
        },
    },
]


def _esc(val: Any) -> str:
    return html.escape(str(val), quote=True)


def _clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def _resolve_track_sizes(tracks: list[Any], avail: float, gap: float) -> list[float]:
    if not tracks:
        raise ValueError("tracks must be non-empty")
    usable = max(0.0, avail - gap * max(0, len(tracks) - 1))
    fixed_total = 0.0
    fr_total = 0.0
    parsed: list[tuple[str, float]] = []
    for t in tracks:
        if isinstance(t, (int, float)):
            v = max(0.0, float(t))
            fixed_total += v
            parsed.append(("px", v))
        else:
            s = str(t).strip().lower()
            if s.endswith("fr"):
                fr = max(0.0, float(s[:-2] or "1"))
                fr_total += fr
                parsed.append(("fr", fr))
            elif s.endswith("px"):
                v = max(0.0, float(s[:-2]))
                fixed_total += v
                parsed.append(("px", v))
            elif s == "auto":
                fr_total += 1.0
                parsed.append(("fr", 1.0))
            else:
                raise ValueError(f"Unsupported track size: {t!r}")
    rem = max(0.0, usable - fixed_total)
    return [
        round(v, 3) if kind == "px" else round((rem * (v / fr_total) if fr_total > 0 else 0.0), 3)
        for kind, v in parsed
    ]


def solve_flex_layout(
    width: float,
    height: float,
    items: list[dict[str, Any]],
    direction: str = "row",
    gap: float = 0.0,
    padding: float = 0.0,
    justify_content: str = "start",
    align_items: str = "stretch",
) -> dict[str, Any]:
    """Solve Flexbox-lite 1D/cross-axis box layout constraints."""
    cw, ch = float(width), float(height)
    if cw <= 0 or ch <= 0:
        raise ValueError("width and height must be positive")
    if direction not in ("row", "column"):
        raise ValueError("direction must be 'row' or 'column'")
    if justify_content not in ("start", "center", "end", "space-between", "space-around"):
        raise ValueError("Unsupported justify_content value")
    if align_items not in ("stretch", "start", "center", "end"):
        raise ValueError("Unsupported align_items value")
    if not isinstance(items, list) or not items:
        raise ValueError("items must be a non-empty list")

    pad = max(0.0, float(padding))
    g = max(0.0, float(gap))
    inner_w = max(0.0, cw - pad * 2.0)
    inner_h = max(0.0, ch - pad * 2.0)
    main_avail = inner_w if direction == "row" else inner_h
    cross_avail = inner_h if direction == "row" else inner_w

    norm: list[dict[str, Any]] = []
    for idx, raw in enumerate(items):
        if not isinstance(raw, dict):
            raise ValueError(f"items[{idx}] must be an object")
        basis = max(0.0, float(raw.get("basis", 0.0)))
        norm.append({
            "id": str(raw.get("id") or f"item_{idx}"),
            "basis": basis,
            "grow": max(0.0, float(raw.get("grow", 0.0))),
            "shrink": max(0.0, float(raw.get("shrink", 1.0))),
            "min_size": max(0.0, float(raw.get("min_size", 0.0))),
            "max_size": float(raw["max_size"]) if raw.get("max_size") is not None else float("inf"),
            "cross_size": float(raw["cross_size"]) if raw.get("cross_size") is not None else None,
        })

    gaps_total = g * max(0, len(norm) - 1)
    sizes = [_clamp(it["basis"], it["min_size"], it["max_size"]) for it in norm]
    free_space = main_avail - sum(sizes) - gaps_total

    # Iterative flex grow/shrink clamping against min/max bounds.
    if free_space > 1e-6:
        active = {i for i, it in enumerate(norm) if it["grow"] > 0}
        for _ in range(len(norm) + 2):
            if not active or free_space <= 1e-6:
                break
            grow_sum = sum(norm[i]["grow"] for i in active)
            locked = set()
            for i in list(active):
                delta = free_space * (norm[i]["grow"] / grow_sum)
                cand = sizes[i] + delta
                if cand > norm[i]["max_size"]:
                    sizes[i] = norm[i]["max_size"]
                    locked.add(i)
            if not locked:
                for i in active:
                    sizes[i] += free_space * (norm[i]["grow"] / grow_sum)
                free_space = 0.0
                break
            active -= locked
            free_space = main_avail - sum(sizes) - gaps_total
    elif free_space < -1e-6:
        active = {i for i, it in enumerate(norm) if it["shrink"] > 0}
        deficit = -free_space
        for _ in range(len(norm) + 2):
            if not active or deficit <= 1e-6:
                break
            weight_sum = sum(norm[i]["shrink"] * max(sizes[i], 1.0) for i in active)
            locked = set()
            for i in list(active):
                share = deficit * (norm[i]["shrink"] * max(sizes[i], 1.0) / weight_sum)
                cand = sizes[i] - share
                if cand < norm[i]["min_size"]:
                    sizes[i] = norm[i]["min_size"]
                    locked.add(i)
            if not locked:
                for i in active:
                    share = deficit * (norm[i]["shrink"] * max(sizes[i], 1.0) / weight_sum)
                    sizes[i] -= share
                deficit = 0.0
                break
            active -= locked
            deficit = max(0.0, sum(sizes) + gaps_total - main_avail)

    used_main = sum(sizes) + gaps_total
    leftover = max(0.0, main_avail - used_main)
    extra_gap = 0.0
    cursor = pad
    if justify_content == "center":
        cursor += leftover / 2.0
    elif justify_content == "end":
        cursor += leftover
    elif justify_content == "space-between" and len(norm) > 1:
        extra_gap = leftover / (len(norm) - 1)
    elif justify_content == "space-around":
        slot = leftover / len(norm)
        cursor += slot / 2.0
        extra_gap = slot

    rects: list[dict[str, Any]] = []
    for it, m_sz in zip(norm, sizes):
        if align_items == "stretch" and it["cross_size"] is None:
            c_sz = cross_avail
        else:
            c_sz = it["cross_size"] if it["cross_size"] is not None else min(cross_avail, 40.0)
        if align_items == "center":
            c_pos = pad + (cross_avail - c_sz) / 2.0
        elif align_items == "end":
            c_pos = pad + cross_avail - c_sz
        else:
            c_pos = pad

        if direction == "row":
            rx, ry, rw, rh = cursor, c_pos, m_sz, c_sz
        else:
            rx, ry, rw, rh = c_pos, cursor, c_sz, m_sz
        rects.append({
            "id": it["id"],
            "x": round(rx, 2),
            "y": round(ry, 2),
            "width": round(rw, 2),
            "height": round(rh, 2),
        })
        cursor += m_sz + g + extra_gap

    overflow = max(0.0, used_main - main_avail)
    return {
        "direction": direction,
        "container_width": cw,
        "container_height": ch,
        "padding": pad,
        "gap": g,
        "overflow_px": round(overflow, 2),
        "rects": rects,
        "audit": audit_layout_rects(cw, ch, rects),
    }


def solve_grid_2d(
    width: float,
    height: float,
    columns: list[Any],
    rows: list[Any],
    items: list[dict[str, Any]],
    gap: float = 0.0,
    padding: float = 0.0,
) -> dict[str, Any]:
    """Solve 2D CSS-grid-lite tracks and item spans."""
    cw, ch = float(width), float(height)
    pad = max(0.0, float(padding))
    g = max(0.0, float(gap))
    col_w = _resolve_track_sizes(columns, max(0.0, cw - pad * 2), g)
    row_h = _resolve_track_sizes(rows, max(0.0, ch - pad * 2), g)

    col_x = [pad + sum(col_w[:i]) + g * i for i in range(len(col_w))]
    row_y = [pad + sum(row_h[:i]) + g * i for i in range(len(row_h))]

    rects: list[dict[str, Any]] = []
    auto_idx = 0
    for idx, raw in enumerate(items):
        if not isinstance(raw, dict):
            raise ValueError(f"items[{idx}] must be an object")
        r = int(raw.get("row", auto_idx // len(col_w)))
        c = int(raw.get("col", auto_idx % len(col_w)))
        rspan = max(1, int(raw.get("row_span", 1)))
        cspan = max(1, int(raw.get("col_span", 1)))
        if r < 0 or r >= len(row_h) or c < 0 or c >= len(col_w):
            raise ValueError(f"Grid item {raw.get('id', idx)!r} out of track bounds")
        r_end = min(len(row_h), r + rspan)
        c_end = min(len(col_w), c + cspan)
        rw = sum(col_w[c:c_end]) + g * max(0, c_end - c - 1)
        rh = sum(row_h[r:r_end]) + g * max(0, r_end - r - 1)
        rects.append({
            "id": str(raw.get("id") or f"cell_{idx}"),
            "x": round(col_x[c], 2),
            "y": round(row_y[r], 2),
            "width": round(rw, 2),
            "height": round(rh, 2),
        })
        auto_idx += cspan

    return {
        "container_width": cw,
        "container_height": ch,
        "column_widths": col_w,
        "row_heights": row_h,
        "rects": rects,
        "audit": audit_layout_rects(cw, ch, rects),
    }


def audit_layout_rects(
    container_width: float,
    container_height: float,
    rects: list[dict[str, Any]],
) -> dict[str, Any]:
    """Audit rects for overflow, overlap, clipping, and zero-area collapses."""
    cw, ch = float(container_width), float(container_height)
    issues: list[dict[str, Any]] = []
    used_area = 0.0
    for idx, r in enumerate(rects):
        x, y, w, h = float(r["x"]), float(r["y"]), float(r["width"]), float(r["height"])
        rid = str(r.get("id") or f"r{idx}")
        if w <= 0 or h <= 0:
            issues.append({"severity": "high", "code": "zero_area", "id": rid, "message": f"{rid} collapsed to {w}x{h}."})
        else:
            used_area += w * h
        if x < -0.1 or y < -0.1 or x + w > cw + 0.1 or y + h > ch + 0.1:
            issues.append({"severity": "high", "code": "overflow", "id": rid, "message": f"{rid} exceeds container {cw}x{ch}."})

    for i in range(len(rects)):
        a = rects[i]
        ax, ay, aw, ah = float(a["x"]), float(a["y"]), float(a["width"]), float(a["height"])
        for j in range(i + 1, len(rects)):
            b = rects[j]
            bx, by, bw, bh = float(b["x"]), float(b["y"]), float(b["width"]), float(b["height"])
            if ax + 0.5 < bx + bw and ax + aw > bx + 0.5 and ay + 0.5 < by + bh and ay + ah > by + 0.5:
                issues.append({"severity": "medium", "code": "overlap", "pair": [str(a.get("id", i)), str(b.get("id", j))], "message": "Sibling rects overlap."})

    util = round(used_area / max(1.0, cw * ch), 4)
    return {
        "valid": not any(i["severity"] == "high" for i in issues),
        "issue_count": len(issues),
        "utilization": util,
        "issues": issues,
    }


def render_wireframe_svg(
    container_width: float,
    container_height: float,
    rects: list[dict[str, Any]],
    padding: float = 0.0,
    theme: str = "light",
    title: str = "Box Layout Wireframe",
) -> dict[str, Any]:
    """Render an accessible dark/light wireframe SVG."""
    if theme not in ("light", "dark"):
        raise ValueError("theme must be 'light' or 'dark'")
    cw, ch = float(container_width), float(container_height)
    audit = audit_layout_rects(cw, ch, rects)
    overflow_ids = {i.get("id") for i in audit["issues"] if i["code"] == "overflow"}
    bg = "#ffffff" if theme == "light" else "#0f172a"
    box = "#f1f5f9" if theme == "light" else "#1e293b"
    border = "#64748b" if theme == "light" else "#94a3b8"
    txt = "#0f172a" if theme == "light" else "#f1f5f9"
    muted = "#64748b" if theme == "light" else "#94a3b8"
    accent = "#2563eb" if theme == "light" else "#60a5fa"
    danger = "#dc2626" if theme == "light" else "#f87171"

    max_x = max([cw] + [float(r["x"]) + float(r["width"]) for r in rects])
    max_y = max([ch] + [float(r["y"]) + float(r["height"]) for r in rects])
    ox, oy = 24.0, 56.0
    vw = int(math.ceil(max_x)) + 48
    vh = int(math.ceil(max_y)) + 80
    parts = [
        f'<svg xmlns="{_SVG_NS}" viewBox="0 0 {vw} {vh}" width="{vw}" height="{vh}" role="img" aria-label="{_esc(title)}" style="font-family:system-ui,sans-serif;background:{bg}">',
        f'<title>{_esc(title)}</title>',
        f'<rect x="0" y="0" width="{vw}" height="{vh}" fill="{bg}"/>',
        f'<text x="24" y="28" fill="{txt}" font-size="15" font-weight="700">{_esc(title)}</text>',
        f'<text x="24" y="44" fill="{muted}" font-size="11">{cw:g}x{ch:g} | {len(rects)} rects | util {audit["utilization"] * 100:.1f}%</text>',
        f'<rect x="{ox}" y="{oy}" width="{cw}" height="{ch}" fill="{box}" stroke="{border}" stroke-width="1.5" stroke-dasharray="4,3"/>',
    ]
    if padding > 0 and cw > padding * 2 and ch > padding * 2:
        parts.append(f'<rect x="{ox + padding}" y="{oy + padding}" width="{cw - padding * 2}" height="{ch - padding * 2}" fill="none" stroke="{muted}" stroke-opacity="0.4" stroke-dasharray="2,2"/>')
    for idx, r in enumerate(rects):
        rid = str(r.get("id") or f"r{idx}")
        rx, ry, rw, rh = ox + float(r["x"]), oy + float(r["y"]), max(0.0, float(r["width"])), max(0.0, float(r["height"]))
        col = danger if rid in overflow_ids else accent
        tip = f"{rid}: {r['width']}x{r['height']} at ({r['x']}, {r['y']})"
        parts.append(f'<rect x="{rx:.1f}" y="{ry:.1f}" width="{rw:.1f}" height="{rh:.1f}" rx="4" fill="{col}" fill-opacity="0.18" stroke="{col}" stroke-width="1.6"><title>{_esc(tip)}</title></rect>')
        if rw >= 36 and rh >= 20:
            parts.append(f'<text x="{rx + rw / 2:.1f}" y="{ry + rh / 2 + 3.5:.1f}" text-anchor="middle" fill="{txt}" font-size="10.5">{_esc(rid)}</text>')
    parts.append("</svg>")
    return {"width": vw, "height": vh, "accessible": True, "overflow_count": len(overflow_ids), "svg": "\n".join(parts)}


def compare_viewports(
    viewports: list[float],
    height: float,
    items: list[dict[str, Any]],
    gap: float = 0.0,
    padding: float = 0.0,
) -> dict[str, Any]:
    """Evaluate a flex layout across multiple viewport widths."""
    if not isinstance(viewports, list) or not viewports:
        raise ValueError("viewports must be a non-empty list")
    results: list[dict[str, Any]] = []
    failing: list[float] = []
    for vp in viewports:
        vw = float(vp)
        solved = solve_flex_layout(vw, height, items, direction="row", gap=gap, padding=padding)
        ok = solved["audit"]["valid"]
        if not ok:
            failing.append(vw)
        results.append({
            "viewport": vw,
            "valid": ok,
            "overflow_px": solved["overflow_px"],
            "utilization": solved["audit"]["utilization"],
            "issue_count": solved["audit"]["issue_count"],
        })
    return {"viewport_count": len(results), "failing_viewports": failing, "results": results}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool invocation."""
    payload = args or {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "solve_flex_layout":
            res = solve_flex_layout(
                payload["width"],
                payload["height"],
                payload["items"],
                direction=str(payload.get("direction", "row")),
                gap=float(payload.get("gap", 0.0)),
                padding=float(payload.get("padding", 0.0)),
                justify_content=str(payload.get("justify_content", "start")),
                align_items=str(payload.get("align_items", "stretch")),
            )
        elif name == "solve_grid_2d":
            res = solve_grid_2d(
                payload["width"],
                payload["height"],
                payload["columns"],
                payload["rows"],
                payload["items"],
                gap=float(payload.get("gap", 0.0)),
                padding=float(payload.get("padding", 0.0)),
            )
        elif name == "audit_layout_rects":
            res = audit_layout_rects(payload["container_width"], payload["container_height"], payload["rects"])
        elif name == "render_wireframe_svg":
            res = render_wireframe_svg(
                payload["container_width"],
                payload["container_height"],
                payload["rects"],
                padding=float(payload.get("padding", 0.0)),
                theme=str(payload.get("theme", "light")),
                title=str(payload.get("title", "Box Layout Wireframe")),
            )
        elif name == "compare_viewports":
            res = compare_viewports(
                payload["viewports"],
                float(payload["height"]),
                payload["items"],
                gap=float(payload.get("gap", 0.0)),
                padding=float(payload.get("padding", 0.0)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Flex/Grid box layout solver")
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
