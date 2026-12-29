"""Pure-stdlib SVG <path> M/L/H/V/Z parser, RDP simplifier, and diff renderer."""

from __future__ import annotations

import argparse
import html
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-svg-path-simplify"
_SVG_NS = "http://www.w3.org/2000/svg"
_TOKEN_RE = re.compile(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?|[A-Za-z]")

_THEMES: dict[str, dict[str, str]] = {
    "light": {
        "bg": "#ffffff",
        "grid": "#e2e8f0",
        "orig": "#94a3b8",
        "simp": "#2563eb",
        "vertex": "#059669",
        "text": "#0f172a",
        "muted": "#64748b",
    },
    "dark": {
        "bg": "#0f172a",
        "grid": "#334155",
        "orig": "#64748b",
        "simp": "#60a5fa",
        "vertex": "#34d399",
        "text": "#f1f5f9",
        "muted": "#94a3b8",
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "parse_svg_path",
        "description": "Parse SVG path d-string containing absolute/relative M, L, H, V, Z commands into subpaths.",
        "inputSchema": {
            "type": "object",
            "properties": {"d": {"type": "string"}},
            "required": ["d"],
        },
    },
    {
        "name": "measure_path_geometry",
        "description": "Compute bounding box, total length, closed area, vertex count, and raw byte length.",
        "inputSchema": {
            "type": "object",
            "properties": {"d": {"type": "string"}},
            "required": ["d"],
        },
    },
    {
        "name": "simplify_path_rdp",
        "description": "Run Ramer-Douglas-Peucker simplification and report kept vertices, max deviation, and byte savings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "d": {"type": "string"},
                "epsilon": {"type": "number"},
                "precision": {"type": "integer"},
            },
            "required": ["d"],
        },
    },
    {
        "name": "quantize_path_precision",
        "description": "Quantize path coordinates and emit compact H/V and optional relative syntax.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "d": {"type": "string"},
                "precision": {"type": "integer"},
                "relative": {"type": "boolean"},
            },
            "required": ["d"],
        },
    },
    {
        "name": "render_diff_svg",
        "description": "Render an accessible dark/light SVG overlaying original and simplified paths with byte savings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "d": {"type": "string"},
                "epsilon": {"type": "number"},
                "precision": {"type": "integer"},
                "title": {"type": "string"},
                "theme": {"type": "string", "enum": ["light", "dark"]},
                "width": {"type": "integer"},
                "height": {"type": "integer"},
            },
            "required": ["d"],
        },
    },
]


def _esc(val: Any) -> str:
    return html.escape(str(val), quote=True)


def _fmt_coord(val: float, precision: int) -> str:
    p = max(0, min(6, int(precision)))
    rounded = round(val, p)
    if abs(rounded) < 1e-12:
        return "0"
    if p == 0:
        return str(int(rounded))
    text = f"{rounded:.{p}f}".rstrip("0").rstrip(".")
    return "0" if text in {"", "-0"} else text


def _is_cmd(tok: str) -> bool:
    return len(tok) == 1 and tok.isalpha()


def parse_svg_path(d: str) -> dict[str, Any]:
    """Parse absolute/relative M, L, H, V, Z SVG path commands into subpaths."""
    if not isinstance(d, str) or not d.strip():
        raise ValueError("d must be a non-empty SVG path string")
    tokens = _TOKEN_RE.findall(d)
    if not tokens:
        raise ValueError("No valid SVG path tokens found")

    subpaths: list[dict[str, Any]] = []
    cur_pts: list[list[float]] = []
    cur_closed = False
    cx, cy = 0.0, 0.0
    sx, sy = 0.0, 0.0
    i = 0
    cmd = ""
    cmd_count = 0

    def _flush() -> None:
        nonlocal cur_pts, cur_closed
        if cur_pts:
            subpaths.append({"points": cur_pts, "closed": cur_closed})
            cur_pts = []
            cur_closed = False

    def _next_num() -> float:
        nonlocal i
        if i >= len(tokens) or _is_cmd(tokens[i]):
            raise ValueError(f"Expected numeric argument for command {cmd!r}")
        val = float(tokens[i])
        i += 1
        return val

    while i < len(tokens):
        if _is_cmd(tokens[i]):
            cmd = tokens[i]
            i += 1
            cmd_count += 1
        elif not cmd:
            raise ValueError(f"Path must begin with a command, got {tokens[i]!r}")

        if cmd in ("M", "m"):
            x, y = _next_num(), _next_num()
            if cmd == "m" and (subpaths or cur_pts):
                cx, cy = cx + x, cy + y
            elif cmd == "m":
                cx, cy = x, y
            else:
                cx, cy = x, y
            _flush()
            sx, sy = cx, cy
            cur_pts.append([round(cx, 6), round(cy, 6)])
            # Subsequent implicit coordinate pairs behave as L / l
            cmd = "l" if cmd == "m" else "L"
        elif cmd in ("L", "l"):
            x, y = _next_num(), _next_num()
            cx, cy = (cx + x, cy + y) if cmd == "l" else (x, y)
            cur_pts.append([round(cx, 6), round(cy, 6)])
        elif cmd in ("H", "h"):
            x = _next_num()
            cx = cx + x if cmd == "h" else x
            cur_pts.append([round(cx, 6), round(cy, 6)])
        elif cmd in ("V", "v"):
            y = _next_num()
            cy = cy + y if cmd == "v" else y
            cur_pts.append([round(cx, 6), round(cy, 6)])
        elif cmd in ("Z", "z"):
            cur_closed = True
            cx, cy = sx, sy
            _flush()
            cmd = ""
        else:
            raise ValueError(f"Unsupported SVG path command: {cmd!r} (supported: M, L, H, V, Z)")

    _flush()
    if not subpaths:
        raise ValueError("Path produced zero subpaths")
    vertex_count = sum(len(sp["points"]) for sp in subpaths)
    return {
        "subpath_count": len(subpaths),
        "vertex_count": vertex_count,
        "command_count": cmd_count,
        "raw_bytes": len(d.encode("utf-8")),
        "subpaths": subpaths,
    }


def _bbox_from_subpaths(subpaths: list[dict[str, Any]]) -> dict[str, float]:
    xs = [pt[0] for sp in subpaths for pt in sp["points"]]
    ys = [pt[1] for sp in subpaths for pt in sp["points"]]
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    return {
        "min_x": round(min_x, 4),
        "max_x": round(max_x, 4),
        "min_y": round(min_y, 4),
        "max_y": round(max_y, 4),
        "width": round(max_x - min_x, 4),
        "height": round(max_y - min_y, 4),
    }


def measure_path_geometry(d: str) -> dict[str, Any]:
    """Compute bounding box, total length, closed area, and raw byte length."""
    parsed = parse_svg_path(d)
    total_len = 0.0
    total_area = 0.0
    closed_count = 0

    for sp in parsed["subpaths"]:
        pts = sp["points"]
        n = len(pts)
        for i in range(n - 1):
            total_len += math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1])
        if sp["closed"] and n >= 2:
            closed_count += 1
            total_len += math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1])
            shoelace = 0.0
            for i in range(n):
                j = (i + 1) % n
                shoelace += pts[i][0] * pts[j][1] - pts[j][0] * pts[i][1]
            total_area += abs(shoelace) * 0.5

    return {
        "subpath_count": parsed["subpath_count"],
        "closed_subpaths": closed_count,
        "vertex_count": parsed["vertex_count"],
        "total_length": round(total_len, 4),
        "closed_area": round(total_area, 4),
        "raw_bytes": parsed["raw_bytes"],
        "bbox": _bbox_from_subpaths(parsed["subpaths"]),
    }


def _perp_distance(pt: list[float], a: list[float], b: list[float]) -> float:
    dx, dy = b[0] - a[0], b[1] - a[1]
    denom = math.hypot(dx, dy)
    if denom == 0.0:
        return math.hypot(pt[0] - a[0], pt[1] - a[1])
    return abs(dy * pt[0] - dx * pt[1] + b[0] * a[1] - b[1] * a[0]) / denom


def _rdp(pts: list[list[float]], epsilon: float) -> tuple[list[list[float]], float]:
    """Iterative Ramer-Douglas-Peucker simplification returning (kept_pts, max_error)."""
    n = len(pts)
    if n <= 2:
        return [list(p) for p in pts], 0.0

    keep = [False] * n
    keep[0] = True
    keep[n - 1] = True
    stack: list[tuple[int, int]] = [(0, n - 1)]
    while stack:
        lo, hi = stack.pop()
        max_d = -1.0
        max_idx = lo
        for i in range(lo + 1, hi):
            dist = _perp_distance(pts[i], pts[lo], pts[hi])
            if dist > max_d:
                max_d = dist
                max_idx = i
        if max_d > epsilon and max_idx != lo:
            keep[max_idx] = True
            stack.append((lo, max_idx))
            stack.append((max_idx, hi))

    kept = [pts[i] for i in range(n) if keep[i]]
    # Compute actual max perpendicular deviation of removed points from their segment
    max_dev = 0.0
    kept_indices = [i for i in range(n) if keep[i]]
    for k in range(len(kept_indices) - 1):
        a_i, b_i = kept_indices[k], kept_indices[k + 1]
        for j in range(a_i + 1, b_i):
            d_val = _perp_distance(pts[j], pts[a_i], pts[b_i])
            if d_val > max_dev:
                max_dev = d_val
    return kept, max_dev


def _format_subpaths(subpaths: list[dict[str, Any]], precision: int = 2, relative: bool = False) -> str:
    segs: list[str] = []
    cur_x, cur_y = 0.0, 0.0
    for idx, sp in enumerate(subpaths):
        pts = sp["points"]
        if not pts:
            continue
        x0, y0 = round(pts[0][0], precision), round(pts[0][1], precision)
        if relative and idx > 0:
            segs.append(f"m{_fmt_coord(x0 - cur_x, precision)} {_fmt_coord(y0 - cur_y, precision)}")
        else:
            segs.append(f"M{_fmt_coord(x0, precision)} {_fmt_coord(y0, precision)}")
        px, py = x0, y0
        for pt in pts[1:]:
            nx, ny = round(pt[0], precision), round(pt[1], precision)
            if nx == px and ny == py:
                continue
            if ny == py:
                if relative:
                    segs.append(f"h{_fmt_coord(nx - px, precision)}")
                else:
                    segs.append(f"H{_fmt_coord(nx, precision)}")
            elif nx == px:
                if relative:
                    segs.append(f"v{_fmt_coord(ny - py, precision)}")
                else:
                    segs.append(f"V{_fmt_coord(ny, precision)}")
            elif relative:
                segs.append(f"l{_fmt_coord(nx - px, precision)} {_fmt_coord(ny - py, precision)}")
            else:
                segs.append(f"L{_fmt_coord(nx, precision)} {_fmt_coord(ny, precision)}")
            px, py = nx, ny
        if sp["closed"]:
            segs.append("Z")
            cur_x, cur_y = x0, y0
        else:
            cur_x, cur_y = px, py
    return "".join(segs)


def quantize_path_precision(d: str, precision: int = 2, relative: bool = False) -> dict[str, Any]:
    """Quantize coordinates and compact syntax using H/V and optional relative commands."""
    parsed = parse_svg_path(d)
    p = max(0, min(6, int(precision)))
    compact = _format_subpaths(parsed["subpaths"], precision=p, relative=bool(relative))
    orig_b = parsed["raw_bytes"]
    new_b = len(compact.encode("utf-8"))
    return {
        "precision": p,
        "relative": bool(relative),
        "original_bytes": orig_b,
        "quantized_bytes": new_b,
        "byte_savings": orig_b - new_b,
        "savings_ratio": round((orig_b - new_b) / max(1, orig_b), 4),
        "d": compact,
    }


def simplify_path_rdp(d: str, epsilon: float = 0.5, precision: int = 2) -> dict[str, Any]:
    """Simplify path subpaths with Ramer-Douglas-Peucker within tolerance epsilon."""
    eps = float(epsilon)
    if not math.isfinite(eps) or eps < 0:
        raise ValueError("epsilon must be a non-negative finite number")
    p = max(0, min(6, int(precision)))
    parsed = parse_svg_path(d)

    simplified_sps: list[dict[str, Any]] = []
    worst_dev = 0.0
    for sp in parsed["subpaths"]:
        pts = sp["points"]
        if sp["closed"] and len(pts) >= 3:
            ring = pts + [pts[0]]
            kept, dev = _rdp(ring, eps)
            if len(kept) > 1 and kept[0] == kept[-1]:
                kept = kept[:-1]
            if len(kept) < 3 and len(pts) >= 3:
                kept = pts[:3]
        else:
            kept, dev = _rdp(pts, eps)
        worst_dev = max(worst_dev, dev)
        simplified_sps.append({"points": kept, "closed": sp["closed"]})

    simp_d = _format_subpaths(simplified_sps, precision=p, relative=False)
    orig_v = parsed["vertex_count"]
    kept_v = sum(len(sp["points"]) for sp in simplified_sps)
    orig_b = parsed["raw_bytes"]
    new_b = len(simp_d.encode("utf-8"))
    return {
        "epsilon": eps,
        "precision": p,
        "original_vertices": orig_v,
        "kept_vertices": kept_v,
        "removed_vertices": orig_v - kept_v,
        "compression_ratio": round(kept_v / max(1, orig_v), 4),
        "max_deviation": round(worst_dev, 4),
        "original_bytes": orig_b,
        "simplified_bytes": new_b,
        "byte_savings": orig_b - new_b,
        "simplified_d": simp_d,
        "subpaths": simplified_sps,
    }


def render_diff_svg(
    d: str,
    epsilon: float = 0.5,
    precision: int = 2,
    title: str = "SVG Path Simplification Diff",
    theme: str = "light",
    width: int = 680,
    height: int = 380,
) -> dict[str, Any]:
    """Render an accessible dark/light overlay SVG comparing original vs. simplified path."""
    t_key = (theme or "light").strip().lower()
    if t_key not in _THEMES:
        raise ValueError("theme must be 'light' or 'dark'")
    th = _THEMES[t_key]
    orig = parse_svg_path(d)
    simp = simplify_path_rdp(d, epsilon=epsilon, precision=precision)
    bbox = _bbox_from_subpaths(orig["subpaths"])
    w, h = max(320, int(width)), max(240, int(height))
    pad_l, pad_r, pad_t, pad_b = 40.0, 40.0, 62.0, 38.0
    span_x = max(1e-6, bbox["width"])
    span_y = max(1e-6, bbox["height"])
    scale = min((w - pad_l - pad_r) / span_x, (h - pad_t - pad_b) / span_y)
    ox = pad_l + ((w - pad_l - pad_r) - span_x * scale) * 0.5
    oy = pad_t + ((h - pad_t - pad_b) - span_y * scale) * 0.5

    def to_svg_d(sps: list[dict[str, Any]]) -> str:
        mapped = []
        for sp in sps:
            pts = [[round(ox + (x - bbox["min_x"]) * scale, 1), round(oy + (y - bbox["min_y"]) * scale, 1)] for x, y in sp["points"]]
            mapped.append({"points": pts, "closed": sp["closed"]})
        return _format_subpaths(mapped, precision=1, relative=False)

    orig_svg_d = to_svg_d(orig["subpaths"])
    simp_svg_d = to_svg_d(simp["subpaths"])
    pct = round((simp["removed_vertices"] / max(1, simp["original_vertices"])) * 100, 1)

    parts = [
        f'<svg xmlns="{_SVG_NS}" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-labelledby="ps-title ps-desc" style="font-family:system-ui,sans-serif;background:{th["bg"]}">',
        f'<title id="ps-title">{_esc(title)}</title>',
        f'<desc id="ps-desc">Path reduced from {simp["original_vertices"]} to {simp["kept_vertices"]} vertices ({pct}% removed).</desc>',
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="{th["bg"]}"/>',
        f'<text x="20" y="28" fill="{th["text"]}" font-size="16" font-weight="700">{_esc(title)}</text>',
        f'<text x="20" y="45" fill="{th["muted"]}" font-size="10.5">{simp["original_vertices"]} -> {simp["kept_vertices"]} vertices (-{pct}%) | {simp["original_bytes"]} -> {simp["simplified_bytes"]} bytes | eps={simp["epsilon"]}</text>',
        f'<rect x="{pad_l - 8:.1f}" y="{pad_t - 8:.1f}" width="{w - pad_l - pad_r + 16:.1f}" height="{h - pad_t - pad_b + 16:.1f}" fill="none" stroke="{th["grid"]}" stroke-width="1" rx="4"/>',
        f'<path d="{orig_svg_d}" fill="none" stroke="{th["orig"]}" stroke-width="2.2" stroke-dasharray="5 4" stroke-linejoin="round"><title>Original ({simp["original_vertices"]} vertices)</title></path>',
        f'<path d="{simp_svg_d}" fill="none" stroke="{th["simp"]}" stroke-width="2.4" stroke-linejoin="round" stroke-linecap="round"><title>Simplified ({simp["kept_vertices"]} vertices, max dev {simp["max_deviation"]})</title></path>',
    ]
    for sp in simp["subpaths"]:
        for x, y in sp["points"]:
            sx = ox + (x - bbox["min_x"]) * scale
            sy = oy + (y - bbox["min_y"]) * scale
            parts.append(f'<circle cx="{sx:.1f}" cy="{sy:.1f}" r="3.0" fill="{th["vertex"]}"><title>({x}, {y})</title></circle>')

    parts.append(f'<text x="20" y="{h - 14}" fill="{th["muted"]}" font-size="10">Dashed: original | Solid: simplified | Dots: kept vertices</text>')
    parts.append("</svg>")
    return {
        "original_vertices": simp["original_vertices"],
        "kept_vertices": simp["kept_vertices"],
        "byte_savings": simp["byte_savings"],
        "simplified_d": simp["simplified_d"],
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
        if name == "parse_svg_path":
            res = parse_svg_path(payload["d"])
        elif name == "measure_path_geometry":
            res = measure_path_geometry(payload["d"])
        elif name == "simplify_path_rdp":
            res = simplify_path_rdp(
                payload["d"],
                epsilon=float(payload.get("epsilon", 0.5)),
                precision=int(payload.get("precision", 2)),
            )
        elif name == "quantize_path_precision":
            res = quantize_path_precision(
                payload["d"],
                precision=int(payload.get("precision", 2)),
                relative=bool(payload.get("relative", False)),
            )
        elif name == "render_diff_svg":
            res = render_diff_svg(
                payload["d"],
                epsilon=float(payload.get("epsilon", 0.5)),
                precision=int(payload.get("precision", 2)),
                title=str(payload.get("title", "SVG Path Simplification Diff")),
                theme=str(payload.get("theme", "light")),
                width=int(payload.get("width", 680)),
                height=int(payload.get("height", 380)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="SVG path simplifier and optimizer")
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
