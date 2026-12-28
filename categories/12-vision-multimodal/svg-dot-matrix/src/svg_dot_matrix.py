"""Pure-stdlib Wilkinson dot-plot, 10x10 waffle chart, and pictogram grid SVG generator."""

from __future__ import annotations

import argparse
import html
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-svg-dot-matrix"
_SVG_NS = "http://www.w3.org/2000/svg"

_THEMES: dict[str, dict[str, Any]] = {
    "light": {
        "bg": "#ffffff",
        "empty": "#e2e8f0",
        "grid": "#cbd5e1",
        "text": "#0f172a",
        "muted": "#64748b",
        "palette": ["#2563eb", "#059669", "#d97706", "#7c3aed", "#0891b2", "#db2777", "#65a30d"],
    },
    "dark": {
        "bg": "#0f172a",
        "empty": "#334155",
        "grid": "#475569",
        "text": "#f1f5f9",
        "muted": "#94a3b8",
        "palette": ["#60a5fa", "#34d399", "#fbbf24", "#a78bfa", "#22d3ee", "#f472b6", "#a3e635"],
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_waffle_grid",
        "description": "Allocate exact rows x cols cells across categories using largest-remainder rounding.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "items": {"type": ["object", "array"]},
                "rows": {"type": "integer"},
                "cols": {"type": "integer"},
            },
            "required": ["items"],
        },
    },
    {
        "name": "compute_wilkinson_dots",
        "description": "Bin raw numeric observations into stacked Wilkinson dot-plot columns.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "values": {"type": "array"},
                "bin_width": {"type": "number"},
            },
            "required": ["values"],
        },
    },
    {
        "name": "summarize_composition",
        "description": "Compute exact shares, largest-remainder rounding error, and dominant category.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "items": {"type": ["object", "array"]},
                "total_cells": {"type": "integer"},
            },
            "required": ["items"],
        },
    },
    {
        "name": "render_dot_matrix_svg",
        "description": "Render an accessible dark/light waffle, pictogram grid, or Wilkinson dot-plot SVG.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "mode": {"type": "string", "enum": ["waffle", "dotplot"]},
                "items": {"type": ["object", "array"]},
                "values": {"type": "array"},
                "shape": {"type": "string", "enum": ["square", "circle"]},
                "rows": {"type": "integer"},
                "cols": {"type": "integer"},
                "bin_width": {"type": "number"},
                "title": {"type": "string"},
                "theme": {"type": "string", "enum": ["light", "dark"]},
                "width": {"type": "integer"},
                "height": {"type": "integer"},
            },
        },
    },
    {
        "name": "export_dot_markdown",
        "description": "Export composition allocation as a Markdown table.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "items": {"type": ["object", "array"]},
                "rows": {"type": "integer"},
                "cols": {"type": "integer"},
            },
            "required": ["items"],
        },
    },
]


def _esc(val: Any) -> str:
    return html.escape(str(val), quote=True)


def _fmt_num(val: float) -> str:
    if abs(val) >= 100:
        return f"{val:.0f}"
    return f"{val:.2f}".rstrip("0").rstrip(".") or "0"


def _normalize_items(items: Any) -> list[tuple[str, float]]:
    pairs: list[tuple[str, float]] = []
    if isinstance(items, dict):
        for k, v in items.items():
            lbl, val = str(k).strip(), float(v)
            if not lbl or not math.isfinite(val) or val < 0:
                raise ValueError(f"Invalid item {k!r}")
            pairs.append((lbl, val))
    elif isinstance(items, list):
        for idx, raw in enumerate(items):
            if isinstance(raw, dict) and "label" in raw and "value" in raw:
                lbl, val = str(raw["label"]).strip(), float(raw["value"])
            elif isinstance(raw, (list, tuple)) and len(raw) >= 2:
                lbl, val = str(raw[0]).strip(), float(raw[1])
            else:
                raise ValueError(f"items[{idx}] must be [label, value] or object with label/value")
            if not lbl or not math.isfinite(val) or val < 0:
                raise ValueError(f"items[{idx}] has invalid label or value")
            pairs.append((lbl, val))
    else:
        raise ValueError("items must be an object or array")
    if not pairs:
        raise ValueError("items must not be empty")
    return pairs


def compute_waffle_grid(items: Any, rows: int = 10, cols: int = 10) -> dict[str, Any]:
    """Allocate exact rows x cols cells across categories via largest-remainder rounding."""
    r = max(2, min(20, int(rows)))
    c = max(2, min(30, int(cols)))
    total_cells = r * c
    pairs = _normalize_items(items)
    grand = sum(v for _, v in pairs)
    if grand <= 0:
        raise ValueError("Sum of item values must be greater than zero")

    quotas = [(lbl, val, (val / grand) * total_cells) for lbl, val in pairs]
    floors = [int(math.floor(q)) for _, _, q in quotas]
    remainder_target = total_cells - sum(floors)
    order = sorted(range(len(quotas)), key=lambda i: (-(quotas[i][2] - floors[i]), -quotas[i][1], i))
    for i in order[:remainder_target]:
        floors[i] += 1

    alloc = []
    cells: list[dict[str, Any]] = []
    idx_cell = 0
    for cat_i, ((lbl, val, exact_q), count) in enumerate(zip(quotas, floors)):
        alloc.append({
            "index": cat_i,
            "label": lbl,
            "value": round(val, 4),
            "share_pct": round((val / grand) * 100.0, 2),
            "cells": count,
            "rounding_diff": round(count - exact_q, 4),
        })
        for _ in range(count):
            row_i = idx_cell // c
            col_i = idx_cell % c
            cells.append({"row": r - 1 - row_i, "col": col_i, "category_index": cat_i, "label": lbl})
            idx_cell += 1

    return {
        "rows": r,
        "cols": c,
        "total_cells": total_cells,
        "grand_total": round(grand, 4),
        "allocation": alloc,
        "cells": cells,
    }


def compute_wilkinson_dots(values: list[float], bin_width: float | None = None) -> dict[str, Any]:
    """Bin numeric observations into stacked Wilkinson dot-plot columns."""
    if not isinstance(values, list) or not values:
        raise ValueError("values must be a non-empty list of numbers")
    nums = sorted(float(v) for v in values)
    if not all(math.isfinite(x) for x in nums):
        raise ValueError("values must be finite numbers")
    span = nums[-1] - nums[0]
    if bin_width is None or float(bin_width) <= 0:
        bw = (span / 12.0) if span > 0 else 1.0
    else:
        bw = float(bin_width)

    bins: list[dict[str, Any]] = []
    cur_vals: list[float] = []
    cur_start = nums[0]
    for x in nums:
        if cur_vals and x > cur_start + bw + 1e-12:
            cx = sum(cur_vals) / len(cur_vals)
            bins.append({"x": round(cx, 4), "count": len(cur_vals), "values": cur_vals})
            cur_vals = [x]
            cur_start = x
        else:
            cur_vals.append(x)
    if cur_vals:
        cx = sum(cur_vals) / len(cur_vals)
        bins.append({"x": round(cx, 4), "count": len(cur_vals), "values": cur_vals})

    return {
        "point_count": len(nums),
        "bin_width": round(bw, 4),
        "max_stack": max(b["count"] for b in bins),
        "min_val": nums[0],
        "max_val": nums[-1],
        "bins": bins,
    }


def summarize_composition(items: Any, total_cells: int = 100) -> dict[str, Any]:
    """Summarize exact shares, rounding error, and dominant category."""
    tc = max(4, int(total_cells))
    side = max(2, int(round(math.sqrt(tc))))
    grid = compute_waffle_grid(items, rows=side, cols=max(2, round(tc / side)))
    dom = max(grid["allocation"], key=lambda a: (a["value"], -a["index"]))
    max_err = max(abs(a["rounding_diff"]) for a in grid["allocation"])
    return {
        "category_count": len(grid["allocation"]),
        "total_cells": grid["total_cells"],
        "grand_total": grid["grand_total"],
        "dominant_label": dom["label"],
        "dominant_share_pct": dom["share_pct"],
        "max_rounding_diff": round(max_err, 4),
        "allocation": grid["allocation"],
    }


def export_dot_markdown(items: Any, rows: int = 10, cols: int = 10) -> dict[str, Any]:
    """Export waffle composition allocation as Markdown."""
    grid = compute_waffle_grid(items, rows=rows, cols=cols)
    md = ["| Category | Value | Share | Cells |", "| --- | ---: | ---: | ---: |"]
    for a in grid["allocation"]:
        md.append(f"| {a['label']} | {_fmt_num(a['value'])} | {a['share_pct']:.2f}% | {a['cells']}/{grid['total_cells']} |")
    return {"total_cells": grid["total_cells"], "markdown": "\n".join(md)}


def render_dot_matrix_svg(
    mode: str = "waffle",
    items: Any = None,
    values: list[float] | None = None,
    shape: str = "square",
    rows: int = 10,
    cols: int = 10,
    bin_width: float | None = None,
    title: str = "Dot Matrix Chart",
    theme: str = "light",
    width: int = 620,
    height: int = 380,
) -> dict[str, Any]:
    """Render an accessible dark/light waffle, pictogram grid, or Wilkinson dot-plot SVG."""
    t_key = (theme or "light").strip().lower()
    if t_key not in _THEMES:
        raise ValueError("theme must be 'light' or 'dark'")
    m_key = (mode or "waffle").strip().lower()
    if m_key not in {"waffle", "dotplot"}:
        raise ValueError("mode must be 'waffle' or 'dotplot'")
    sh_key = (shape or "square").strip().lower()
    if sh_key not in {"square", "circle"}:
        raise ValueError("shape must be 'square' or 'circle'")
    th = _THEMES[t_key]
    w, h = max(380, int(width)), max(280, int(height))

    parts = [
        f'<svg xmlns="{_SVG_NS}" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-labelledby="dm-title dm-desc" style="font-family:system-ui,sans-serif;background:{th["bg"]}">',
        f'<title id="dm-title">{_esc(title)}</title>',
    ]

    if m_key == "waffle":
        if items is None:
            raise ValueError("items is required for waffle mode")
        grid = compute_waffle_grid(items, rows=rows, cols=cols)
        parts.append(f'<desc id="dm-desc">{grid["rows"]}x{grid["cols"]} waffle grid across {len(grid["allocation"])} categories.</desc>')
        parts.append(f'<rect x="0" y="0" width="{w}" height="{h}" fill="{th["bg"]}"/>')
        parts.append(f'<text x="20" y="28" fill="{th["text"]}" font-size="16" font-weight="700">{_esc(title)}</text>')
        parts.append(f'<text x="20" y="45" fill="{th["muted"]}" font-size="10.5">{grid["rows"]}x{grid["cols"]} grid ({grid["total_cells"]} units) | total: {_fmt_num(grid["grand_total"])}</text>')

        grid_top = 64.0
        grid_h = h - grid_top - 30.0
        grid_w = min(w * 0.56, grid_h * (grid["cols"] / grid["rows"]))
        cell_s = min(grid_w / grid["cols"], grid_h / grid["rows"])
        gap = max(2.0, cell_s * 0.14)
        tile = cell_s - gap
        gx0 = 24.0
        gy0 = grid_top + (grid_h - cell_s * grid["rows"]) * 0.5

        for cell in grid["cells"]:
            col = th["palette"][cell["category_index"] % len(th["palette"])]
            tx = gx0 + cell["col"] * cell_s
            ty = gy0 + cell["row"] * cell_s
            tip = f"{cell['label']}"
            if sh_key == "circle":
                rad = tile * 0.48
                parts.append(f'<circle cx="{tx + tile * 0.5:.1f}" cy="{ty + tile * 0.5:.1f}" r="{rad:.1f}" fill="{col}"><title>{_esc(tip)}</title></circle>')
            else:
                parts.append(f'<rect x="{tx:.1f}" y="{ty:.1f}" width="{tile:.1f}" height="{tile:.1f}" rx="3" fill="{col}"><title>{_esc(tip)}</title></rect>')

        # Right-hand legend
        lx = gx0 + grid["cols"] * cell_s + 28.0
        ly = gy0 + 14.0
        for a in grid["allocation"]:
            col = th["palette"][a["index"] % len(th["palette"])]
            if sh_key == "circle":
                parts.append(f'<circle cx="{lx + 6:.1f}" cy="{ly - 4:.1f}" r="5.5" fill="{col}"/>')
            else:
                parts.append(f'<rect x="{lx:.1f}" y="{ly - 10:.1f}" width="12" height="12" rx="2.5" fill="{col}"/>')
            parts.append(f'<text x="{lx + 20:.1f}" y="{ly:.1f}" fill="{th["text"]}" font-size="11.5" font-weight="600">{_esc(a["label"])}</text>')
            parts.append(f'<text x="{lx + 20:.1f}" y="{ly + 14:.1f}" fill="{th["muted"]}" font-size="9.5">{_fmt_num(a["value"])} ({a["share_pct"]:.1f}% · {a["cells"]} cells)</text>')
            ly += 34.0
        parts.append("</svg>")
        return {"mode": m_key, "total_cells": grid["total_cells"], "category_count": len(grid["allocation"]), "width": w, "height": h, "theme": t_key, "accessible": True, "svg": "\n".join(parts)}

    if values is None:
        raise ValueError("values is required for dotplot mode")
    dp = compute_wilkinson_dots(values, bin_width=bin_width)
    parts.append(f'<desc id="dm-desc">Wilkinson dot plot of {dp["point_count"]} observations with max stack {dp["max_stack"]}.</desc>')
    parts.append(f'<rect x="0" y="0" width="{w}" height="{h}" fill="{th["bg"]}"/>')
    parts.append(f'<text x="20" y="28" fill="{th["text"]}" font-size="16" font-weight="700">{_esc(title)}</text>')
    parts.append(f'<text x="20" y="45" fill="{th["muted"]}" font-size="10.5">{dp["point_count"]} observations | bin width: {_fmt_num(dp["bin_width"])}</text>')

    left, right, top, bottom = 36.0, 36.0, 66.0, 44.0
    plot_w = w - left - right
    base_y = h - bottom
    span = max(1e-6, dp["max_val"] - dp["min_val"])
    rad = max(3.5, min(11.0, (base_y - top) / max(2, dp["max_stack"] * 2.25)))
    col = th["palette"][0]
    parts.append(f'<line x1="{left:.1f}" y1="{base_y:.1f}" x2="{left + plot_w:.1f}" y2="{base_y:.1f}" stroke="{th["grid"]}" stroke-width="1.4"/>')
    for ti in range(5):
        xv = dp["min_val"] + (ti / 4.0) * span
        tx = left + (ti / 4.0) * plot_w
        parts.append(f'<text x="{tx:.1f}" y="{base_y + 18:.1f}" text-anchor="middle" fill="{th["muted"]}" font-size="9.5">{_fmt_num(xv)}</text>')
    for b in dp["bins"]:
        bx = left + ((b["x"] - dp["min_val"]) / span) * plot_w if span > 1e-6 else left + plot_w * 0.5
        for si in range(b["count"]):
            by = base_y - rad - 3.0 - si * (rad * 2.12)
            tip = f"bin ~{_fmt_num(b['x'])} (n={b['count']})"
            parts.append(f'<circle cx="{bx:.1f}" cy="{by:.1f}" r="{rad:.1f}" fill="{col}"><title>{_esc(tip)}</title></circle>')
    parts.append("</svg>")
    return {"mode": m_key, "point_count": dp["point_count"], "bin_count": len(dp["bins"]), "width": w, "height": h, "theme": t_key, "accessible": True, "svg": "\n".join(parts)}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool invocation."""
    payload = args or {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "compute_waffle_grid":
            res = compute_waffle_grid(payload["items"], rows=int(payload.get("rows", 10)), cols=int(payload.get("cols", 10)))
        elif name == "compute_wilkinson_dots":
            res = compute_wilkinson_dots(payload["values"], bin_width=payload.get("bin_width"))
        elif name == "summarize_composition":
            res = summarize_composition(payload["items"], total_cells=int(payload.get("total_cells", 100)))
        elif name == "render_dot_matrix_svg":
            res = render_dot_matrix_svg(
                mode=str(payload.get("mode", "waffle")),
                items=payload.get("items"), values=payload.get("values"),
                shape=str(payload.get("shape", "square")),
                rows=int(payload.get("rows", 10)), cols=int(payload.get("cols", 10)),
                bin_width=payload.get("bin_width"),
                title=str(payload.get("title", "Dot Matrix Chart")),
                theme=str(payload.get("theme", "light")),
                width=int(payload.get("width", 620)), height=int(payload.get("height", 380)),
            )
        elif name == "export_dot_markdown":
            res = export_dot_markdown(payload["items"], rows=int(payload.get("rows", 10)), cols=int(payload.get("cols", 10)))
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Waffle and dot-plot SVG generator")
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
