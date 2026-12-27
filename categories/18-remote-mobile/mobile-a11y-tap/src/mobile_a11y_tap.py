"""Touch-Target Spacing & Thumb-Zone Auditor - stdlib only.

Validates mobile UI bounding rects against iOS 44pt / Material 48dp minimum
tap sizes, computes inter-target overlap and spacing, scores one-handed
thumb-zone reachability, and renders standalone SVG heatmaps.
"""

from __future__ import annotations

import argparse
import html
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-mobile-a11y-tap"

STANDARDS: dict[str, dict[str, float]] = {
    "ios": {"min_size": 44.0, "min_gap": 8.0},
    "material": {"min_size": 48.0, "min_gap": 8.0},
    "wcag": {"min_size": 44.0, "min_gap": 6.0},
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_touch_targets",
        "description": "Audit mobile UI control bounding rects against iOS/Material/WCAG minimum tap sizes and spacing.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "elements": {"type": "array", "description": "List of {id, x, y, w, h, primary} bounding rect dicts."},
                "standard": {"type": "string", "enum": ["ios", "material", "wcag"], "description": "Target sizing standard (default ios)."},
            },
            "required": ["elements"],
        },
    },
    {
        "name": "score_thumb_zones",
        "description": "Classify mobile controls into natural, stretch, or hard one-handed thumb-zone reachability tiers.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "elements": {"type": "array", "description": "List of {id, x, y, w, h, primary} dicts."},
                "viewport_width": {"type": "number", "description": "Viewport width in logical px (default 390)."},
                "viewport_height": {"type": "number", "description": "Viewport height in logical px (default 844)."},
                "handedness": {"type": "string", "enum": ["right", "left"], "description": "Dominant grip hand (default right)."},
            },
            "required": ["elements"],
        },
    },
    {
        "name": "check_target_spacing",
        "description": "Measure pairwise edge-to-edge gaps and detect overlapping or crowded mobile touch targets.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "elements": {"type": "array", "description": "List of {id, x, y, w, h} bounding rect dicts."},
                "min_gap": {"type": "number", "description": "Minimum recommended gap in px (default 8.0)."},
            },
            "required": ["elements"],
        },
    },
    {
        "name": "render_touch_heatmap_svg",
        "description": "Render a standalone zero-CDN SVG viewport preview highlighting touch-target violations and thumb zones.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "elements": {"type": "array", "description": "List of {id, x, y, w, h, primary} dicts."},
                "viewport_width": {"type": "number", "description": "Viewport width in logical px (default 390)."},
                "viewport_height": {"type": "number", "description": "Viewport height in logical px (default 844)."},
                "standard": {"type": "string", "enum": ["ios", "material", "wcag"], "description": "Sizing standard (default ios)."},
                "handedness": {"type": "string", "enum": ["right", "left"], "description": "Grip hand (default right)."},
            },
            "required": ["elements"],
        },
    },
]


def _normalize_elements(raw: Any) -> list[dict[str, Any]]:
    if not isinstance(raw, list) or not raw:
        raise ValueError("elements must be a non-empty list")
    out: list[dict[str, Any]] = []
    for idx, item in enumerate(raw):
        if not isinstance(item, dict):
            raise ValueError(f"elements[{idx}] must be an object")
        eid = str(item.get("id") or f"el-{idx + 1}").strip()
        x = float(item.get("x", 0.0))
        y = float(item.get("y", 0.0))
        w = float(item.get("w", 0.0))
        h = float(item.get("h", 0.0))
        if w <= 0 or h <= 0:
            raise ValueError(f"element '{eid}': width and height must be positive")
        out.append({"id": eid, "x": x, "y": y, "w": w, "h": h, "primary": bool(item.get("primary", False))})
    return out


def _rect_gap(a: dict[str, Any], b: dict[str, Any]) -> tuple[bool, float]:
    ax1, ay1 = a["x"] + a["w"], a["y"] + a["h"]
    bx1, by1 = b["x"] + b["w"], b["y"] + b["h"]

    dx = max(0.0, max(b["x"] - ax1, a["x"] - bx1))
    dy = max(0.0, max(b["y"] - ay1, a["y"] - by1))
    overlap = (dx == 0.0 and dy == 0.0) and not (ax1 == b["x"] or bx1 == a["x"] or ay1 == b["y"] or by1 == a["y"])
    dist = math.hypot(dx, dy)
    return overlap, round(dist, 2)


def check_target_spacing(
    elements: list[dict[str, Any]],
    min_gap: float = 8.0,
) -> dict[str, Any]:
    """Compute pairwise edge-to-edge distances and detect overlapping/crowded controls."""
    norm = _normalize_elements(elements)
    gap_req = max(0.0, float(min_gap))
    overlaps: list[dict[str, Any]] = []
    crowded: list[dict[str, Any]] = []

    for i in range(len(norm)):
        for j in range(i + 1, len(norm)):
            a, b = norm[i], norm[j]
            is_ov, dist = _rect_gap(a, b)
            if is_ov:
                overlaps.append({"a": a["id"], "b": b["id"], "gap_px": 0.0})
            elif dist < gap_req:
                crowded.append({"a": a["id"], "b": b["id"], "gap_px": dist, "min_gap": gap_req})

    return {
        "passed": not overlaps and not crowded,
        "element_count": len(norm),
        "min_gap": gap_req,
        "overlap_count": len(overlaps),
        "crowded_count": len(crowded),
        "overlaps": overlaps,
        "crowded": crowded,
    }


def audit_touch_targets(
    elements: list[dict[str, Any]],
    standard: str = "ios",
) -> dict[str, Any]:
    """Audit touch-target minimum sizes, overlaps, and crowded spacing."""
    std = str(standard or "ios").strip().lower()
    if std not in STANDARDS:
        raise ValueError(f"Unsupported standard '{std}'")
    cfg = STANDARDS[std]
    min_sz = cfg["min_size"]
    min_gap = cfg["min_gap"]

    norm = _normalize_elements(elements)
    undersized: list[dict[str, Any]] = []
    for el in norm:
        if el["w"] < min_sz or el["h"] < min_sz:
            undersized.append(
                {
                    "id": el["id"],
                    "width": el["w"],
                    "height": el["h"],
                    "required_min": min_sz,
                    "short_w": round(max(0.0, min_sz - el["w"]), 2),
                    "short_h": round(max(0.0, min_sz - el["h"]), 2),
                }
            )

    spacing = check_target_spacing(elements, min_gap=min_gap)
    passed = not undersized and spacing["overlap_count"] == 0
    return {
        "passed": passed,
        "standard": std,
        "min_size_px": min_sz,
        "min_gap_px": min_gap,
        "element_count": len(norm),
        "undersized_count": len(undersized),
        "undersized": undersized,
        "overlap_count": spacing["overlap_count"],
        "overlaps": spacing["overlaps"],
        "crowded_count": spacing["crowded_count"],
        "crowded": spacing["crowded"],
    }


def score_thumb_zones(
    elements: list[dict[str, Any]],
    viewport_width: float = 390.0,
    viewport_height: float = 844.0,
    handedness: str = "right",
) -> dict[str, Any]:
    """Classify controls into natural, stretch, or hard one-handed thumb reach zones."""
    norm = _normalize_elements(elements)
    vw = max(200.0, float(viewport_width))
    vh = max(300.0, float(viewport_height))
    hand = str(handedness or "right").strip().lower()
    if hand not in ("right", "left"):
        raise ValueError("handedness must be 'right' or 'left'")

    # Approximate thumb pivot near lower dominant corner
    pivot_x = vw * (0.90 if hand == "right" else 0.10)
    pivot_y = vh * 0.88
    nat_radius = vh * 0.36
    str_radius = vh * 0.62

    zone_counts = {"natural": 0, "stretch": 0, "hard": 0}
    scored: list[dict[str, Any]] = []
    primary_hard: list[str] = []

    for el in norm:
        cx = el["x"] + el["w"] / 2.0
        cy = el["y"] + el["h"] / 2.0
        dist = math.hypot(cx - pivot_x, cy - pivot_y)
        if dist <= nat_radius:
            zone = "natural"
        elif dist <= str_radius:
            zone = "stretch"
        else:
            zone = "hard"
        zone_counts[zone] += 1
        if el["primary"] and zone == "hard":
            primary_hard.append(el["id"])
        scored.append(
            {
                "id": el["id"],
                "center": [round(cx, 1), round(cy, 1)],
                "distance_px": round(dist, 1),
                "zone": zone,
                "primary": el["primary"],
            }
        )

    weights = {"natural": 100.0, "stretch": 65.0, "hard": 25.0}
    avg_score = sum(weights[s["zone"]] for s in scored) / len(scored)
    return {
        "handedness": hand,
        "viewport": [vw, vh],
        "ergonomics_score": round(avg_score, 1),
        "zone_counts": zone_counts,
        "primary_in_hard_zone": primary_hard,
        "elements": scored,
    }


def render_touch_heatmap_svg(
    elements: list[dict[str, Any]],
    viewport_width: float = 390.0,
    viewport_height: float = 844.0,
    standard: str = "ios",
    handedness: str = "right",
) -> dict[str, Any]:
    """Render a standalone zero-CDN SVG viewport heatmap of tap targets and thumb reach."""
    norm = _normalize_elements(elements)
    vw = max(200.0, float(viewport_width))
    vh = max(300.0, float(viewport_height))
    audit = audit_touch_targets(elements, standard=standard)
    thumb = score_thumb_zones(elements, viewport_width=vw, viewport_height=vh, handedness=handedness)

    bad_ids = {u["id"] for u in audit["undersized"]}
    zone_map = {e["id"]: e["zone"] for e in thumb["elements"]}
    zone_colors = {"natural": "#16a34a", "stretch": "#d97706", "hard": "#64748b"}

    pivot_x = vw * (0.90 if handedness == "right" else 0.10)
    pivot_y = vh * 0.88
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {vw:.0f} {vh:.0f}" width="{vw:.0f}" height="{vh:.0f}" role="img" aria-label="Touch target heatmap">',
        f'<rect width="{vw:.0f}" height="{vh:.0f}" rx="28" fill="#f8fafc" stroke="#cbd5e1" stroke-width="2"/>',
        f'<circle cx="{pivot_x:.1f}" cy="{pivot_y:.1f}" r="{vh * 0.62:.1f}" fill="#fef3c7" fill-opacity="0.35"/>',
        f'<circle cx="{pivot_x:.1f}" cy="{pivot_y:.1f}" r="{vh * 0.36:.1f}" fill="#bbf7d0" fill-opacity="0.45"/>',
    ]
    for el in norm:
        eid = el["id"]
        is_bad = eid in bad_ids
        fill = "#ef4444" if is_bad else zone_colors[zone_map[eid]]
        safe_id = html.escape(eid)
        parts.append(
            f'<rect x="{el["x"]:.1f}" y="{el["y"]:.1f}" width="{el["w"]:.1f}" height="{el["h"]:.1f}" '
            f'rx="8" fill="{fill}" fill-opacity="0.72" stroke="#0f172a" stroke-width="1">'
            f"<title>{safe_id} ({el['w']:.0f}x{el['h']:.0f}, {zone_map[eid]})</title></rect>"
        )
    parts.append("</svg>")
    return {
        "viewport": [vw, vh],
        "standard": standard,
        "handedness": handedness,
        "ergonomics_score": thumb["ergonomics_score"],
        "svg": "".join(parts),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")

    if name == "audit_touch_targets":
        return audit_touch_targets(elements=args["elements"], standard=args.get("standard", "ios"))
    if name == "score_thumb_zones":
        return score_thumb_zones(
            elements=args["elements"],
            viewport_width=args.get("viewport_width", 390.0),
            viewport_height=args.get("viewport_height", 844.0),
            handedness=args.get("handedness", "right"),
        )
    if name == "check_target_spacing":
        return check_target_spacing(elements=args["elements"], min_gap=args.get("min_gap", 8.0))
    if name == "render_touch_heatmap_svg":
        return render_touch_heatmap_svg(
            elements=args["elements"],
            viewport_width=args.get("viewport_width", 390.0),
            viewport_height=args.get("viewport_height", 844.0),
            standard=args.get("standard", "ios"),
            handedness=args.get("handedness", "right"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Touch-Target Spacing & Thumb-Zone Auditor CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string for the tool.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0

    if not ns.tool:
        parser.error("Specify --list-tools or --tool <name>")

    try:
        parsed_args = json.loads(ns.args)
        result = handle_tool_call(ns.tool, parsed_args)
    except (json.JSONDecodeError, KeyError, ValueError, TypeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
