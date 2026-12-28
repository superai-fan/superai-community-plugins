"""Pure-stdlib 2D matrix heatmap and side-by-side diff SVG generator."""

from __future__ import annotations

import argparse
import html
import json
import math
import statistics
import sys
from typing import Any

PLUGIN_ID = "superai-svg-diff-heatmap"
_SVG_NS = "http://www.w3.org/2000/svg"

_COLORMAPS: dict[str, list[tuple[int, int, int]]] = {
    "viridis": [(68, 1, 84), (59, 82, 139), (33, 145, 140), (94, 201, 98), (253, 231, 37)],
    "plasma": [(13, 8, 135), (126, 3, 168), (204, 71, 120), (248, 149, 64), (240, 249, 33)],
    "blues": [(239, 246, 255), (147, 197, 253), (59, 130, 246), (29, 78, 216), (30, 58, 138)],
    "coolwarm": [(59, 76, 192), (141, 176, 254), (245, 245, 245), (244, 152, 122), (180, 4, 38)],
    "rdbu": [(178, 24, 43), (239, 138, 98), (247, 247, 247), (103, 169, 207), (33, 102, 172)],
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_matrix_stats",
        "description": "Compute summary stats for a 2D numeric matrix and optional A-vs-B diff metrics.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "matrix": {"type": "array"},
                "compare_with": {"type": "array"},
            },
            "required": ["matrix"],
        },
    },
    {
        "name": "render_heatmap_svg",
        "description": "Render an accessible SVG heatmap with colormap, colorbar, labels, and tooltips.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "matrix": {"type": "array"},
                "row_labels": {"type": "array", "items": {"type": "string"}},
                "col_labels": {"type": "array", "items": {"type": "string"}},
                "colormap": {"type": "string", "enum": list(_COLORMAPS)},
                "title": {"type": "string"},
                "show_values": {"type": "boolean"},
                "theme": {"type": "string", "enum": ["light", "dark"]},
                "cell_size": {"type": "integer"},
            },
            "required": ["matrix"],
        },
    },
    {
        "name": "render_diff_heatmap_svg",
        "description": "Render side-by-side Matrix A, Matrix B, and diverging diff (B - A) SVG heatmap.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "matrix_a": {"type": "array"},
                "matrix_b": {"type": "array"},
                "row_labels": {"type": "array", "items": {"type": "string"}},
                "col_labels": {"type": "array", "items": {"type": "string"}},
                "title": {"type": "string"},
                "diff_threshold": {"type": "number"},
                "theme": {"type": "string", "enum": ["light", "dark"]},
                "cell_size": {"type": "integer"},
            },
            "required": ["matrix_a", "matrix_b"],
        },
    },
    {
        "name": "normalize_matrix",
        "description": "Normalize a 2D numeric matrix via minmax, zscore, or row_sum.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "matrix": {"type": "array"},
                "method": {"type": "string", "enum": ["minmax", "zscore", "row_sum"]},
            },
            "required": ["matrix"],
        },
    },
    {
        "name": "find_hotspots",
        "description": "Rank top-K highest, lowest, or most-changed cells in a matrix or diff pair.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "matrix": {"type": "array"},
                "compare_with": {"type": "array"},
                "row_labels": {"type": "array", "items": {"type": "string"}},
                "col_labels": {"type": "array", "items": {"type": "string"}},
                "top_k": {"type": "integer"},
                "mode": {"type": "string", "enum": ["max", "min", "abs"]},
            },
            "required": ["matrix"],
        },
    },
]


def _esc(val: Any) -> str:
    return html.escape(str(val), quote=True)


def _validate_matrix(mat: Any, name: str = "matrix") -> list[list[float]]:
    if not isinstance(mat, list) or not mat:
        raise ValueError(f"{name} must be a non-empty 2D list")
    rows: list[list[float]] = []
    width: int | None = None
    for r_idx, row in enumerate(mat):
        if not isinstance(row, list) or not row:
            raise ValueError(f"{name}[{r_idx}] must be a non-empty list")
        if width is None:
            width = len(row)
        elif len(row) != width:
            raise ValueError(f"{name} must be rectangular (row {r_idx} has length {len(row)}, expected {width})")
        vals: list[float] = []
        for c_idx, v in enumerate(row):
            if isinstance(v, bool):
                raise ValueError(f"{name}[{r_idx}][{c_idx}] must be numeric")
            num = float(v)
            if not math.isfinite(num):
                raise ValueError(f"{name}[{r_idx}][{c_idx}] must be finite")
            vals.append(num)
        rows.append(vals)
    return rows


def _interpolate_color(t: float, cmap: str) -> tuple[int, int, int]:
    stops = _COLORMAPS[cmap]
    clamped = max(0.0, min(1.0, t))
    pos = clamped * (len(stops) - 1)
    lo = int(math.floor(pos))
    hi = min(len(stops) - 1, lo + 1)
    frac = pos - lo
    r = int(round(stops[lo][0] + (stops[hi][0] - stops[lo][0]) * frac))
    g = int(round(stops[lo][1] + (stops[hi][1] - stops[lo][1]) * frac))
    b = int(round(stops[lo][2] + (stops[hi][2] - stops[lo][2]) * frac))
    return r, g, b


def _hex(rgb: tuple[int, int, int]) -> str:
    return f"#{rgb[0]:02x}{rgb[1]:02x}{rgb[2]:02x}"


def _text_color_for(rgb: tuple[int, int, int]) -> str:
    lum = (0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]) / 255.0
    return "#0f172a" if lum > 0.56 else "#f8fafc"


def _fmt(v: float) -> str:
    if abs(v - round(v)) < 1e-9:
        return str(int(round(v)))
    return f"{v:.2f}".rstrip("0").rstrip(".")


def compute_matrix_stats(matrix: list[list[float]], compare_with: list[list[float]] | None = None) -> dict[str, Any]:
    """Compute matrix descriptive statistics and optional diff metrics."""
    m = _validate_matrix(matrix)
    flat = [v for row in m for v in row]
    out: dict[str, Any] = {
        "shape": [len(m), len(m[0])],
        "min": round(min(flat), 6),
        "max": round(max(flat), 6),
        "mean": round(statistics.fmean(flat), 6),
        "median": round(statistics.median(flat), 6),
        "stdev": round(statistics.pstdev(flat), 6) if len(flat) > 1 else 0.0,
        "sparsity": round(sum(1 for v in flat if v == 0.0) / len(flat), 4),
    }
    if compare_with is not None:
        mb = _validate_matrix(compare_with, "compare_with")
        if len(mb) != len(m) or len(mb[0]) != len(m[0]):
            raise ValueError("compare_with must match matrix shape")
        diffs = [mb[r][c] - m[r][c] for r in range(len(m)) for c in range(len(m[0]))]
        out["diff"] = {
            "mae": round(sum(abs(d) for d in diffs) / len(diffs), 6),
            "rmse": round(math.sqrt(sum(d * d for d in diffs) / len(diffs)), 6),
            "max_abs_diff": round(max(abs(d) for d in diffs), 6),
            "changed_cells": sum(1 for d in diffs if abs(d) > 1e-9),
            "min_diff": round(min(diffs), 6),
            "max_diff": round(max(diffs), 6),
        }
    return out


def normalize_matrix(matrix: list[list[float]], method: str = "minmax") -> dict[str, Any]:
    """Normalize a 2D numeric matrix via minmax, zscore, or row_sum."""
    m = _validate_matrix(matrix)
    flat = [v for row in m for v in row]
    if method == "minmax":
        lo, hi = min(flat), max(flat)
        span = hi - lo if not math.isclose(hi, lo) else 1.0
        out = [[round((v - lo) / span, 6) for v in row] for row in m]
    elif method == "zscore":
        mu = statistics.fmean(flat)
        sd = statistics.pstdev(flat)
        denom = sd if sd > 1e-12 else 1.0
        out = [[round((v - mu) / denom, 6) for v in row] for row in m]
    elif method == "row_sum":
        out = []
        for row in m:
            s = sum(row)
            denom = s if abs(s) > 1e-12 else 1.0
            out.append([round(v / denom, 6) for v in row])
    else:
        raise ValueError("method must be 'minmax', 'zscore', or 'row_sum'")
    return {"method": method, "shape": [len(out), len(out[0])], "matrix": out}


def find_hotspots(
    matrix: list[list[float]],
    compare_with: list[list[float]] | None = None,
    row_labels: list[str] | None = None,
    col_labels: list[str] | None = None,
    top_k: int = 5,
    mode: str = "max",
) -> dict[str, Any]:
    """Rank top-K highest, lowest, or largest-magnitude cells."""
    m = _validate_matrix(matrix)
    if mode not in ("max", "min", "abs"):
        raise ValueError("mode must be 'max', 'min', or 'abs'")
    target = m
    if compare_with is not None:
        mb = _validate_matrix(compare_with, "compare_with")
        if len(mb) != len(m) or len(mb[0]) != len(m[0]):
            raise ValueError("compare_with must match matrix shape")
        target = [[mb[r][c] - m[r][c] for c in range(len(m[0]))] for r in range(len(m))]
        if mode == "max":
            mode = "abs"

    cells: list[dict[str, Any]] = []
    for r in range(len(target)):
        rl = row_labels[r] if row_labels and r < len(row_labels) else f"R{r}"
        for c in range(len(target[0])):
            cl = col_labels[c] if col_labels and c < len(col_labels) else f"C{c}"
            cells.append({"row": r, "col": c, "row_label": rl, "col_label": cl, "value": round(target[r][c], 6)})

    if mode == "abs":
        cells.sort(key=lambda x: abs(x["value"]), reverse=True)
    elif mode == "min":
        cells.sort(key=lambda x: x["value"])
    else:
        cells.sort(key=lambda x: x["value"], reverse=True)
    k = max(1, min(len(cells), int(top_k)))
    return {"mode": mode, "is_diff": compare_with is not None, "hotspots": cells[:k]}


def _render_grid_group(
    mat: list[list[float]],
    x0: float,
    y0: float,
    cs: int,
    cmap: str,
    lo: float,
    hi: float,
    row_labels: list[str],
    col_labels: list[str],
    show_values: bool,
    txt_color: str,
    muted_color: str,
    panel_title: str = "",
    highlight_mask: list[list[bool]] | None = None,
) -> list[str]:
    parts: list[str] = []
    rows, cols = len(mat), len(mat[0])
    span = hi - lo if not math.isclose(hi, lo) else 1.0
    if panel_title:
        parts.append(f'<text x="{x0 + (cols * cs) / 2:.1f}" y="{y0 - 22}" text-anchor="middle" fill="{txt_color}" font-size="12" font-weight="600">{_esc(panel_title)}</text>')
    for c in range(cols):
        parts.append(f'<text x="{x0 + c * cs + cs / 2:.1f}" y="{y0 - 6}" text-anchor="middle" fill="{muted_color}" font-size="10">{_esc(col_labels[c])}</text>')
    for r in range(rows):
        if row_labels:
            parts.append(f'<text x="{x0 - 8}" y="{y0 + r * cs + cs / 2 + 3.5:.1f}" text-anchor="end" fill="{muted_color}" font-size="10">{_esc(row_labels[r])}</text>')
        for c in range(cols):
            val = mat[r][c]
            rgb = _interpolate_color((val - lo) / span, cmap)
            fg = _text_color_for(rgb)
            cx = x0 + c * cs
            cy = y0 + r * cs
            flagged = bool(highlight_mask and highlight_mask[r][c])
            stroke = "#f59e0b" if flagged else "rgba(255,255,255,0.22)"
            sw = 2.2 if flagged else 0.8
            tip = f"{row_labels[r] if row_labels else r}, {col_labels[c]}: {_fmt(val)}"
            parts.append(f'<rect x="{cx:.1f}" y="{cy:.1f}" width="{cs}" height="{cs}" fill="{_hex(rgb)}" stroke="{stroke}" stroke-width="{sw}"><title>{_esc(tip)}</title></rect>')
            if show_values and cs >= 30:
                parts.append(f'<text x="{cx + cs / 2:.1f}" y="{cy + cs / 2 + 3.5:.1f}" text-anchor="middle" fill="{fg}" font-size="10">{_fmt(val)}</text>')
    return parts


def render_heatmap_svg(
    matrix: list[list[float]],
    row_labels: list[str] | None = None,
    col_labels: list[str] | None = None,
    colormap: str = "viridis",
    title: str = "Matrix Heatmap",
    show_values: bool = True,
    theme: str = "light",
    cell_size: int = 52,
) -> dict[str, Any]:
    """Render an accessible SVG heatmap for a single 2D matrix."""
    if colormap not in _COLORMAPS:
        raise ValueError(f"colormap must be one of {list(_COLORMAPS)}")
    if theme not in ("light", "dark"):
        raise ValueError("theme must be 'light' or 'dark'")
    m = _validate_matrix(matrix)
    rows, cols = len(m), len(m[0])
    cs = max(20, min(96, int(cell_size)))
    rl = [str(row_labels[i]) if row_labels and i < len(row_labels) else f"R{i}" for i in range(rows)]
    cl = [str(col_labels[i]) if col_labels and i < len(col_labels) else f"C{i}" for i in range(cols)]
    flat = [v for row in m for v in row]
    lo, hi = min(flat), max(flat)
    bg = "#ffffff" if theme == "light" else "#0f172a"
    txt = "#0f172a" if theme == "light" else "#f1f5f9"
    muted = "#64748b" if theme == "light" else "#94a3b8"
    left = max(48, max(len(s) for s in rl) * 7 + 16)
    top = 62
    grid_w, grid_h = cols * cs, rows * cs
    w = left + grid_w + 76
    h = top + grid_h + 28
    desc = f"Heatmap ({rows}x{cols}) using {colormap}, range {_fmt(lo)} to {_fmt(hi)}."
    parts = [
        f'<svg xmlns="{_SVG_NS}" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-labelledby="hm-title hm-desc" style="font-family:system-ui,sans-serif;background:{bg}">',
        f'<title id="hm-title">{_esc(title)}</title>',
        f'<desc id="hm-desc">{_esc(desc)}</desc>',
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="{bg}"/>',
        f'<text x="16" y="26" fill="{txt}" font-size="15" font-weight="700">{_esc(title)}</text>',
    ]
    parts.extend(_render_grid_group(m, left, top, cs, colormap, lo, hi, rl, cl, show_values, txt, muted))
    # Colorbar
    cb_x = left + grid_w + 18
    cb_w = 14
    steps = 12
    for i in range(steps):
        frac = 1.0 - i / max(1, steps - 1)
        rgb = _interpolate_color(frac, colormap)
        seg_h = grid_h / steps
        parts.append(f'<rect x="{cb_x}" y="{top + i * seg_h:.1f}" width="{cb_w}" height="{seg_h + 0.6:.1f}" fill="{_hex(rgb)}"/>')
    parts.append(f'<text x="{cb_x + cb_w + 5}" y="{top + 9}" fill="{muted}" font-size="9.5">{_fmt(hi)}</text>')
    parts.append(f'<text x="{cb_x + cb_w + 5}" y="{top + grid_h}" fill="{muted}" font-size="9.5">{_fmt(lo)}</text>')
    parts.append("</svg>")
    return {"shape": [rows, cols], "colormap": colormap, "width": w, "height": h, "accessible": True, "svg": "\n".join(parts)}


def render_diff_heatmap_svg(
    matrix_a: list[list[float]],
    matrix_b: list[list[float]],
    row_labels: list[str] | None = None,
    col_labels: list[str] | None = None,
    title: str = "Matrix Diff Comparison",
    diff_threshold: float = 0.0,
    theme: str = "light",
    cell_size: int = 44,
) -> dict[str, Any]:
    """Render side-by-side Matrix A, Matrix B, and diverging B-A diff SVG."""
    if theme not in ("light", "dark"):
        raise ValueError("theme must be 'light' or 'dark'")
    ma = _validate_matrix(matrix_a, "matrix_a")
    mb = _validate_matrix(matrix_b, "matrix_b")
    if len(ma) != len(mb) or len(ma[0]) != len(mb[0]):
        raise ValueError("matrix_a and matrix_b must have identical shapes")
    rows, cols = len(ma), len(ma[0])
    diff = [[mb[r][c] - ma[r][c] for c in range(cols)] for r in range(rows)]
    mask = [[(diff_threshold > 0 and abs(diff[r][c]) >= diff_threshold) for c in range(cols)] for r in range(rows)]
    cs = max(24, min(80, int(cell_size)))
    rl = [str(row_labels[i]) if row_labels and i < len(row_labels) else f"R{i}" for i in range(rows)]
    cl = [str(col_labels[i]) if col_labels and i < len(col_labels) else f"C{i}" for i in range(cols)]

    ab_vals = [v for row in ma + mb for v in row]
    ab_lo, ab_hi = min(ab_vals), max(ab_vals)
    d_abs = max(max(abs(v) for row in diff for v in row), 1e-6)
    bg = "#ffffff" if theme == "light" else "#0f172a"
    txt = "#0f172a" if theme == "light" else "#f1f5f9"
    muted = "#64748b" if theme == "light" else "#94a3b8"
    left = max(46, max(len(s) for s in rl) * 7 + 14)
    gap = 28
    top = 80
    gw = cols * cs
    gh = rows * cs
    w = left + gw * 3 + gap * 2 + 24
    h = top + gh + 26
    parts = [
        f'<svg xmlns="{_SVG_NS}" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-labelledby="dh-title dh-desc" style="font-family:system-ui,sans-serif;background:{bg}">',
        f'<title id="dh-title">{_esc(title)}</title>',
        f'<desc id="dh-desc">Side-by-side comparison of two {rows}x{cols} matrices and their difference.</desc>',
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="{bg}"/>',
        f'<text x="16" y="26" fill="{txt}" font-size="15" font-weight="700">{_esc(title)}</text>',
    ]
    parts.extend(_render_grid_group(ma, left, top, cs, "viridis", ab_lo, ab_hi, rl, cl, True, txt, muted, "Matrix A"))
    parts.extend(_render_grid_group(mb, left + gw + gap, top, cs, "viridis", ab_lo, ab_hi, [], cl, True, txt, muted, "Matrix B"))
    parts.extend(_render_grid_group(diff, left + (gw + gap) * 2, top, cs, "coolwarm", -d_abs, d_abs, [], cl, True, txt, muted, "Diff (B - A)", highlight_mask=mask))
    parts.append("</svg>")
    return {
        "shape": [rows, cols],
        "width": w,
        "height": h,
        "flagged_cells": sum(1 for row in mask for flag in row if flag),
        "accessible": True,
        "svg": "\n".join(parts),
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool invocation."""
    payload = args or {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "compute_matrix_stats":
            res = compute_matrix_stats(payload["matrix"], compare_with=payload.get("compare_with"))
        elif name == "render_heatmap_svg":
            res = render_heatmap_svg(
                payload["matrix"],
                row_labels=payload.get("row_labels"),
                col_labels=payload.get("col_labels"),
                colormap=str(payload.get("colormap", "viridis")),
                title=str(payload.get("title", "Matrix Heatmap")),
                show_values=bool(payload.get("show_values", True)),
                theme=str(payload.get("theme", "light")),
                cell_size=int(payload.get("cell_size", 52)),
            )
        elif name == "render_diff_heatmap_svg":
            res = render_diff_heatmap_svg(
                payload["matrix_a"],
                payload["matrix_b"],
                row_labels=payload.get("row_labels"),
                col_labels=payload.get("col_labels"),
                title=str(payload.get("title", "Matrix Diff Comparison")),
                diff_threshold=float(payload.get("diff_threshold", 0.0)),
                theme=str(payload.get("theme", "light")),
                cell_size=int(payload.get("cell_size", 44)),
            )
        elif name == "normalize_matrix":
            res = normalize_matrix(payload["matrix"], method=str(payload.get("method", "minmax")))
        elif name == "find_hotspots":
            res = find_hotspots(
                payload["matrix"],
                compare_with=payload.get("compare_with"),
                row_labels=payload.get("row_labels"),
                col_labels=payload.get("col_labels"),
                top_k=int(payload.get("top_k", 5)),
                mode=str(payload.get("mode", "max")),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="SVG matrix heatmap and diff comparison generator")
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
