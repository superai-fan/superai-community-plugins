"""Pure-Python Minesweeper board generator, subset-constraint logic solver, and zero-CDN SVG exporter."""

from __future__ import annotations

import argparse
import html
import json
import random
import sys
from collections import deque
from typing import Any

PLUGIN_ID = "superai-minesweep-logic"

DIRS_8 = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]
NUMBER_COLORS = {
    1: "#2563eb", 2: "#16a34a", 3: "#dc2626", 4: "#4338ca",
    5: "#991b1b", 6: "#0891b2", 7: "#111827", 8: "#4b5563",
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "generate_minesweeper_board",
        "description": "Generate a deterministic Minesweeper board with a safe opening zone and optional no-guess check.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "width": {"type": "integer", "description": "Board width (4..20, default 8)."},
                "height": {"type": "integer", "description": "Board height (4..20, default 8)."},
                "mines": {"type": "integer", "description": "Mine count (default 10)."},
                "start": {"type": "array", "items": {"type": "integer"}, "description": "Safe first-click [row, col]."},
                "seed": {"type": "integer", "description": "Base random seed (default 42)."},
                "require_solvable": {"type": "boolean", "description": "Search nearby seeds for a no-guess solvable board."},
                "max_attempts": {"type": "integer", "description": "Maximum seed attempts when require_solvable=true (default 50)."},
            },
        },
    },
    {
        "name": "deduce_minesweeper_moves",
        "description": "Deduce guaranteed safe cells and mines from a visible Minesweeper state using subset constraints.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rows": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Visible rows: '?' or '#' hidden, 'F' flagged mine, '.' or '0' blank, '1'..'8' clue.",
                },
            },
            "required": ["rows"],
        },
    },
    {
        "name": "solve_minesweeper_logic",
        "description": "Simulate full no-guess logical solving of a mine layout starting from a safe coordinate.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "mine_rows": {"type": "array", "items": {"type": "string"}, "description": "Full mine grid ('*' or 'M' is mine)."},
                "start": {"type": "array", "items": {"type": "integer"}, "description": "Safe starting [row, col]."},
            },
            "required": ["mine_rows", "start"],
        },
    },
    {
        "name": "export_minesweeper_svg",
        "description": "Render a visible or revealed Minesweeper board as standalone zero-CDN SVG.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rows": {"type": "array", "items": {"type": "string"}, "description": "Board rows to render."},
                "cell_size": {"type": "integer", "description": "Cell size in px (default 28)."},
                "title": {"type": "string", "description": "Accessible SVG title."},
            },
            "required": ["rows"],
        },
    },
]


def _neighbors(r: int, c: int, h: int, w: int) -> list[tuple[int, int]]:
    out: list[tuple[int, int]] = []
    for dr, dc in DIRS_8:
        nr, nc = r + dr, c + dc
        if 0 <= nr < h and 0 <= nc < w:
            out.append((nr, nc))
    return out


def _compute_numbers(mines: set[tuple[int, int]], h: int, w: int) -> list[list[int]]:
    nums = [[0 for _ in range(w)] for _ in range(h)]
    for r in range(h):
        for c in range(w):
            if (r, c) in mines:
                nums[r][c] = -1
            else:
                nums[r][c] = sum(1 for nb in _neighbors(r, c, h, w) if nb in mines)
    return nums


def _flood_reveal(visible: list[list[str]], nums: list[list[int]], start: tuple[int, int]) -> None:
    h, w = len(nums), len(nums[0])
    queue: deque[tuple[int, int]] = deque([start])
    while queue:
        r, c = queue.popleft()
        if visible[r][c] != "?":
            continue
        val = nums[r][c]
        visible[r][c] = "." if val == 0 else str(val)
        if val == 0:
            for nr, nc in _neighbors(r, c, h, w):
                if visible[nr][nc] == "?":
                    queue.append((nr, nc))


def deduce_minesweeper_moves(rows: list[str]) -> dict[str, Any]:
    """Deduce guaranteed safe cells and guaranteed mines using single-cell and subset-difference rules."""
    if not rows:
        raise ValueError("rows cannot be empty.")
    h = len(rows)
    w = len(rows[0])
    if w == 0 or any(len(r) != w for r in rows):
        raise ValueError("All rows must be non-empty and equal length.")

    safe_cells: set[tuple[int, int]] = set()
    mine_cells: set[tuple[int, int]] = set()
    constraints: list[tuple[frozenset[tuple[int, int]], int]] = []
    explanations: list[str] = []

    for r in range(h):
        for c in range(w):
            ch = rows[r][c]
            if ch not in "12345678":
                continue
            clue = int(ch)
            nbs = _neighbors(r, c, h, w)
            flagged = sum(1 for nr, nc in nbs if rows[nr][nc] == "F")
            unknowns = frozenset((nr, nc) for nr, nc in nbs if rows[nr][nc] in ("?", "#"))
            needed = clue - flagged
            if needed < 0 or needed > len(unknowns):
                raise ValueError(f"Contradictory clue '{ch}' at ({r}, {c}).")
            if not unknowns:
                continue
            if needed == 0:
                new_safe = unknowns - safe_cells
                if new_safe:
                    safe_cells.update(new_safe)
                    explanations.append(f"Clue ({r},{c})={clue} already satisfied -> safe: {sorted(new_safe)}")
            elif needed == len(unknowns):
                new_mines = unknowns - mine_cells
                if new_mines:
                    mine_cells.update(new_mines)
                    explanations.append(f"Clue ({r},{c})={clue} forces all unknowns as mines: {sorted(new_mines)}")
            else:
                constraints.append((unknowns, needed))

    # Pairwise subset constraint elimination: if A subset B, then B\A has count(B)-count(A).
    dedup = list(set(constraints))
    for i in range(len(dedup)):
        set_a, cnt_a = dedup[i]
        for j in range(len(dedup)):
            if i == j:
                continue
            set_b, cnt_b = dedup[j]
            if set_a < set_b:
                diff = set_b - set_a
                rem = cnt_b - cnt_a
                if rem == 0:
                    new_safe = diff - safe_cells
                    if new_safe:
                        safe_cells.update(new_safe)
                        explanations.append(f"Subset rule -> safe: {sorted(new_safe)}")
                elif rem == len(diff):
                    new_mines = diff - mine_cells
                    if new_mines:
                        mine_cells.update(new_mines)
                        explanations.append(f"Subset rule -> mines: {sorted(new_mines)}")

    return {
        "safe_moves": [list(cell) for cell in sorted(safe_cells)],
        "mine_flags": [list(cell) for cell in sorted(mine_cells)],
        "has_logical_move": bool(safe_cells or mine_cells),
        "explanations": explanations,
    }


def solve_minesweeper_logic(
    mine_rows: list[str],
    start: list[int] | tuple[int, int],
) -> dict[str, Any]:
    """Simulate full no-guess logical solving of a Minesweeper layout."""
    if not mine_rows:
        raise ValueError("mine_rows cannot be empty.")
    h = len(mine_rows)
    w = len(mine_rows[0])
    if w == 0 or any(len(r) != w for r in mine_rows):
        raise ValueError("All mine_rows must be equal length.")
    mines = {(r, c) for r in range(h) for c in range(w) if mine_rows[r][c] in ("*", "M", "X")}
    sr, sc = int(start[0]), int(start[1])
    if not (0 <= sr < h and 0 <= sc < w):
        raise ValueError("start coordinate out of bounds.")
    if (sr, sc) in mines:
        raise ValueError("start coordinate contains a mine.")

    nums = _compute_numbers(mines, h, w)
    visible = [["?" for _ in range(w)] for _ in range(h)]
    _flood_reveal(visible, nums, (sr, sc))
    rounds = 0
    safe_revealed = 0
    mines_flagged = 0

    while True:
        vis_rows = ["".join(r) for r in visible]
        ded = deduce_minesweeper_moves(vis_rows)
        if not ded["has_logical_move"]:
            break
        rounds += 1
        for mr, mc in ded["mine_flags"]:
            if visible[mr][mc] == "?":
                visible[mr][mc] = "F"
                mines_flagged += 1
        for rr, rc in ded["safe_moves"]:
            if visible[rr][rc] == "?":
                _flood_reveal(visible, nums, (rr, rc))
                safe_revealed += 1

    remaining_unknown = sum(1 for r in range(h) for c in range(w) if visible[r][c] == "?")
    remaining_safe = sum(1 for r in range(h) for c in range(w) if visible[r][c] == "?" and (r, c) not in mines)
    solved = remaining_safe == 0
    return {
        "solvable_no_guess": solved,
        "rounds": rounds,
        "safe_moves_made": safe_revealed,
        "mines_flagged": mines_flagged,
        "remaining_unknown_cells": remaining_unknown,
        "remaining_unrevealed_safe": remaining_safe,
        "final_visible_rows": ["".join(r) for r in visible],
        "ascii_final": "\n".join("".join(r) for r in visible),
    }


def _build_board(w: int, h: int, mine_count: int, start: tuple[int, int], seed: int) -> tuple[list[str], list[str], dict[str, Any]]:
    safe_zone = {start} | set(_neighbors(start[0], start[1], h, w))
    pool = [(r, c) for r in range(h) for c in range(w) if (r, c) not in safe_zone]
    if mine_count > len(pool):
        raise ValueError(f"Too many mines ({mine_count}) for safe-start pool ({len(pool)}).")
    rng = random.Random(seed)
    mines = set(rng.sample(pool, k=mine_count))
    nums = _compute_numbers(mines, h, w)
    mine_rows = ["".join("*" if (r, c) in mines else ("." if nums[r][c] == 0 else str(nums[r][c])) for c in range(w)) for r in range(h)]
    visible = [["?" for _ in range(w)] for _ in range(h)]
    _flood_reveal(visible, nums, start)
    opening_rows = ["".join(r) for r in visible]
    solve_info = solve_minesweeper_logic(mine_rows, start)
    return mine_rows, opening_rows, solve_info


def generate_minesweeper_board(
    width: int = 8,
    height: int = 8,
    mines: int = 10,
    start: list[int] | None = None,
    seed: int = 42,
    require_solvable: bool = False,
    max_attempts: int = 50,
) -> dict[str, Any]:
    """Generate a seeded Minesweeper board with optional no-guess solvability search."""
    if not (4 <= width <= 20 and 4 <= height <= 20):
        raise ValueError("width and height must be between 4 and 20.")
    if mines < 1 or mines >= width * height - 4:
        raise ValueError("mines count is out of valid range.")
    sr, sc = (int(start[0]), int(start[1])) if start else (height // 2, width // 2)
    if not (0 <= sr < height and 0 <= sc < width):
        raise ValueError("start coordinate is out of bounds.")

    chosen_seed = seed
    attempts = max(1, max_attempts) if require_solvable else 1
    mine_rows: list[str] = []
    opening_rows: list[str] = []
    solve_info: dict[str, Any] = {}
    for offset in range(attempts):
        cand_seed = seed + offset
        mine_rows, opening_rows, solve_info = _build_board(width, height, mines, (sr, sc), cand_seed)
        chosen_seed = cand_seed
        if not require_solvable or solve_info["solvable_no_guess"]:
            break

    return {
        "width": width,
        "height": height,
        "mines": mines,
        "start": [sr, sc],
        "seed_used": chosen_seed,
        "solvable_no_guess": solve_info["solvable_no_guess"],
        "logic_rounds": solve_info["rounds"],
        "mine_rows": mine_rows,
        "opening_rows": opening_rows,
        "ascii_opening": "\n".join(opening_rows),
        "ascii_revealed": "\n".join(mine_rows),
    }


def export_minesweeper_svg(
    rows: list[str],
    cell_size: int = 28,
    title: str = "Minesweeper Board",
) -> dict[str, Any]:
    """Render a visible or revealed Minesweeper board as standalone zero-CDN SVG."""
    if not rows:
        raise ValueError("rows cannot be empty.")
    h, w = len(rows), len(rows[0])
    svg_w, svg_h = w * cell_size, h * cell_size
    parts = [f'<rect width="{svg_w}" height="{svg_h}" fill="#cbd5e1"/>']
    font_sz = max(10, int(cell_size * 0.56))
    for r in range(h):
        for c in range(w):
            ch = rows[r][c]
            x, y = c * cell_size, r * cell_size
            if ch in ("?", "#"):
                fill = "#94a3b8"
            elif ch == "F":
                fill = "#fef08a"
            elif ch in ("*", "M"):
                fill = "#fecaca"
            else:
                fill = "#f8fafc"
            parts.append(
                f'<rect x="{x + 1}" y="{y + 1}" width="{cell_size - 2}" height="{cell_size - 2}" rx="3" fill="{fill}"/>'
            )
            tx, ty = x + cell_size / 2.0, y + cell_size * 0.70
            if ch in "12345678":
                col = NUMBER_COLORS[int(ch)]
                parts.append(f'<text x="{tx:.1f}" y="{ty:.1f}" font-family="sans-serif" font-size="{font_sz}" font-weight="700" text-anchor="middle" fill="{col}">{ch}</text>')
            elif ch == "F":
                parts.append(f'<text x="{tx:.1f}" y="{ty:.1f}" font-family="sans-serif" font-size="{font_sz}" font-weight="700" text-anchor="middle" fill="#b45309">F</text>')
            elif ch in ("*", "M"):
                parts.append(f'<circle cx="{tx:.1f}" cy="{y + cell_size / 2.0:.1f}" r="{cell_size * 0.25:.1f}" fill="#111827"/>')
    label = html.escape(title, quote=True)
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{svg_w}" height="{svg_h}" '
        f'viewBox="0 0 {svg_w} {svg_h}" role="img" aria-label="{label}">'
        + "".join(parts)
        + "</svg>"
    )
    return {"title": title, "width_px": svg_w, "height_px": svg_h, "zero_cdn": True, "svg": svg}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the corresponding Minesweeper function."""
    args = arguments or {}
    if name == "generate_minesweeper_board":
        return generate_minesweeper_board(
            width=int(args.get("width", 8)),
            height=int(args.get("height", 8)),
            mines=int(args.get("mines", 10)),
            start=args.get("start"),
            seed=int(args.get("seed", 42)),
            require_solvable=bool(args.get("require_solvable", False)),
            max_attempts=int(args.get("max_attempts", 50)),
        )
    if name == "deduce_minesweeper_moves":
        return deduce_minesweeper_moves(rows=list(args["rows"]))
    if name == "solve_minesweeper_logic":
        return solve_minesweeper_logic(mine_rows=list(args["mine_rows"]), start=list(args["start"]))
    if name == "export_minesweeper_svg":
        return export_minesweeper_svg(
            rows=list(args["rows"]),
            cell_size=int(args.get("cell_size", 28)),
            title=str(args.get("title", "Minesweeper Board")),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Solvable Minesweeper Board & Logic Solver CLI")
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
