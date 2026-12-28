"""Pure-Python 2D origami crease-pattern geometry lab (Kawasaki/Maekawa flat-foldability and SVG diagrams)."""

from __future__ import annotations

import argparse
import html
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-origami-fold-sim"

PRESETS = ("waterbomb", "preliminary", "miura_ori", "pinwheel")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "check_vertex_flat_fold",
        "description": "Check Kawasaki's and Maekawa's flat-foldability theorems at a single interior origami vertex.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "edges": {
                    "type": "array",
                    "items": {"type": "object"},
                    "description": "List of {angle_deg, type: 'M'|'V'} creases meeting at the vertex.",
                },
                "tolerance_deg": {"type": "number", "description": "Angular tolerance in degrees (default 0.5)."},
            },
            "required": ["edges"],
        },
    },
    {
        "name": "audit_crease_pattern",
        "description": "Audit a complete 2D crease pattern (vertices and M/V/B edges) for flat-foldability at all interior vertices.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "vertices": {"type": "array", "items": {"type": "object"}, "description": "List of {id, x, y}."},
                "edges": {"type": "array", "items": {"type": "object"}, "description": "List of {a, b, type: 'M'|'V'|'B'}."},
                "tolerance_deg": {"type": "number", "description": "Angular tolerance in degrees (default 0.5)."},
            },
            "required": ["vertices", "edges"],
        },
    },
    {
        "name": "generate_crease_preset",
        "description": "Generate a classic 2D origami crease pattern preset (waterbomb, preliminary, miura_ori, pinwheel).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "preset": {"type": "string", "enum": list(PRESETS)},
                "cols": {"type": "integer", "description": "Columns for miura_ori tessellation (default 4)."},
                "rows": {"type": "integer", "description": "Rows for miura_ori tessellation (default 3)."},
                "slant_deg": {"type": "number", "description": "Acute slant angle for miura_ori (default 70)."},
            },
            "required": ["preset"],
        },
    },
    {
        "name": "export_crease_svg",
        "description": "Render a 2D crease pattern with Mountain (red solid), Valley (blue dashed), and Boundary lines as zero-CDN SVG.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "pattern": {"type": "object", "description": "Dict with vertices and edges."},
                "size": {"type": "integer", "description": "SVG viewport width/height in px (default 360)."},
                "title": {"type": "string", "description": "Accessible SVG title."},
            },
            "required": ["pattern"],
        },
    },
]


def check_vertex_flat_fold(edges: list[dict[str, Any]], tolerance_deg: float = 0.5) -> dict[str, Any]:
    """Evaluate Kawasaki's (alternating angle sum) and Maekawa's (|M-V|=2) theorems on one vertex."""
    if len(edges) < 2:
        raise ValueError("An interior vertex requires at least 2 incident creases.")
    normalized: list[tuple[float, str]] = []
    for e in edges:
        angle = float(e["angle_deg"]) % 360.0
        ctype = str(e.get("type", "M")).strip().upper()
        if ctype not in ("M", "V"):
            raise ValueError(f"Crease type must be 'M' or 'V', got {ctype!r}.")
        normalized.append((angle, ctype))
    normalized.sort(key=lambda item: item[0])

    n = len(normalized)
    sectors: list[float] = []
    for i in range(n):
        a1 = normalized[i][0]
        a2 = normalized[(i + 1) % n][0]
        diff = (a2 - a1) % 360.0
        sectors.append(diff if diff > 1e-9 else 360.0)

    even_degree = n % 2 == 0
    even_sum = sum(sectors[0::2])
    odd_sum = sum(sectors[1::2])
    kawasaki_ok = even_degree and abs(even_sum - 180.0) <= tolerance_deg and abs(odd_sum - 180.0) <= tolerance_deg

    m_count = sum(1 for _, t in normalized if t == "M")
    v_count = sum(1 for _, t in normalized if t == "V")
    maekawa_diff = abs(m_count - v_count)
    maekawa_ok = even_degree and maekawa_diff == 2

    return {
        "degree": n,
        "even_degree": even_degree,
        "sector_angles_deg": [round(s, 3) for s in sectors],
        "alternating_sums_deg": [round(even_sum, 3), round(odd_sum, 3)],
        "kawasaki_valid": kawasaki_ok,
        "mountain_count": m_count,
        "valley_count": v_count,
        "maekawa_diff": maekawa_diff,
        "maekawa_valid": maekawa_ok,
        "flat_foldable": kawasaki_ok and maekawa_ok,
    }


def _square_edges_helper() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    verts = [
        {"id": "v0", "x": 0.0, "y": 0.0},
        {"id": "v1", "x": 1.0, "y": 0.0},
        {"id": "v2", "x": 1.0, "y": 1.0},
        {"id": "v3", "x": 0.0, "y": 1.0},
        {"id": "vm_t", "x": 0.5, "y": 0.0},
        {"id": "vm_r", "x": 1.0, "y": 0.5},
        {"id": "vm_b", "x": 0.5, "y": 1.0},
        {"id": "vm_l", "x": 0.0, "y": 0.5},
        {"id": "vc", "x": 0.5, "y": 0.5},
    ]
    border = [
        {"a": "v0", "b": "vm_t", "type": "B"},
        {"a": "vm_t", "b": "v1", "type": "B"},
        {"a": "v1", "b": "vm_r", "type": "B"},
        {"a": "vm_r", "b": "v2", "type": "B"},
        {"a": "v2", "b": "vm_b", "type": "B"},
        {"a": "vm_b", "b": "v3", "type": "B"},
        {"a": "v3", "b": "vm_l", "type": "B"},
        {"a": "vm_l", "b": "v0", "type": "B"},
    ]
    return verts, border


def generate_crease_preset(
    preset: str,
    cols: int = 4,
    rows: int = 3,
    slant_deg: float = 70.0,
) -> dict[str, Any]:
    """Generate a classic 2D origami crease pattern preset."""
    key = preset.strip().lower().replace("-", "_")
    if key == "waterbomb":
        verts, edges = _square_edges_helper()
        # 4 diagonals Mountain, 2 orthogonals (4 segments) Valley -> wait for |M-V|=2: 3M+1V+2M+2V...
        # Standard waterbomb interior vertex: 4 diagonals M, 2 opposite mid-edges V, 2 remaining V -> 4M/4V?
        # Wait: true flat-foldable waterbomb uses diagonals M (4) + 1 horizontal pair V (2) = deg 6, |M-V|=2!
        edges.extend([
            {"a": "vc", "b": "v0", "type": "M"},
            {"a": "vc", "b": "v1", "type": "M"},
            {"a": "vc", "b": "v2", "type": "M"},
            {"a": "vc", "b": "v3", "type": "M"},
            {"a": "vc", "b": "vm_l", "type": "V"},
            {"a": "vc", "b": "vm_r", "type": "V"},
        ])
    elif key == "preliminary":
        verts, edges = _square_edges_helper()
        edges.extend([
            {"a": "vc", "b": "vm_t", "type": "M"},
            {"a": "vc", "b": "vm_r", "type": "M"},
            {"a": "vc", "b": "vm_b", "type": "M"},
            {"a": "vc", "b": "vm_l", "type": "M"},
            {"a": "vc", "b": "v0", "type": "V"},
            {"a": "vc", "b": "v2", "type": "V"},
        ])
    elif key == "pinwheel":
        verts, edges = _square_edges_helper()
        # Degree-4 orthogonal flat-foldable cross (3M, 1V)
        edges.extend([
            {"a": "vc", "b": "vm_t", "type": "M"},
            {"a": "vc", "b": "vm_r", "type": "M"},
            {"a": "vc", "b": "vm_b", "type": "M"},
            {"a": "vc", "b": "vm_l", "type": "V"},
        ])
    elif key == "miura_ori":
        if cols < 2 or cols > 12 or rows < 2 or rows > 12:
            raise ValueError("miura_ori cols and rows must be between 2 and 12.")
        if not (35.0 <= slant_deg <= 85.0):
            raise ValueError("slant_deg must be between 35 and 85.")
        dx = 1.0 / cols
        dy = 1.0 / rows
        zig = dy * math.tan(math.radians(90.0 - slant_deg))
        verts = []
        edges = []
        grid_ids: dict[tuple[int, int], str] = {}
        for r in range(rows + 1):
            for c in range(cols + 1):
                vid = f"p_{r}_{c}"
                x = c * dx + (zig if r % 2 == 1 else 0.0)
                y = r * dy
                verts.append({"id": vid, "x": round(x, 4), "y": round(y, 4)})
                grid_ids[(r, c)] = vid
        for r in range(rows + 1):
            for c in range(cols):
                is_border = r == 0 or r == rows
                ctype = "B" if is_border else ("M" if (r + c) % 2 == 0 else "V")
                edges.append({"a": grid_ids[(r, c)], "b": grid_ids[(r, c + 1)], "type": ctype})
        for r in range(rows):
            for c in range(cols + 1):
                is_border = c == 0 or c == cols
                ctype = "B" if is_border else ("V" if c % 2 == 1 else "M")
                edges.append({"a": grid_ids[(r, c)], "b": grid_ids[(r + 1, c)], "type": ctype})
    else:
        raise ValueError(f"Unknown preset {preset!r}. Choose from {PRESETS}.")

    audit = audit_crease_pattern(verts, edges)
    return {
        "preset": key,
        "vertices": verts,
        "edges": edges,
        "audit": audit,
    }


def audit_crease_pattern(
    vertices: list[dict[str, Any]],
    edges: list[dict[str, Any]],
    tolerance_deg: float = 0.5,
) -> dict[str, Any]:
    """Audit all interior vertices of a 2D crease pattern for Kawasaki/Maekawa validity."""
    if not vertices or not edges:
        raise ValueError("vertices and edges must be non-empty.")
    vmap: dict[str, tuple[float, float]] = {}
    for v in vertices:
        vid = str(v["id"])
        if vid in vmap:
            raise ValueError(f"Duplicate vertex id: {vid!r}")
        vmap[vid] = (float(v["x"]), float(v["y"]))

    incident: dict[str, list[dict[str, Any]]] = {vid: [] for vid in vmap}
    has_boundary: set[str] = set()
    counts = {"M": 0, "V": 0, "B": 0}
    seen_edges: set[frozenset[str]] = set()
    issues: list[str] = []

    for e in edges:
        va, vb = str(e["a"]), str(e["b"])
        ctype = str(e.get("type", "M")).strip().upper()
        if va not in vmap or vb not in vmap:
            issues.append(f"Dangling edge ({va}, {vb}).")
            continue
        if va == vb:
            issues.append(f"Self-loop at vertex {va}.")
            continue
        if ctype not in counts:
            issues.append(f"Invalid crease type '{ctype}' on ({va}, {vb}).")
            continue
        ekey = frozenset((va, vb))
        if ekey in seen_edges:
            issues.append(f"Duplicate edge ({va}, {vb}).")
            continue
        seen_edges.add(ekey)
        counts[ctype] += 1
        if ctype == "B":
            has_boundary.add(va)
            has_boundary.add(vb)
        else:
            xa, ya = vmap[va]
            xb, yb = vmap[vb]
            ang_ab = math.degrees(math.atan2(yb - ya, xb - xa)) % 360.0
            ang_ba = (ang_ab + 180.0) % 360.0
            incident[va].append({"angle_deg": ang_ab, "type": ctype})
            incident[vb].append({"angle_deg": ang_ba, "type": ctype})

    interior_checks: list[dict[str, Any]] = []
    all_valid = True
    for vid in sorted(vmap):
        if vid in has_boundary or not incident[vid]:
            continue
        if len(incident[vid]) < 2:
            all_valid = False
            issues.append(f"Interior vertex '{vid}' has degree {len(incident[vid])} (< 2) and cannot flat-fold.")
            continue
        chk = check_vertex_flat_fold(incident[vid], tolerance_deg=tolerance_deg)
        chk["vertex_id"] = vid
        interior_checks.append(chk)
        if not chk["flat_foldable"]:
            all_valid = False
            issues.append(
                f"Vertex '{vid}' fails flat-foldability (kawasaki={chk['kawasaki_valid']}, maekawa={chk['maekawa_valid']}, M={chk['mountain_count']}, V={chk['valley_count']})."
            )

    return {
        "vertex_count": len(vmap),
        "edge_count": len(seen_edges),
        "crease_counts": counts,
        "interior_vertex_count": len(interior_checks),
        "all_interior_flat_foldable": all_valid and not any("Dangling" in m or "Duplicate" in m for m in issues),
        "interior_checks": interior_checks,
        "issues": issues,
    }


def export_crease_svg(
    pattern: dict[str, Any],
    size: int = 360,
    title: str = "Origami Crease Pattern",
) -> dict[str, Any]:
    """Render a crease pattern as standalone zero-CDN SVG (M=red solid, V=blue dashed, B=black)."""
    verts = list(pattern.get("vertices", []))
    edges = list(pattern.get("edges", []))
    if not verts or not edges:
        raise ValueError("pattern must contain non-empty vertices and edges.")
    xs = [float(v["x"]) for v in verts]
    ys = [float(v["y"]) for v in verts]
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    span = max(max_x - min_x, max_y - min_y, 1e-6)
    pad = 24.0
    scale = (size - 2.0 * pad) / span
    vmap = {
        str(v["id"]): (pad + (float(v["x"]) - min_x) * scale, pad + (float(v["y"]) - min_y) * scale)
        for v in verts
    }

    parts = [f'<rect width="{size}" height="{size}" fill="#ffffff"/>']
    for e in edges:
        a, b = str(e["a"]), str(e["b"])
        if a not in vmap or b not in vmap:
            continue
        x1, y1 = vmap[a]
        x2, y2 = vmap[b]
        ctype = str(e.get("type", "M")).upper()
        if ctype == "B":
            parts.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="#0f172a" stroke-width="2.5"/>')
        elif ctype == "M":
            parts.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="#dc2626" stroke-width="2"/>')
        else:
            parts.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="#2563eb" stroke-width="2" stroke-dasharray="6,4"/>')

    label = html.escape(title, quote=True)
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" '
        f'viewBox="0 0 {size} {size}" role="img" aria-label="{label}">'
        + "".join(parts)
        + "</svg>"
    )
    return {"title": title, "size_px": size, "zero_cdn": True, "svg": svg}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the corresponding origami geometry function."""
    args = arguments or {}
    if name == "check_vertex_flat_fold":
        return check_vertex_flat_fold(
            edges=list(args["edges"]),
            tolerance_deg=float(args.get("tolerance_deg", 0.5)),
        )
    if name == "audit_crease_pattern":
        return audit_crease_pattern(
            vertices=list(args["vertices"]),
            edges=list(args["edges"]),
            tolerance_deg=float(args.get("tolerance_deg", 0.5)),
        )
    if name == "generate_crease_preset":
        return generate_crease_preset(
            preset=str(args["preset"]),
            cols=int(args.get("cols", 4)),
            rows=int(args.get("rows", 3)),
            slant_deg=float(args.get("slant_deg", 70.0)),
        )
    if name == "export_crease_svg":
        return export_crease_svg(
            pattern=dict(args["pattern"]),
            size=int(args.get("size", 360)),
            title=str(args.get("title", "Origami Crease Pattern")),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="2D Paper-Fold Crease Pattern & Geometry Lab CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string for the tool.")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    result = handle_tool_call(ns.tool, json.loads(ns.args))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
