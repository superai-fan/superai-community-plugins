"""Pure-stdlib viewport-aware popover and tooltip placement solver with flip/shift avoidance."""

from __future__ import annotations

import argparse
import html
import json
import sys
from typing import Any

PLUGIN_ID = "superai-tooltip-pos-solver"

_OPPOSITE_SIDE = {
    "top": "bottom",
    "bottom": "top",
    "left": "right",
    "right": "left",
}

_ALL_PLACEMENTS = (
    "top", "top-start", "top-end",
    "bottom", "bottom-start", "bottom-end",
    "left", "left-start", "left-end",
    "right", "right-start", "right-end",
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "solve_popover_position",
        "description": "Compute optimal popover coordinates with flip/shift collision avoidance and arrow offset.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "anchor": {"type": "object"},
                "popover": {"type": "object"},
                "viewport": {"type": "object"},
                "placement": {"type": "string", "enum": list(_ALL_PLACEMENTS), "default": "top"},
                "offset_px": {"type": "number", "default": 8},
                "padding_px": {"type": "number", "default": 8},
            },
            "required": ["anchor", "popover", "viewport"],
        },
    },
    {
        "name": "evaluate_all_placements",
        "description": "Score and rank all 12 standard placements for zero overflow and available margin.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "anchor": {"type": "object"},
                "popover": {"type": "object"},
                "viewport": {"type": "object"},
                "offset_px": {"type": "number", "default": 8},
                "padding_px": {"type": "number", "default": 8},
            },
            "required": ["anchor", "popover", "viewport"],
        },
    },
    {
        "name": "check_tooltip_collisions",
        "description": "Detect overlaps between multiple open popover rects and viewport clipping.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rects": {"type": "array", "items": {"type": "object"}},
                "viewport": {"type": "object"},
            },
            "required": ["rects", "viewport"],
        },
    },
    {
        "name": "render_placement_svg",
        "description": "Render a zero-CDN inline SVG diagram showing anchor, placed popover, and arrow.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "anchor": {"type": "object"},
                "popover": {"type": "object"},
                "viewport": {"type": "object"},
                "placement": {"type": "string", "default": "top"},
                "offset_px": {"type": "number", "default": 8},
                "padding_px": {"type": "number", "default": 8},
            },
            "required": ["anchor", "popover", "viewport"],
        },
    },
]


def _split_placement(placement: str) -> tuple[str, str]:
    p = placement.strip().lower()
    if p not in _ALL_PLACEMENTS:
        raise ValueError(f"Unsupported placement '{placement}'")
    if "-" in p:
        side, align = p.split("-", 1)
        return side, align
    return p, "center"


def _raw_coords(
    anchor: dict[str, Any],
    popover: dict[str, Any],
    side: str,
    align: str,
    offset_px: float,
) -> tuple[float, float]:
    ax, ay = float(anchor["x"]), float(anchor["y"])
    aw, ah = float(anchor["width"]), float(anchor["height"])
    pw, ph = float(popover["width"]), float(popover["height"])

    if side == "top":
        y = ay - ph - offset_px
    elif side == "bottom":
        y = ay + ah + offset_px
    elif side == "left":
        x = ax - pw - offset_px
    else:
        x = ax + aw + offset_px

    if side in {"top", "bottom"}:
        if align == "start":
            x = ax
        elif align == "end":
            x = ax + aw - pw
        else:
            x = ax + (aw - pw) / 2.0
    else:
        if align == "start":
            y = ay
        elif align == "end":
            y = ay + ah - ph
        else:
            y = ay + (ah - ph) / 2.0
    return x, y


def _overflow_amounts(
    x: float,
    y: float,
    pw: float,
    ph: float,
    vw: float,
    vh: float,
    pad: float,
) -> dict[str, float]:
    return {
        "top": max(0.0, pad - y),
        "bottom": max(0.0, (y + ph) - (vh - pad)),
        "left": max(0.0, pad - x),
        "right": max(0.0, (x + pw) - (vw - pad)),
    }


def solve_popover_position(
    anchor: dict[str, Any],
    popover: dict[str, Any],
    viewport: dict[str, Any],
    placement: str = "top",
    offset_px: float = 8.0,
    padding_px: float = 8.0,
) -> dict[str, Any]:
    """Compute viewport-safe popover coordinates with flip and shift middleware."""
    side, align = _split_placement(placement)
    vw, vh = float(viewport["width"]), float(viewport["height"])
    pw, ph = float(popover["width"]), float(popover["height"])
    ax, ay = float(anchor["x"]), float(anchor["y"])
    aw, ah = float(anchor["width"]), float(anchor["height"])
    if vw <= 0 or vh <= 0 or pw <= 0 or ph <= 0:
        raise ValueError("Viewport and popover dimensions must be positive")

    x, y = _raw_coords(anchor, popover, side, align, offset_px)
    ov = _overflow_amounts(x, y, pw, ph, vw, vh, padding_px)
    flipped = False
    chosen_side = side

    # Try flipping primary axis if preferred side overflows
    if ov[side] > 0:
        opp = _OPPOSITE_SIDE[side]
        ox, oy = _raw_coords(anchor, popover, opp, align, offset_px)
        opp_ov = _overflow_amounts(ox, oy, pw, ph, vw, vh, padding_px)
        if opp_ov[opp] < ov[side]:
            chosen_side = opp
            x, y, ov = ox, oy, opp_ov
            flipped = True

    # Cross-axis shift clamping inside viewport padding
    orig_x, orig_y = x, y
    min_x = padding_px
    max_x = max(padding_px, vw - padding_px - pw)
    min_y = padding_px
    max_y = max(padding_px, vh - padding_px - ph)
    x = max(min_x, min(max_x, x))
    y = max(min_y, min(max_y, y))
    shift_x = round(x - orig_x, 2)
    shift_y = round(y - orig_y, 2)
    shifted = abs(shift_x) > 0.01 or abs(shift_y) > 0.01

    final_ov = _overflow_amounts(x, y, pw, ph, vw, vh, padding_px)
    final_placement = chosen_side if align == "center" else f"{chosen_side}-{align}"

    # Compute arrow offset relative to popover top-left
    arrow_x: float | None = None
    arrow_y: float | None = None
    if chosen_side in {"top", "bottom"}:
        arrow_x = round(max(8.0, min(pw - 8.0, (ax + aw / 2.0) - x)), 2)
        arrow_y = round(ph if chosen_side == "top" else 0.0, 2)
    else:
        arrow_y = round(max(8.0, min(ph - 8.0, (ay + ah / 2.0) - y)), 2)
        arrow_x = round(pw if chosen_side == "left" else 0.0, 2)

    return {
        "requested_placement": placement,
        "placement": final_placement,
        "x": round(x, 2),
        "y": round(y, 2),
        "width": round(pw, 2),
        "height": round(ph, 2),
        "flipped": flipped,
        "shifted": shifted,
        "shift_offset": {"x": shift_x, "y": shift_y},
        "arrow": {"x": arrow_x, "y": arrow_y, "side": _OPPOSITE_SIDE[chosen_side]},
        "overflow_px": {k: round(v, 2) for k, v in final_ov.items()},
        "fits_viewport": all(v == 0.0 for v in final_ov.values()),
    }


def evaluate_all_placements(
    anchor: dict[str, Any],
    popover: dict[str, Any],
    viewport: dict[str, Any],
    offset_px: float = 8.0,
    padding_px: float = 8.0,
) -> dict[str, Any]:
    """Rank all 12 standard placements by fit, flip-freedom, and shift magnitude."""
    scored: list[dict[str, Any]] = []
    for pl in _ALL_PLACEMENTS:
        res = solve_popover_position(anchor, popover, viewport, placement=pl, offset_px=offset_px, padding_px=padding_px)
        total_ov = sum(res["overflow_px"].values())
        shift_mag = abs(res["shift_offset"]["x"]) + abs(res["shift_offset"]["y"])
        score = 100.0 - (total_ov * 2.0) - (20.0 if res["flipped"] else 0.0) - (shift_mag * 0.25)
        scored.append(
            {
                "placement": pl,
                "final_placement": res["placement"],
                "score": round(max(0.0, score), 2),
                "fits_viewport": res["fits_viewport"],
                "flipped": res["flipped"],
                "shifted": res["shifted"],
                "x": res["x"],
                "y": res["y"],
            }
        )
    scored.sort(key=lambda item: (-item["score"], item["flipped"], item["shifted"], item["placement"]))
    return {
        "best_placement": scored[0]["placement"],
        "candidates": scored,
    }


def check_tooltip_collisions(rects: list[dict[str, Any]], viewport: dict[str, Any]) -> dict[str, Any]:
    """Detect pairwise overlaps among popovers and viewport edge clippings."""
    if not isinstance(rects, list):
        raise ValueError("rects must be a list")
    vw, vh = float(viewport["width"]), float(viewport["height"])
    overlaps: list[dict[str, Any]] = []
    clipped: list[dict[str, Any]] = []

    for i, a in enumerate(rects):
        aid = str(a.get("id") or f"r{i}")
        ax, ay, aw, ah = float(a["x"]), float(a["y"]), float(a["width"]), float(a["height"])
        if ax < 0 or ay < 0 or ax + aw > vw or ay + ah > vh:
            clipped.append({"id": aid, "rect": [ax, ay, aw, ah]})
        for j in range(i + 1, len(rects)):
            b = rects[j]
            bid = str(b.get("id") or f"r{j}")
            bx, by, bw, bh = float(b["x"]), float(b["y"]), float(b["width"]), float(b["height"])
            ix = max(0.0, min(ax + aw, bx + bw) - max(ax, bx))
            iy = max(0.0, min(ay + ah, by + bh) - max(ay, by))
            if ix > 0 and iy > 0:
                overlaps.append(
                    {
                        "pair": [aid, bid],
                        "overlap_area": round(ix * iy, 2),
                        "overlap_size": {"width": round(ix, 2), "height": round(iy, 2)},
                    }
                )
    return {
        "rect_count": len(rects),
        "collision_free": not overlaps and not clipped,
        "overlap_count": len(overlaps),
        "clipped_count": len(clipped),
        "overlaps": overlaps,
        "clipped": clipped,
    }


def render_placement_svg(
    anchor: dict[str, Any],
    popover: dict[str, Any],
    viewport: dict[str, Any],
    placement: str = "top",
    offset_px: float = 8.0,
    padding_px: float = 8.0,
) -> dict[str, Any]:
    """Render a zero-CDN inline SVG illustrating anchor, popover, and arrow."""
    res = solve_popover_position(anchor, popover, viewport, placement=placement, offset_px=offset_px, padding_px=padding_px)
    vw, vh = float(viewport["width"]), float(viewport["height"])
    ax, ay, aw, ah = float(anchor["x"]), float(anchor["y"]), float(anchor["width"]), float(anchor["height"])
    px, py, pw, ph = res["x"], res["y"], res["width"], res["height"]
    arr_x = px + res["arrow"]["x"]
    arr_y = py + res["arrow"]["y"]
    label = html.escape(f"placement={res['placement']} flipped={res['flipped']}")
    svg = (
        f'<svg role="img" aria-label="{label}" viewBox="0 0 {vw:.0f} {vh:.0f}" '
        f'width="100%" style="max-width:{min(720, int(vw))}px;display:block;border:1px solid #cbd5e1;background:#f8fafc">'
        f'<rect x="{ax}" y="{ay}" width="{aw}" height="{ah}" rx="6" fill="#2563eb"/>'
        f'<text x="{ax + aw / 2:.1f}" y="{ay + ah / 2 + 4:.1f}" text-anchor="middle" fill="#fff" font-family="monospace" font-size="11">anchor</text>'
        f'<rect x="{px}" y="{py}" width="{pw}" height="{ph}" rx="8" fill="#0f172a" opacity="0.92"/>'
        f'<circle cx="{arr_x:.1f}" cy="{arr_y:.1f}" r="4" fill="#f59e0b"/>'
        f'<text x="{px + pw / 2:.1f}" y="{py + ph / 2 + 4:.1f}" text-anchor="middle" fill="#fff" font-family="monospace" font-size="11">{html.escape(res["placement"])}</text>'
        "</svg>"
    )
    return {"placement": res["placement"], "flipped": res["flipped"], "svg": svg}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool calls for superai-tooltip-pos-solver."""
    args = arguments or {}
    if name == "solve_popover_position":
        if "anchor" not in args or "popover" not in args or "viewport" not in args:
            raise ValueError("Missing required arguments: anchor, popover, viewport")
        return solve_popover_position(
            args["anchor"],
            args["popover"],
            args["viewport"],
            placement=str(args.get("placement", "top")),
            offset_px=float(args.get("offset_px", 8)),
            padding_px=float(args.get("padding_px", 8)),
        )
    if name == "evaluate_all_placements":
        if "anchor" not in args or "popover" not in args or "viewport" not in args:
            raise ValueError("Missing required arguments: anchor, popover, viewport")
        return evaluate_all_placements(
            args["anchor"],
            args["popover"],
            args["viewport"],
            offset_px=float(args.get("offset_px", 8)),
            padding_px=float(args.get("padding_px", 8)),
        )
    if name == "check_tooltip_collisions":
        if "rects" not in args or "viewport" not in args:
            raise ValueError("Missing required arguments: rects, viewport")
        return check_tooltip_collisions(args["rects"], args["viewport"])
    if name == "render_placement_svg":
        if "anchor" not in args or "popover" not in args or "viewport" not in args:
            raise ValueError("Missing required arguments: anchor, popover, viewport")
        return render_placement_svg(
            args["anchor"],
            args["popover"],
            args["viewport"],
            placement=str(args.get("placement", "top")),
            offset_px=float(args.get("offset_px", 8)),
            padding_px=float(args.get("padding_px", 8)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Viewport-Aware Popover & Tooltip Placement")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specification as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide either --list-tools or --tool <name>")
    args = json.loads(parsed.args)
    if not isinstance(args, dict):
        parser.error("--args must decode to a JSON object")
    result = handle_tool_call(parsed.tool, args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
