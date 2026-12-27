"""Pure-stdlib UI spacing grid (4px/8px) and alignment deviation auditor."""

from __future__ import annotations

import argparse
import html
import json
import math
import statistics
import sys
from typing import Any

PLUGIN_ID = "superai-layout-grid-audit"
_SVG_NS = "http://www.w3.org/2000/svg"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_spacing_grid",
        "description": "Audit UI boxes against a 4px/8px base grid for sub-pixels, off-grid values, and overlaps.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "boxes": {"type": "array", "items": {"type": "object"}},
                "grid_unit": {"type": "number"},
            },
            "required": ["boxes"],
        },
    },
    {
        "name": "snap_to_grid",
        "description": "Snap box coordinates and dimensions to multiples of grid_unit.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "boxes": {"type": "array", "items": {"type": "object"}},
                "grid_unit": {"type": "number"},
                "mode": {"type": "string", "enum": ["nearest", "floor", "ceil"]},
            },
            "required": ["boxes"],
        },
    },
    {
        "name": "check_alignment_lines",
        "description": "Detect aligned edge pairs and near-miss misalignments within tolerance.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "boxes": {"type": "array", "items": {"type": "object"}},
                "tolerance": {"type": "number"},
            },
            "required": ["boxes"],
        },
    },
    {
        "name": "measure_gutters",
        "description": "Measure horizontal and vertical gutters between neighboring boxes and report consistency.",
        "inputSchema": {
            "type": "object",
            "properties": {"boxes": {"type": "array", "items": {"type": "object"}}},
            "required": ["boxes"],
        },
    },
    {
        "name": "render_grid_audit_svg",
        "description": "Render an accessible dark/light SVG grid overlay highlighting off-grid elements.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "boxes": {"type": "array", "items": {"type": "object"}},
                "grid_unit": {"type": "number"},
                "theme": {"type": "string", "enum": ["light", "dark"]},
                "title": {"type": "string"},
            },
            "required": ["boxes"],
        },
    },
]


def _esc(val: Any) -> str:
    return html.escape(str(val), quote=True)


def _norm_boxes(boxes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(boxes, list) or not boxes:
        raise ValueError("boxes must be a non-empty list")
    out: list[dict[str, Any]] = []
    for idx, raw in enumerate(boxes):
        if not isinstance(raw, dict):
            raise ValueError(f"boxes[{idx}] must be an object")
        x, y, w, h = float(raw["x"]), float(raw["y"]), float(raw["width"]), float(raw["height"])
        if any(not math.isfinite(v) for v in (x, y, w, h)):
            raise ValueError(f"boxes[{idx}] coordinates must be finite")
        out.append({"id": str(raw.get("id") or f"b{idx}"), "x": x, "y": y, "width": w, "height": h})
    return out


def _is_on_grid(val: float, unit: float) -> bool:
    rem = abs(val % unit)
    return rem < 1e-6 or abs(rem - unit) < 1e-6


def audit_spacing_grid(boxes: list[dict[str, Any]], grid_unit: float = 8.0) -> dict[str, Any]:
    """Audit UI boxes against a base spacing grid."""
    unit = float(grid_unit)
    if unit <= 0:
        raise ValueError("grid_unit must be > 0")
    norm = _norm_boxes(boxes)
    issues: list[dict[str, Any]] = []
    off_grid_ids: set[str] = set()

    for b in norm:
        for field in ("x", "y", "width", "height"):
            v = b[field]
            if abs(v - round(v)) > 1e-6:
                off_grid_ids.add(b["id"])
                issues.append({"severity": "medium", "code": "sub_pixel", "id": b["id"], "field": field, "value": v, "message": f"{b['id']}.{field}={v} is sub-pixel."})
            elif not _is_on_grid(v, unit):
                off_grid_ids.add(b["id"])
                issues.append({"severity": "low", "code": "off_grid", "id": b["id"], "field": field, "value": v, "message": f"{b['id']}.{field}={v:g} is not a multiple of {unit:g}."})
        if b["width"] <= 0 or b["height"] <= 0:
            issues.append({"severity": "high", "code": "zero_or_negative_size", "id": b["id"], "message": f"{b['id']} has non-positive size."})

    for i in range(len(norm)):
        a = norm[i]
        for j in range(i + 1, len(norm)):
            b = norm[j]
            if a["x"] < b["x"] + b["width"] and a["x"] + a["width"] > b["x"] and a["y"] < b["y"] + b["height"] and a["y"] + a["height"] > b["y"]:
                issues.append({"severity": "high", "code": "overlap", "pair": [a["id"], b["id"]], "message": f"Boxes {a['id']} and {b['id']} overlap."})

    penalty = sum(20 if i["severity"] == "high" else 10 if i["severity"] == "medium" else 4 for i in issues)
    return {
        "grid_unit": unit,
        "box_count": len(norm),
        "off_grid_count": len(off_grid_ids),
        "off_grid_ids": sorted(off_grid_ids),
        "issue_count": len(issues),
        "score": max(0, 100 - penalty),
        "issues": issues,
    }


def snap_to_grid(
    boxes: list[dict[str, Any]],
    grid_unit: float = 8.0,
    mode: str = "nearest",
) -> dict[str, Any]:
    """Snap box positions and sizes to multiples of grid_unit."""
    unit = float(grid_unit)
    if unit <= 0:
        raise ValueError("grid_unit must be > 0")
    if mode not in ("nearest", "floor", "ceil"):
        raise ValueError("mode must be 'nearest', 'floor', or 'ceil'")

    def snap(val: float, is_size: bool = False) -> float:
        if mode == "floor":
            res = math.floor(val / unit) * unit
        elif mode == "ceil":
            res = math.ceil(val / unit) * unit
        else:
            res = round(val / unit) * unit
        return max(unit, res) if is_size else res

    norm = _norm_boxes(boxes)
    snapped: list[dict[str, Any]] = []
    changed = 0
    for b in norm:
        nb = {
            "id": b["id"],
            "x": snap(b["x"]),
            "y": snap(b["y"]),
            "width": snap(b["width"], is_size=True),
            "height": snap(b["height"], is_size=True),
        }
        if any(nb[k] != b[k] for k in ("x", "y", "width", "height")):
            changed += 1
        snapped.append(nb)
    return {"grid_unit": unit, "mode": mode, "changed_count": changed, "boxes": snapped}


def check_alignment_lines(boxes: list[dict[str, Any]], tolerance: float = 3.0) -> dict[str, Any]:
    """Detect shared alignments and small near-miss misalignments."""
    norm = _norm_boxes(boxes)
    tol = max(0.5, float(tolerance))
    near_misses: list[dict[str, Any]] = []
    aligned_pairs = 0
    edges = {
        "left": lambda b: b["x"],
        "center_x": lambda b: b["x"] + b["width"] / 2.0,
        "right": lambda b: b["x"] + b["width"],
        "top": lambda b: b["y"],
        "middle_y": lambda b: b["y"] + b["height"] / 2.0,
        "bottom": lambda b: b["y"] + b["height"],
    }
    for i in range(len(norm)):
        for j in range(i + 1, len(norm)):
            a, b = norm[i], norm[j]
            for ename, fn in edges.items():
                va, vb = fn(a), fn(b)
                diff = abs(va - vb)
                if diff < 1e-6:
                    aligned_pairs += 1
                elif diff <= tol:
                    near_misses.append({
                        "edge": ename,
                        "pair": [a["id"], b["id"]],
                        "values": [round(va, 2), round(vb, 2)],
                        "delta_px": round(diff, 2),
                    })
    return {
        "tolerance_px": tol,
        "aligned_edge_pairs": aligned_pairs,
        "near_miss_count": len(near_misses),
        "near_misses": near_misses,
    }


def measure_gutters(boxes: list[dict[str, Any]]) -> dict[str, Any]:
    """Measure horizontal and vertical gaps between adjacent elements."""
    norm = _norm_boxes(boxes)
    h_gaps: list[float] = []
    v_gaps: list[float] = []
    for i in range(len(norm)):
        a = norm[i]
        nearest_h: float | None = None
        nearest_v: float | None = None
        for j in range(len(norm)):
            if i == j:
                continue
            b = norm[j]
            y_ov = min(a["y"] + a["height"], b["y"] + b["height"]) - max(a["y"], b["y"])
            x_ov = min(a["x"] + a["width"], b["x"] + b["width"]) - max(a["x"], b["x"])
            if y_ov > 0 and b["x"] >= a["x"] + a["width"]:
                gap = round(b["x"] - (a["x"] + a["width"]), 2)
                if nearest_h is None or gap < nearest_h:
                    nearest_h = gap
            if x_ov > 0 and b["y"] >= a["y"] + a["height"]:
                gap = round(b["y"] - (a["y"] + a["height"]), 2)
                if nearest_v is None or gap < nearest_v:
                    nearest_v = gap
        if nearest_h is not None:
            h_gaps.append(nearest_h)
        if nearest_v is not None:
            v_gaps.append(nearest_v)

    def summarize(vals: list[float]) -> dict[str, Any]:
        if not vals:
            return {"count": 0, "unique": [], "consistent": True, "stdev": 0.0}
        uniq = sorted(set(vals))
        return {
            "count": len(vals),
            "min": min(vals),
            "max": max(vals),
            "unique": uniq,
            "stdev": round(statistics.pstdev(vals), 3) if len(vals) > 1 else 0.0,
            "consistent": len(uniq) == 1,
        }

    return {"horizontal": summarize(h_gaps), "vertical": summarize(v_gaps)}


def render_grid_audit_svg(
    boxes: list[dict[str, Any]],
    grid_unit: float = 8.0,
    theme: str = "light",
    title: str = "Grid Alignment Audit",
) -> dict[str, Any]:
    """Render an accessible dark/light SVG grid overlay highlighting off-grid boxes."""
    if theme not in ("light", "dark"):
        raise ValueError("theme must be 'light' or 'dark'")
    audit = audit_spacing_grid(boxes, grid_unit=grid_unit)
    norm = _norm_boxes(boxes)
    bad_ids = set(audit["off_grid_ids"])
    max_x = max(b["x"] + b["width"] for b in norm) + 24
    max_y = max(b["y"] + b["height"] for b in norm) + 24
    w = int(math.ceil(max(240.0, max_x)))
    h = int(math.ceil(max(160.0, max_y))) + 44
    bg = "#ffffff" if theme == "light" else "#0f172a"
    grid_c = "#e2e8f0" if theme == "light" else "#1e293b"
    txt = "#0f172a" if theme == "light" else "#f1f5f9"
    ok_c = "#059669" if theme == "light" else "#34d399"
    err_c = "#dc2626" if theme == "light" else "#f87171"
    oy = 44.0
    step = max(4.0, float(grid_unit))

    parts = [
        f'<svg xmlns="{_SVG_NS}" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="{_esc(title)}" style="font-family:system-ui,sans-serif;background:{bg}">',
        f'<title>{_esc(title)} (score {audit["score"]}/100)</title>',
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="{bg}"/>',
        f'<text x="12" y="26" fill="{txt}" font-size="14" font-weight="700">{_esc(title)} — {audit["score"]}/100 ({grid_unit:g}px grid)</text>',
    ]
    gx = 0.0
    while gx <= w:
        parts.append(f'<line x1="{gx:.1f}" y1="{oy}" x2="{gx:.1f}" y2="{h}" stroke="{grid_c}" stroke-width="0.6"/>')
        gx += step
    gy = oy
    while gy <= h:
        parts.append(f'<line x1="0" y1="{gy:.1f}" x2="{w}" y2="{gy:.1f}" stroke="{grid_c}" stroke-width="0.6"/>')
        gy += step
    for b in norm:
        col = err_c if b["id"] in bad_ids else ok_c
        tip = f"{b['id']}: ({b['x']:g}, {b['y']:g}) {b['width']:g}x{b['height']:g}" + (" [OFF-GRID]" if b["id"] in bad_ids else " [OK]")
        parts.append(f'<rect x="{b["x"]}" y="{oy + b["y"]}" width="{max(1, b["width"])}" height="{max(1, b["height"])}" fill="{col}" fill-opacity="0.18" stroke="{col}" stroke-width="1.6"><title>{_esc(tip)}</title></rect>')
        if b["width"] >= 28 and b["height"] >= 16:
            parts.append(f'<text x="{b["x"] + b["width"] / 2:.1f}" y="{oy + b["y"] + b["height"] / 2 + 3.5:.1f}" text-anchor="middle" fill="{txt}" font-size="10">{_esc(b["id"])}</text>')
    parts.append("</svg>")
    return {"score": audit["score"], "off_grid_count": audit["off_grid_count"], "width": w, "height": h, "accessible": True, "svg": "\n".join(parts)}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool invocation."""
    payload = args or {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "audit_spacing_grid":
            res = audit_spacing_grid(payload["boxes"], grid_unit=float(payload.get("grid_unit", 8.0)))
        elif name == "snap_to_grid":
            res = snap_to_grid(payload["boxes"], grid_unit=float(payload.get("grid_unit", 8.0)), mode=str(payload.get("mode", "nearest")))
        elif name == "check_alignment_lines":
            res = check_alignment_lines(payload["boxes"], tolerance=float(payload.get("tolerance", 3.0)))
        elif name == "measure_gutters":
            res = measure_gutters(payload["boxes"])
        elif name == "render_grid_audit_svg":
            res = render_grid_audit_svg(
                payload["boxes"],
                grid_unit=float(payload.get("grid_unit", 8.0)),
                theme=str(payload.get("theme", "light")),
                title=str(payload.get("title", "Grid Alignment Audit")),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="UI spacing and alignment grid auditor")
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
