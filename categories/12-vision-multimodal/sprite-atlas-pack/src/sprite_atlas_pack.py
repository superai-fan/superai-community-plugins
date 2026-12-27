"""Pure-stdlib 2D rectangle/sprite atlas packer (Shelf & MaxRects-lite)."""

from __future__ import annotations

import argparse
import html
import json
import math
import re
import sys
from typing import Any

PLUGIN_ID = "superai-sprite-atlas-pack"
_SVG_NS = "http://www.w3.org/2000/svg"

_THEMES: dict[str, dict[str, Any]] = {
    "light": {
        "bg": "#ffffff",
        "sheet": "#f1f5f9",
        "border": "#94a3b8",
        "text": "#0f172a",
        "muted": "#64748b",
        "halo": "#e2e8f0",
        "palette": ["#2563eb", "#059669", "#d97706", "#7c3aed", "#0891b2", "#db2777"],
    },
    "dark": {
        "bg": "#0f172a",
        "sheet": "#1e293b",
        "border": "#64748b",
        "text": "#f1f5f9",
        "muted": "#94a3b8",
        "halo": "#334155",
        "palette": ["#60a5fa", "#34d399", "#fbbf24", "#a78bfa", "#22d3ee", "#f472b6"],
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "pack_atlas",
        "description": "Pack 2D sprite rectangles using shelf or maxrects algorithm with padding/extrusion/rotation.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sprites": {"type": "array", "items": {"type": "object"}},
                "algorithm": {"type": "string", "enum": ["maxrects", "shelf"]},
                "padding": {"type": "integer"},
                "extrude": {"type": "integer"},
                "power_of_two": {"type": "boolean"},
                "allow_rotation": {"type": "boolean"},
                "max_size": {"type": "integer"},
            },
            "required": ["sprites"],
        },
    },
    {
        "name": "compare_algorithms",
        "description": "Benchmark shelf vs maxrects packing algorithms and select the best utilization.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sprites": {"type": "array", "items": {"type": "object"}},
                "padding": {"type": "integer"},
                "extrude": {"type": "integer"},
                "power_of_two": {"type": "boolean"},
                "allow_rotation": {"type": "boolean"},
            },
            "required": ["sprites"],
        },
    },
    {
        "name": "export_css_map",
        "description": "Export CSS sprite-sheet class definitions for packed sprites.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sprites": {"type": "array", "items": {"type": "object"}},
                "image_name": {"type": "string"},
                "prefix": {"type": "string"},
                "algorithm": {"type": "string", "enum": ["maxrects", "shelf"]},
                "padding": {"type": "integer"},
                "extrude": {"type": "integer"},
                "power_of_two": {"type": "boolean"},
            },
            "required": ["sprites"],
        },
    },
    {
        "name": "export_json_map",
        "description": "Export TexturePacker-style JSON frames and normalized UV coordinates.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sprites": {"type": "array", "items": {"type": "object"}},
                "image_name": {"type": "string"},
                "algorithm": {"type": "string", "enum": ["maxrects", "shelf"]},
                "padding": {"type": "integer"},
                "extrude": {"type": "integer"},
                "power_of_two": {"type": "boolean"},
                "allow_rotation": {"type": "boolean"},
            },
            "required": ["sprites"],
        },
    },
    {
        "name": "render_preview_svg",
        "description": "Render an accessible dark/light SVG preview of the packed sprite atlas.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "sprites": {"type": "array", "items": {"type": "object"}},
                "algorithm": {"type": "string", "enum": ["maxrects", "shelf"]},
                "padding": {"type": "integer"},
                "extrude": {"type": "integer"},
                "power_of_two": {"type": "boolean"},
                "allow_rotation": {"type": "boolean"},
                "theme": {"type": "string", "enum": ["light", "dark"]},
                "title": {"type": "string"},
            },
            "required": ["sprites"],
        },
    },
]


def _next_pow2(n: int) -> int:
    if n <= 1:
        return 1
    p = 1
    while p < n:
        p <<= 1
    return p


def _normalize_sprites(sprites: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(sprites, list) or not sprites:
        raise ValueError("sprites must be a non-empty list")
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for idx, item in enumerate(sprites):
        if not isinstance(item, dict):
            raise ValueError(f"sprites[{idx}] must be an object")
        sid = str(item.get("id") or item.get("name") or f"sprite_{idx}").strip()
        if sid in seen:
            raise ValueError(f"Duplicate sprite id: {sid!r}")
        seen.add(sid)
        w = int(item["width"])
        h = int(item["height"])
        if w <= 0 or h <= 0:
            raise ValueError(f"Sprite {sid!r} width/height must be positive integers")
        out.append({"id": sid, "width": w, "height": h})
    return out


def _choose_sheet_candidates(sprites: list[dict[str, Any]], gap: int, pot: bool, max_size: int) -> list[tuple[int, int]]:
    total_area = sum((s["width"] + gap) * (s["height"] + gap) for s in sprites)
    min_w = max(s["width"] + gap for s in sprites)
    min_h = max(s["height"] + gap for s in sprites)
    base = max(min_w, min_h, int(math.ceil(math.sqrt(total_area * 1.1))))
    if pot:
        start = _next_pow2(base)
        cands: list[tuple[int, int]] = []
        w = start
        while w <= max_size:
            h = max(_next_pow2(min_h), w // 2)
            while h <= w and h <= max_size:
                if w * h >= total_area:
                    cands.append((w, h))
                h *= 2
            w *= 2
        if not cands:
            cands.append((max_size, max_size))
        return sorted(cands, key=lambda pair: (pair[0] * pair[1], abs(pair[0] - pair[1])))
    side = max(min_w, min_h, int(math.ceil(math.sqrt(total_area * 1.05))))
    return [(side, side), (int(side * 1.25), side), (side, int(side * 1.25)), (max_size, max_size)]


def _pack_shelf(
    sprites: list[dict[str, Any]],
    sheet_w: int,
    sheet_h: int,
    padding: int,
    extrude: int,
    allow_rotation: bool,
) -> tuple[list[dict[str, Any]], list[str]]:
    margin = padding + extrude
    ordered = sorted(sprites, key=lambda s: (-max(s["height"], s["width"]), -s["width"], s["id"]))
    placed: list[dict[str, Any]] = []
    unpacked: list[str] = []
    cur_x = padding
    cur_y = padding
    shelf_h = 0

    for sp in ordered:
        sw, sh = sp["width"], sp["height"]
        rotated = False
        pw, ph = sw + extrude * 2, sh + extrude * 2
        if cur_x + pw + padding > sheet_w:
            if allow_rotation and cur_x + ph + padding <= sheet_w and sh <= shelf_h:
                pw, ph = ph, pw
                rotated = True
            else:
                cur_x = padding
                cur_y += shelf_h + padding
                shelf_h = 0
        if pw + padding * 2 > sheet_w or cur_y + ph + padding > sheet_h:
            if allow_rotation and not rotated and (sh + extrude * 2) + padding * 2 <= sheet_w and cur_y + (sw + extrude * 2) + padding <= sheet_h:
                pw, ph = sh + extrude * 2, sw + extrude * 2
                rotated = True
            else:
                unpacked.append(sp["id"])
                continue
        placed.append({
            "id": sp["id"],
            "x": cur_x + extrude,
            "y": cur_y + extrude,
            "width": sh if rotated else sw,
            "height": sw if rotated else sh,
            "orig_width": sw,
            "orig_height": sh,
            "rotated": rotated,
            "extrude": extrude,
        })
        cur_x += pw + padding
        shelf_h = max(shelf_h, ph)
    _ = margin
    return placed, unpacked


def _rects_overlap(a: tuple[int, int, int, int], b: tuple[int, int, int, int]) -> bool:
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    return ax < bx + bw and ax + aw > bx and ay < by + bh and ay + ah > by


def _split_free_rect(free: tuple[int, int, int, int], used: tuple[int, int, int, int]) -> list[tuple[int, int, int, int]]:
    fx, fy, fw, fh = free
    ux, uy, uw, uh = used
    out: list[tuple[int, int, int, int]] = []
    if uy > fy:
        out.append((fx, fy, fw, uy - fy))
    if uy + uh < fy + fh:
        out.append((fx, uy + uh, fw, (fy + fh) - (uy + uh)))
    if ux > fx:
        out.append((fx, fy, ux - fx, fh))
    if ux + uw < fx + fw:
        out.append((ux + uw, fy, (fx + fw) - (ux + uw), fh))
    return [(x, y, w, h) for x, y, w, h in out if w > 0 and h > 0]


def _prune_contained(rects: list[tuple[int, int, int, int]]) -> list[tuple[int, int, int, int]]:
    kept: list[tuple[int, int, int, int]] = []
    for i, (ax, ay, aw, ah) in enumerate(rects):
        contained = False
        for j, (bx, by, bw, bh) in enumerate(rects):
            if i != j and ax >= bx and ay >= by and ax + aw <= bx + bw and ay + ah <= by + bh:
                contained = True
                break
        if not contained:
            kept.append((ax, ay, aw, ah))
    return kept


def _pack_maxrects(
    sprites: list[dict[str, Any]],
    sheet_w: int,
    sheet_h: int,
    padding: int,
    extrude: int,
    allow_rotation: bool,
) -> tuple[list[dict[str, Any]], list[str]]:
    ordered = sorted(sprites, key=lambda s: (-(s["width"] * s["height"]), -max(s["width"], s["height"]), s["id"]))
    free_rects: list[tuple[int, int, int, int]] = [(padding, padding, max(0, sheet_w - padding), max(0, sheet_h - padding))]
    placed: list[dict[str, Any]] = []
    unpacked: list[str] = []

    for sp in ordered:
        sw, sh = sp["width"], sp["height"]
        need_w = sw + extrude * 2 + padding
        need_h = sh + extrude * 2 + padding
        best_score: tuple[int, int] | None = None
        best_rect: tuple[int, int, int, int] | None = None
        best_rot = False

        for fx, fy, fw, fh in free_rects:
            if need_w <= fw and need_h <= fh:
                short_fit = min(fw - need_w, fh - need_h)
                long_fit = max(fw - need_w, fh - need_h)
                score = (short_fit, long_fit)
                if best_score is None or score < best_score:
                    best_score = score
                    best_rect = (fx, fy, need_w, need_h)
                    best_rot = False
            if allow_rotation and need_h <= fw and need_w <= fh:
                short_fit = min(fw - need_h, fh - need_w)
                long_fit = max(fw - need_h, fh - need_w)
                score = (short_fit, long_fit)
                if best_score is None or score < best_score:
                    best_score = score
                    best_rect = (fx, fy, need_h, need_w)
                    best_rot = True

        if best_rect is None:
            unpacked.append(sp["id"])
            continue
        bx, by, bw, bh = best_rect
        placed.append({
            "id": sp["id"],
            "x": bx + extrude,
            "y": by + extrude,
            "width": sh if best_rot else sw,
            "height": sw if best_rot else sh,
            "orig_width": sw,
            "orig_height": sh,
            "rotated": best_rot,
            "extrude": extrude,
        })
        new_free: list[tuple[int, int, int, int]] = []
        for fr in free_rects:
            if _rects_overlap(fr, best_rect):
                new_free.extend(_split_free_rect(fr, best_rect))
            else:
                new_free.append(fr)
        free_rects = _prune_contained(new_free)
    return placed, unpacked


def pack_atlas(
    sprites: list[dict[str, Any]],
    algorithm: str = "maxrects",
    padding: int = 2,
    extrude: int = 0,
    power_of_two: bool = True,
    allow_rotation: bool = False,
    max_size: int = 4096,
) -> dict[str, Any]:
    """Pack 2D sprite rectangles into an atlas sheet."""
    if algorithm not in ("maxrects", "shelf"):
        raise ValueError("algorithm must be 'maxrects' or 'shelf'")
    if padding < 0 or extrude < 0:
        raise ValueError("padding and extrude must be >= 0")
    if max_size < 16:
        raise ValueError("max_size must be >= 16")
    norm = _normalize_sprites(sprites)
    gap = padding + extrude * 2
    packer = _pack_maxrects if algorithm == "maxrects" else _pack_shelf
    chosen: tuple[int, int, list[dict[str, Any]], list[str]] | None = None

    for cw, ch in _choose_sheet_candidates(norm, gap, power_of_two, max_size):
        placed, unpacked = packer(norm, cw, ch, padding, extrude, allow_rotation)
        if not unpacked:
            chosen = (cw, ch, placed, unpacked)
            break
        if chosen is None or len(placed) > len(chosen[2]):
            chosen = (cw, ch, placed, unpacked)

    assert chosen is not None
    sheet_w, sheet_h, placed, unpacked = chosen
    if not power_of_two and placed:
        sheet_w = max(p["x"] + p["width"] + extrude + padding for p in placed)
        sheet_h = max(p["y"] + p["height"] + extrude + padding for p in placed)
    sprite_area = sum(p["width"] * p["height"] for p in placed)
    sheet_area = max(1, sheet_w * sheet_h)
    util = round(sprite_area / sheet_area, 4)
    return {
        "algorithm": algorithm,
        "width": sheet_w,
        "height": sheet_h,
        "padding": padding,
        "extrude": extrude,
        "power_of_two": power_of_two,
        "allow_rotation": allow_rotation,
        "packed_count": len(placed),
        "unpacked_ids": unpacked,
        "sprite_area": sprite_area,
        "sheet_area": sheet_area,
        "utilization": util,
        "waste_ratio": round(1.0 - util, 4),
        "frames": placed,
    }


def compare_algorithms(
    sprites: list[dict[str, Any]],
    padding: int = 2,
    extrude: int = 0,
    power_of_two: bool = True,
    allow_rotation: bool = False,
) -> dict[str, Any]:
    """Compare shelf and maxrects algorithms on the same sprite list."""
    shelf_res = pack_atlas(sprites, algorithm="shelf", padding=padding, extrude=extrude, power_of_two=power_of_two, allow_rotation=allow_rotation)
    max_res = pack_atlas(sprites, algorithm="maxrects", padding=padding, extrude=extrude, power_of_two=power_of_two, allow_rotation=allow_rotation)
    winner = "maxrects" if (
        len(max_res["unpacked_ids"]) < len(shelf_res["unpacked_ids"])
        or (len(max_res["unpacked_ids"]) == len(shelf_res["unpacked_ids"]) and max_res["utilization"] >= shelf_res["utilization"])
    ) else "shelf"
    best = max_res if winner == "maxrects" else shelf_res
    return {
        "winner": winner,
        "best_utilization": best["utilization"],
        "shelf": {
            "width": shelf_res["width"], "height": shelf_res["height"],
            "utilization": shelf_res["utilization"], "packed_count": shelf_res["packed_count"],
        },
        "maxrects": {
            "width": max_res["width"], "height": max_res["height"],
            "utilization": max_res["utilization"], "packed_count": max_res["packed_count"],
        },
    }


def _safe_css_ident(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]+", "-", name).strip("-") or "item"


def export_css_map(
    sprites: list[dict[str, Any]],
    image_name: str = "atlas.png",
    prefix: str = "sprite",
    algorithm: str = "maxrects",
    padding: int = 2,
    extrude: int = 0,
    power_of_two: bool = True,
) -> dict[str, Any]:
    """Export CSS sprite-sheet rules for packed frames."""
    atlas = pack_atlas(sprites, algorithm=algorithm, padding=padding, extrude=extrude, power_of_two=power_of_two)
    safe_img = image_name.replace('"', "").replace("'", "")
    lines = [
        f".{prefix} {{",
        "  display: inline-block;",
        f'  background-image: url("{safe_img}");',
        f"  background-size: {atlas['width']}px {atlas['height']}px;",
        "  background-repeat: no-repeat;",
        "}",
    ]
    for fr in atlas["frames"]:
        cls = _safe_css_ident(fr["id"])
        lines.append(
            f".{prefix}-{cls} {{ width: {fr['width']}px; height: {fr['height']}px; "
            f"background-position: -{fr['x']}px -{fr['y']}px; }}"
        )
    return {
        "width": atlas["width"],
        "height": atlas["height"],
        "utilization": atlas["utilization"],
        "css": "\n".join(lines),
    }


def export_json_map(
    sprites: list[dict[str, Any]],
    image_name: str = "atlas.png",
    algorithm: str = "maxrects",
    padding: int = 2,
    extrude: int = 0,
    power_of_two: bool = True,
    allow_rotation: bool = False,
) -> dict[str, Any]:
    """Export TexturePacker-style JSON coordinate and normalized UV map."""
    atlas = pack_atlas(sprites, algorithm=algorithm, padding=padding, extrude=extrude, power_of_two=power_of_two, allow_rotation=allow_rotation)
    sw, sh = float(atlas["width"]), float(atlas["height"])
    frames: dict[str, Any] = {}
    for fr in atlas["frames"]:
        frames[fr["id"]] = {
            "frame": {"x": fr["x"], "y": fr["y"], "w": fr["width"], "h": fr["height"]},
            "rotated": fr["rotated"],
            "sourceSize": {"w": fr["orig_width"], "h": fr["orig_height"]},
            "uv": {
                "u0": round(fr["x"] / sw, 6),
                "v0": round(fr["y"] / sh, 6),
                "u1": round((fr["x"] + fr["width"]) / sw, 6),
                "v1": round((fr["y"] + fr["height"]) / sh, 6),
            },
        }
    return {
        "meta": {
            "image": image_name,
            "size": {"w": atlas["width"], "h": atlas["height"]},
            "algorithm": algorithm,
            "utilization": atlas["utilization"],
        },
        "frames": frames,
    }


def render_preview_svg(
    sprites: list[dict[str, Any]],
    algorithm: str = "maxrects",
    padding: int = 2,
    extrude: int = 0,
    power_of_two: bool = True,
    allow_rotation: bool = False,
    theme: str = "light",
    title: str = "Sprite Atlas Preview",
) -> dict[str, Any]:
    """Render an accessible dark/light SVG preview of the packed atlas."""
    t_key = (theme or "light").strip().lower()
    if t_key not in _THEMES:
        raise ValueError("theme must be 'light' or 'dark'")
    th = _THEMES[t_key]
    atlas = pack_atlas(sprites, algorithm=algorithm, padding=padding, extrude=extrude, power_of_two=power_of_two, allow_rotation=allow_rotation)
    aw, ah = atlas["width"], atlas["height"]
    scale = max(1.0, min(4.0, 512.0 / max(aw, ah, 1)))
    vw = int(math.ceil(aw * scale)) + 48
    vh = int(math.ceil(ah * scale)) + 76
    desc = f"Packed {atlas['packed_count']} sprites into {aw}x{ah} ({atlas['utilization'] * 100:.1f}% utilized)."
    esc = lambda s: html.escape(str(s), quote=True)
    parts = [
        f'<svg xmlns="{_SVG_NS}" viewBox="0 0 {vw} {vh}" width="{vw}" height="{vh}" '
        f'role="img" aria-labelledby="atlas-title atlas-desc" style="font-family:system-ui,sans-serif;background:{th["bg"]}">',
        f'<title id="atlas-title">{esc(title)}</title>',
        f'<desc id="atlas-desc">{esc(desc)}</desc>',
        f'<rect x="0" y="0" width="{vw}" height="{vh}" fill="{th["bg"]}"/>',
        f'<text x="24" y="28" fill="{th["text"]}" font-size="15" font-weight="700">{esc(title)}</text>',
        f'<text x="24" y="46" fill="{th["muted"]}" font-size="11">{aw}x{ah} | {algorithm} | util {atlas["utilization"] * 100:.1f}%</text>',
        f'<rect x="24" y="56" width="{aw * scale:.1f}" height="{ah * scale:.1f}" fill="{th["sheet"]}" stroke="{th["border"]}" stroke-width="1.2"/>',
    ]
    for idx, fr in enumerate(atlas["frames"]):
        col = th["palette"][idx % len(th["palette"])]
        if extrude > 0:
            hx = 24 + (fr["x"] - extrude) * scale
            hy = 56 + (fr["y"] - extrude) * scale
            hw = (fr["width"] + extrude * 2) * scale
            hh = (fr["height"] + extrude * 2) * scale
            parts.append(f'<rect x="{hx:.1f}" y="{hy:.1f}" width="{hw:.1f}" height="{hh:.1f}" fill="{th["halo"]}"/>')
        rx = 24 + fr["x"] * scale
        ry = 56 + fr["y"] * scale
        rw = fr["width"] * scale
        rh = fr["height"] * scale
        tip = f"{fr['id']}: {fr['width']}x{fr['height']} at ({fr['x']}, {fr['y']})" + (" [R]" if fr["rotated"] else "")
        parts.append(f'<rect x="{rx:.1f}" y="{ry:.1f}" width="{rw:.1f}" height="{rh:.1f}" fill="{col}" fill-opacity="0.82" stroke="{th["bg"]}" stroke-width="1"><title>{esc(tip)}</title></rect>')
        if rw >= 28 and rh >= 16:
            parts.append(f'<text x="{rx + rw / 2:.1f}" y="{ry + rh / 2 + 3.5:.1f}" text-anchor="middle" fill="#ffffff" font-size="10">{esc(fr["id"][:12])}</text>')
    parts.append("</svg>")
    return {
        "width": atlas["width"],
        "height": atlas["height"],
        "utilization": atlas["utilization"],
        "accessible": True,
        "svg": "\n".join(parts),
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool invocation."""
    payload = args or {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "pack_atlas":
            res = pack_atlas(
                payload["sprites"],
                algorithm=str(payload.get("algorithm", "maxrects")),
                padding=int(payload.get("padding", 2)),
                extrude=int(payload.get("extrude", 0)),
                power_of_two=bool(payload.get("power_of_two", True)),
                allow_rotation=bool(payload.get("allow_rotation", False)),
                max_size=int(payload.get("max_size", 4096)),
            )
        elif name == "compare_algorithms":
            res = compare_algorithms(
                payload["sprites"],
                padding=int(payload.get("padding", 2)),
                extrude=int(payload.get("extrude", 0)),
                power_of_two=bool(payload.get("power_of_two", True)),
                allow_rotation=bool(payload.get("allow_rotation", False)),
            )
        elif name == "export_css_map":
            res = export_css_map(
                payload["sprites"],
                image_name=str(payload.get("image_name", "atlas.png")),
                prefix=str(payload.get("prefix", "sprite")),
                algorithm=str(payload.get("algorithm", "maxrects")),
                padding=int(payload.get("padding", 2)),
                extrude=int(payload.get("extrude", 0)),
                power_of_two=bool(payload.get("power_of_two", True)),
            )
        elif name == "export_json_map":
            res = export_json_map(
                payload["sprites"],
                image_name=str(payload.get("image_name", "atlas.png")),
                algorithm=str(payload.get("algorithm", "maxrects")),
                padding=int(payload.get("padding", 2)),
                extrude=int(payload.get("extrude", 0)),
                power_of_two=bool(payload.get("power_of_two", True)),
                allow_rotation=bool(payload.get("allow_rotation", False)),
            )
        elif name == "render_preview_svg":
            res = render_preview_svg(
                payload["sprites"],
                algorithm=str(payload.get("algorithm", "maxrects")),
                padding=int(payload.get("padding", 2)),
                extrude=int(payload.get("extrude", 0)),
                power_of_two=bool(payload.get("power_of_two", True)),
                allow_rotation=bool(payload.get("allow_rotation", False)),
                theme=str(payload.get("theme", "light")),
                title=str(payload.get("title", "Sprite Atlas Preview")),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="2D sprite atlas rectangle packer")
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
