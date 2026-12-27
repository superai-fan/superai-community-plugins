"""Pure Python 3.12 stdlib 10x10 Battleship referee, shot resolver, and probability heatmap lab."""

from __future__ import annotations

import argparse
import html
import json
from typing import Any

PLUGIN_ID = "superai-battleship-grid"
SIZE = 10
ROW_LABELS = "ABCDEFGHIJ"
STANDARD_FLEET: list[tuple[str, int]] = [
    ("carrier", 5),
    ("battleship", 4),
    ("cruiser", 3),
    ("submarine", 3),
    ("destroyer", 2),
]

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_fleet",
        "description": "Validate 10x10 Battleship fleet bounds, overlaps, composition, and optional no-touch adjacency rule.",
        "inputSchema": {
            "type": "object",
            "required": ["ships"],
            "properties": {
                "ships": {
                    "type": "array",
                    "items": {"type": "object"},
                    "description": "List of ships with name, start ('A1'), orientation ('H'|'V'), length.",
                },
                "allow_touching": {"type": "boolean", "default": True},
                "require_standard_fleet": {"type": "boolean", "default": True},
            },
        },
    },
    {
        "name": "resolve_shots",
        "description": "Replay shots against a valid Battleship fleet tracking hits, misses, sunk ships, and accuracy.",
        "inputSchema": {
            "type": "object",
            "required": ["ships", "shots"],
            "properties": {
                "ships": {"type": "array", "items": {"type": "object"}},
                "shots": {"type": "array", "items": {"type": "string"}},
            },
        },
    },
    {
        "name": "compute_heatmap",
        "description": "Compute targeting probability heatmap across all valid placements of remaining ships.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "hits": {"type": "array", "items": {"type": "string"}, "default": []},
                "misses": {"type": "array", "items": {"type": "string"}, "default": []},
                "sunk_cells": {"type": "array", "items": {"type": "string"}, "default": []},
                "remaining_lengths": {"type": "array", "items": {"type": "integer"}},
                "top_k": {"type": "integer", "minimum": 1, "maximum": 20, "default": 5},
            },
        },
    },
    {
        "name": "render_heatmap_svg",
        "description": "Render a standalone zero-CDN SVG probability heatmap showing hits, misses, and top cells.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "hits": {"type": "array", "items": {"type": "string"}, "default": []},
                "misses": {"type": "array", "items": {"type": "string"}, "default": []},
                "sunk_cells": {"type": "array", "items": {"type": "string"}, "default": []},
                "remaining_lengths": {"type": "array", "items": {"type": "integer"}},
                "title": {"type": "string", "default": "Battleship Targeting Heatmap"},
            },
        },
    },
]


def _parse_coord(label: str) -> tuple[int, int]:
    cleaned = label.strip().upper()
    if len(cleaned) < 2 or cleaned[0] not in ROW_LABELS or not cleaned[1:].isdigit():
        raise ValueError(f"Invalid coordinate {label!r}. Use A1..J10.")
    r = ROW_LABELS.index(cleaned[0])
    c = int(cleaned[1:]) - 1
    if not (0 <= c < SIZE):
        raise ValueError(f"Column out of range in {label!r}. Use 1..10.")
    return r, c


def _format_coord(r: int, c: int) -> str:
    return f"{ROW_LABELS[r]}{c + 1}"


def _ship_cells(ship: dict[str, Any]) -> tuple[str, int, list[tuple[int, int]]]:
    name = str(ship.get("name") or "ship").strip().lower()
    if "length" not in ship or "start" not in ship or "orientation" not in ship:
        raise ValueError(f"Ship {name!r} requires 'start', 'orientation', and 'length'.")
    length = int(ship["length"])
    if not (1 <= length <= SIZE):
        raise ValueError(f"Ship {name!r} length {length} must be 1..{SIZE}.")
    orient = str(ship["orientation"]).strip().upper()
    if orient not in {"H", "V"}:
        raise ValueError(f"Ship {name!r} orientation must be 'H' or 'V'.")
    sr, sc = _parse_coord(str(ship["start"]))
    dr, dc = (0, 1) if orient == "H" else (1, 0)
    cells = [(sr + k * dr, sc + k * dc) for k in range(length)]
    return name, length, cells


def validate_fleet(
    ships: list[dict[str, Any]],
    allow_touching: bool = True,
    require_standard_fleet: bool = True,
) -> dict[str, Any]:
    """Validate a 10x10 Battleship fleet layout for bounds, overlaps, and adjacency."""
    if not isinstance(ships, list) or not ships:
        raise ValueError("ships must be a non-empty list.")
    issues: list[str] = []
    occupied: dict[tuple[int, int], str] = {}
    parsed: list[dict[str, Any]] = []
    lengths_seen: list[int] = []

    for raw in ships:
        name, length, cells = _ship_cells(raw)
        lengths_seen.append(length)
        in_bounds = all(0 <= r < SIZE and 0 <= c < SIZE for r, c in cells)
        if not in_bounds:
            issues.append(f"Ship '{name}' extends outside 10x10 board.")
        for r, c in cells:
            if not (0 <= r < SIZE and 0 <= c < SIZE):
                continue
            if (r, c) in occupied:
                issues.append(f"Overlap at {_format_coord(r, c)} between '{occupied[(r, c)]}' and '{name}'.")
            else:
                occupied[(r, c)] = name
        parsed.append({"name": name, "length": length, "cells": [_format_coord(r, c) for r, c in cells]})

    if not allow_touching:
        seen_pairs: set[tuple[str, str]] = set()
        for (r, c), owner in occupied.items():
            for dr in (-1, 0, 1):
                for dc in (-1, 0, 1):
                    if dr == 0 and dc == 0:
                        continue
                    nb = (r + dr, c + dc)
                    if nb in occupied and occupied[nb] != owner:
                        pair = tuple(sorted((owner, occupied[nb])))
                        if pair not in seen_pairs:
                            seen_pairs.add(pair)
                            issues.append(f"Adjacent ships not allowed: '{pair[0]}' touches '{pair[1]}'.")

    if require_standard_fleet:
        expected = sorted(ln for _, ln in STANDARD_FLEET)
        if sorted(lengths_seen) != expected:
            issues.append(f"Non-standard fleet lengths {sorted(lengths_seen)}; expected {expected}.")

    return {
        "valid": len(issues) == 0,
        "ship_count": len(parsed),
        "occupied_cells": len(occupied),
        "allow_touching": allow_touching,
        "issues": issues,
        "ships": parsed,
    }


def resolve_shots(ships: list[dict[str, Any]], shots: list[str]) -> dict[str, Any]:
    """Adjudicate a sequence of shots against a valid Battleship fleet."""
    fleet = validate_fleet(ships, allow_touching=True, require_standard_fleet=False)
    if not fleet["valid"]:
        raise ValueError(f"Invalid fleet: {'; '.join(fleet['issues'])}")
    cell_to_ship: dict[tuple[int, int], str] = {}
    ship_remaining: dict[str, set[tuple[int, int]]] = {}
    for s in fleet["ships"]:
        coords = {_parse_coord(c) for c in s["cells"]}
        ship_remaining[s["name"]] = coords
        for coord in coords:
            cell_to_ship[coord] = s["name"]

    fired: set[tuple[int, int]] = set()
    log: list[dict[str, Any]] = []
    hits = 0
    misses = 0
    sunk: list[str] = []
    for raw in shots:
        coord = _parse_coord(raw)
        lbl = _format_coord(*coord)
        if coord in fired:
            log.append({"shot": lbl, "result": "repeat", "ship": None})
            continue
        fired.add(coord)
        if coord in cell_to_ship:
            hits += 1
            owner = cell_to_ship[coord]
            ship_remaining[owner].discard(coord)
            is_sunk = len(ship_remaining[owner]) == 0
            if is_sunk:
                sunk.append(owner)
            log.append({"shot": lbl, "result": "sunk" if is_sunk else "hit", "ship": owner})
        else:
            misses += 1
            log.append({"shot": lbl, "result": "miss", "ship": None})

    total_unique = hits + misses
    all_sunk = all(len(rem) == 0 for rem in ship_remaining.values())
    return {
        "total_shots": len(shots),
        "unique_shots": total_unique,
        "hits": hits,
        "misses": misses,
        "accuracy": round(hits / total_unique, 4) if total_unique else 0.0,
        "sunk_ships": sunk,
        "ships_remaining": sorted(k for k, v in ship_remaining.items() if v),
        "game_over": all_sunk,
        "log": log,
    }


def _compute_matrix(
    hits: list[str],
    misses: list[str],
    sunk_cells: list[str],
    remaining_lengths: list[int] | None,
) -> tuple[list[list[int]], set[tuple[int, int]], set[tuple[int, int]], set[tuple[int, int]], list[int]]:
    hit_set = {_parse_coord(x) for x in hits}
    miss_set = {_parse_coord(x) for x in misses}
    sunk_set = {_parse_coord(x) for x in sunk_cells}
    active_hits = hit_set - sunk_set
    blocked = miss_set | sunk_set
    lengths = remaining_lengths if remaining_lengths else [ln for _, ln in STANDARD_FLEET]
    if any(not (1 <= ln <= SIZE) for ln in lengths):
        raise ValueError("All remaining_lengths must be between 1 and 10.")

    counts = [[0 for _ in range(SIZE)] for _ in range(SIZE)]
    for length in lengths:
        for r in range(SIZE):
            for c in range(SIZE):
                for dr, dc in ((0, 1), (1, 0)):
                    if length == 1 and (dr, dc) == (1, 0):
                        continue
                    er = r + (length - 1) * dr
                    ec = c + (length - 1) * dc
                    if not (0 <= er < SIZE and 0 <= ec < SIZE):
                        continue
                    seg = [(r + k * dr, c + k * dc) for k in range(length)]
                    if any(cell in blocked for cell in seg):
                        continue
                    hit_overlap = sum(1 for cell in seg if cell in active_hits)
                    # Strong target-mode weighting when placement passes through unresolved hits
                    weight = 1 + hit_overlap * 25 if active_hits else 1
                    for rr, cc in seg:
                        if (rr, cc) not in hit_set and (rr, cc) not in blocked:
                            counts[rr][cc] += weight
    return counts, hit_set, miss_set, sunk_set, lengths


def compute_heatmap(
    hits: list[str] | None = None,
    misses: list[str] | None = None,
    sunk_cells: list[str] | None = None,
    remaining_lengths: list[int] | None = None,
    top_k: int = 5,
) -> dict[str, Any]:
    """Compute probability-density targeting heatmap and top recommended coordinates."""
    if not (1 <= top_k <= 20):
        raise ValueError("top_k must be between 1 and 20.")
    counts, hit_set, miss_set, sunk_set, lengths = _compute_matrix(
        hits or [], misses or [], sunk_cells or [], remaining_lengths
    )
    total = sum(sum(row) for row in counts)
    mode = "target" if (hit_set - sunk_set) else "hunt"
    ranked = sorted(
        (
            {
                "coord": _format_coord(r, c),
                "score": counts[r][c],
                "probability": round(counts[r][c] / total, 4) if total else 0.0,
            }
            for r in range(SIZE)
            for c in range(SIZE)
            if counts[r][c] > 0
        ),
        key=lambda x: (-x["score"], x["coord"]),
    )
    return {
        "mode": mode,
        "remaining_lengths": lengths,
        "total_weight": total,
        "best_target": ranked[0]["coord"] if ranked else None,
        "top_targets": ranked[:top_k],
        "matrix": counts,
    }


def _heat_color(ratio: float) -> str:
    if ratio <= 0:
        return "#0f172a"
    if ratio < 0.25:
        return "#1e3a8a"
    if ratio < 0.5:
        return "#0284c7"
    if ratio < 0.75:
        return "#f59e0b"
    return "#ef4444"


def render_heatmap_svg(
    hits: list[str] | None = None,
    misses: list[str] | None = None,
    sunk_cells: list[str] | None = None,
    remaining_lengths: list[int] | None = None,
    title: str = "Battleship Targeting Heatmap",
) -> dict[str, Any]:
    """Render a standalone zero-CDN SVG heatmap of targeting probabilities."""
    counts, hit_set, miss_set, sunk_set, _ = _compute_matrix(
        hits or [], misses or [], sunk_cells or [], remaining_lengths
    )
    max_val = max((max(row) for row in counts), default=0)
    cell = 40
    pad = 34
    w = SIZE * cell + pad * 2
    h = SIZE * cell + pad * 2 + 28
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}">',
        f'<rect width="{w}" height="{h}" fill="#020617" rx="10"/>',
        f'<text x="{w // 2}" y="22" text-anchor="middle" fill="#f8fafc" font-family="sans-serif" font-size="14" font-weight="bold">{html.escape(title)}</text>',
    ]
    for c in range(SIZE):
        cx = pad + c * cell + cell // 2
        parts.append(f'<text x="{cx}" y="38" text-anchor="middle" fill="#94a3b8" font-family="monospace" font-size="11">{c + 1}</text>')
    for r in range(SIZE):
        cy = pad + 14 + r * cell + cell // 2 + 4
        parts.append(f'<text x="18" y="{cy}" text-anchor="middle" fill="#94a3b8" font-family="monospace" font-size="11">{ROW_LABELS[r]}</text>')
        for c in range(SIZE):
            x = pad + c * cell
            y = pad + 14 + r * cell
            coord = (r, c)
            if coord in sunk_set:
                fill = "#7f1d1d"
                label = "S"
            elif coord in hit_set:
                fill = "#dc2626"
                label = "X"
            elif coord in miss_set:
                fill = "#334155"
                label = "o"
            else:
                ratio = (counts[r][c] / max_val) if max_val > 0 else 0.0
                fill = _heat_color(ratio)
                label = ""
            parts.append(f'<rect x="{x + 1}" y="{y + 1}" width="{cell - 2}" height="{cell - 2}" fill="{fill}" rx="3"/>')
            if label:
                parts.append(f'<text x="{x + cell // 2}" y="{y + cell // 2 + 4}" text-anchor="middle" fill="#f8fafc" font-family="monospace" font-size="13" font-weight="bold">{label}</text>')
    parts.append("</svg>")
    return {"max_score": max_val, "svg": "\n".join(parts)}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if name == "validate_fleet":
        return validate_fleet(**args)
    if name == "resolve_shots":
        return resolve_shots(**args)
    if name == "compute_heatmap":
        return compute_heatmap(**args)
    if name == "render_heatmap_svg":
        return render_heatmap_svg(**args)
    raise ValueError(f"Unknown tool: {name}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Battleship Fleet Placement & Heat-Map Lab CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP TOOL_SPEC as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON string of tool arguments")
    parsed = parser.parse_args()
    if parsed.list_tools:
        print(json.dumps(TOOL_SPEC, ensure_ascii=False, indent=2))
        return
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    arguments = json.loads(parsed.args)
    result = handle_tool_call(parsed.tool, arguments)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
