"""Pure-Python Nonogram/Picross clue generator, constraint-propagation line solver, and SVG exporter."""

from __future__ import annotations

import argparse
import html
import json
import sys
from typing import Any

PLUGIN_ID = "superai-nonogram-picross"

UNKNOWN = -1
EMPTY = 0
FILLED = 1

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "generate_nonogram_clues",
        "description": "Extract Nonogram row and column clues from a binary ASCII grid and verify uniqueness.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rows": {"type": "array", "items": {"type": "string"}, "description": "Binary rows using '#'/'1'/'X' for filled and '.'/'0' for empty."},
                "check_unique": {"type": "boolean", "description": "Verify whether clues admit a unique solution (default true)."},
            },
            "required": ["rows"],
        },
    },
    {
        "name": "solve_nonogram",
        "description": "Solve a Nonogram puzzle from row_clues and col_clues using line propagation and backtracking.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "row_clues": {"type": "array", "items": {"type": "array", "items": {"type": "integer"}}},
                "col_clues": {"type": "array", "items": {"type": "array", "items": {"type": "integer"}}},
                "check_unique": {"type": "boolean", "description": "Check uniqueness (default true)."},
            },
            "required": ["row_clues", "col_clues"],
        },
    },
    {
        "name": "validate_nonogram_clues",
        "description": "Validate clue feasibility, filled-sum parity between rows and columns, and line-length bounds.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "row_clues": {"type": "array", "items": {"type": "array", "items": {"type": "integer"}}},
                "col_clues": {"type": "array", "items": {"type": "array", "items": {"type": "integer"}}},
            },
            "required": ["row_clues", "col_clues"],
        },
    },
    {
        "name": "export_nonogram_svg",
        "description": "Render a Nonogram puzzle (blank or solved) with row/column clue headers as standalone zero-CDN SVG.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "row_clues": {"type": "array", "items": {"type": "array", "items": {"type": "integer"}}},
                "col_clues": {"type": "array", "items": {"type": "array", "items": {"type": "integer"}}},
                "solution_rows": {"type": "array", "items": {"type": "string"}, "description": "Optional solved grid rows to display."},
                "cell_size": {"type": "integer", "description": "Cell size in px (default 24)."},
                "title": {"type": "string", "description": "SVG title."},
            },
            "required": ["row_clues", "col_clues"],
        },
    },
]


def _parse_binary_rows(rows: list[str]) -> list[list[int]]:
    if not rows:
        raise ValueError("rows cannot be empty.")
    width = len(rows[0])
    if width == 0 or any(len(r) != width for r in rows):
        raise ValueError("All rows must be non-empty and share the same width.")
    if len(rows) > 20 or width > 20:
        raise ValueError("Nonogram dimensions must be at most 20x20.")
    grid: list[list[int]] = []
    for r in rows:
        parsed_row: list[int] = []
        for ch in r:
            if ch in ("#", "1", "X", "x", "@", "*"):
                parsed_row.append(FILLED)
            elif ch in (".", "0", "_", " "):
                parsed_row.append(EMPTY)
            else:
                raise ValueError(f"Invalid grid character {ch!r}.")
        grid.append(parsed_row)
    return grid


def _line_clues(line: list[int]) -> list[int]:
    runs: list[int] = []
    count = 0
    for val in line:
        if val == FILLED:
            count += 1
        elif count > 0:
            runs.append(count)
            count = 0
    if count > 0:
        runs.append(count)
    return runs if runs else [0]


def _normalize_clues(clues: list[list[int]]) -> list[list[int]]:
    norm: list[list[int]] = []
    for grp in clues:
        if not grp or grp == [0]:
            norm.append([])
        else:
            vals = [int(v) for v in grp]
            if any(v <= 0 for v in vals):
                raise ValueError(f"Clue run lengths must be positive (or [0] for empty): {grp!r}")
            norm.append(vals)
    return norm


def _min_line_length(clue: list[int]) -> int:
    if not clue:
        return 0
    return sum(clue) + len(clue) - 1


def validate_nonogram_clues(row_clues: list[list[int]], col_clues: list[list[int]]) -> dict[str, Any]:
    """Validate Nonogram clue consistency, parity, and capacity bounds."""
    if not row_clues or not col_clues:
        raise ValueError("row_clues and col_clues must be non-empty.")
    issues: list[dict[str, str]] = []
    height = len(row_clues)
    width = len(col_clues)
    norm_r = _normalize_clues(row_clues)
    norm_c = _normalize_clues(col_clues)
    sum_r = sum(sum(g) for g in norm_r)
    sum_c = sum(sum(g) for g in norm_c)
    if sum_r != sum_c:
        issues.append({"severity": "error", "code": "sum_mismatch", "message": f"Row filled sum ({sum_r}) != column filled sum ({sum_c})."})
    for r, g in enumerate(norm_r):
        if _min_line_length(g) > width:
            issues.append({"severity": "error", "code": "row_overflow", "message": f"Row {r + 1} clue {g} needs {_min_line_length(g)} cells > width {width}."})
    for c, g in enumerate(norm_c):
        if _min_line_length(g) > height:
            issues.append({"severity": "error", "code": "col_overflow", "message": f"Col {c + 1} clue {g} needs {_min_line_length(g)} cells > height {height}."})
    return {
        "valid": not issues,
        "height": height,
        "width": width,
        "total_filled_rows": sum_r,
        "total_filled_cols": sum_c,
        "issues": issues,
    }


def _deduce_line(line: list[int], clue: list[int]) -> tuple[list[int] | None, int]:
    """Compute forced cells along a line using exact clue-placement DP intersection."""
    length = len(line)
    if not clue:
        if any(v == FILLED for v in line):
            return None, 0
        updated = [EMPTY] * length
        changes = sum(1 for a, b in zip(line, updated) if a != b)
        return updated, changes

    k = len(clue)
    # Accumulate bitmasks / boolean reachability of cells that can be FILLED or EMPTY.
    can_fill = [False] * length
    can_empty = [False] * length
    # Memoize suffix feasibility: (clue_idx, pos) -> bool
    memo: dict[tuple[int, int], bool] = {}

    def solve_pos(idx: int, pos: int) -> bool:
        key = (idx, pos)
        if key in memo:
            return memo[key]
        if idx == k:
            ok = all(line[p] != FILLED for p in range(pos, length))
            memo[key] = ok
            return ok
        run = clue[idx]
        min_rem = sum(clue[idx + 1 :]) + max(0, k - idx - 1)
        limit = length - run - min_rem
        any_ok = False
        for start in range(pos, limit + 1):
            # Preceding gap must be emptyable.
            if any(line[p] == FILLED for p in range(pos, start)):
                break
            # Run cells must be fillable.
            if any(line[p] == EMPTY for p in range(start, start + run)):
                continue
            end_pos = start + run
            if end_pos < length and line[end_pos] == FILLED:
                continue
            next_pos = end_pos + 1 if end_pos < length else end_pos
            if solve_pos(idx + 1, next_pos):
                any_ok = True
                for p in range(pos, start):
                    can_empty[p] = True
                for p in range(start, end_pos):
                    can_fill[p] = True
                if end_pos < length:
                    can_empty[end_pos] = True
                if idx == k - 1:
                    for p in range(next_pos, length):
                        can_empty[p] = True
        memo[key] = any_ok
        return any_ok

    if not solve_pos(0, 0):
        return None, 0

    out = list(line)
    changes = 0
    for i in range(length):
        if out[i] == UNKNOWN:
            if can_fill[i] and not can_empty[i]:
                out[i] = FILLED
                changes += 1
            elif can_empty[i] and not can_fill[i]:
                out[i] = EMPTY
                changes += 1
    return out, changes


def _propagate(
    grid: list[list[int]],
    norm_r: list[list[int]],
    norm_c: list[list[int]],
) -> tuple[bool, int]:
    h = len(norm_r)
    w = len(norm_c)
    total_changes = 0
    changed = True
    while changed:
        changed = False
        for r in range(h):
            deduced, delta = _deduce_line(grid[r], norm_r[r])
            if deduced is None:
                return False, total_changes
            if delta:
                grid[r] = deduced
                total_changes += delta
                changed = True
        for c in range(w):
            col = [grid[r][c] for r in range(h)]
            deduced, delta = _deduce_line(col, norm_c[c])
            if deduced is None:
                return False, total_changes
            if delta:
                for r in range(h):
                    grid[r][c] = deduced[r]
                total_changes += delta
                changed = True
    return True, total_changes


def _grid_to_ascii(grid: list[list[int]]) -> list[str]:
    return ["".join("#" if v == FILLED else ("." if v == EMPTY else "?") for v in row) for row in grid]


def solve_nonogram(
    row_clues: list[list[int]],
    col_clues: list[list[int]],
    check_unique: bool = True,
) -> dict[str, Any]:
    """Solve a Nonogram puzzle via constraint propagation and bounded backtracking."""
    validation = validate_nonogram_clues(row_clues, col_clues)
    if not validation["valid"]:
        return {
            "solvable": False,
            "unique": False,
            "validation": validation,
            "error": "Clue validation failed.",
        }
    norm_r = _normalize_clues(row_clues)
    norm_c = _normalize_clues(col_clues)
    h, w = len(norm_r), len(norm_c)
    limit = 2 if check_unique else 1
    solutions: list[list[list[int]]] = []
    initial = [[UNKNOWN for _ in range(w)] for _ in range(h)]
    ok, logic_cells = _propagate(initial, norm_r, norm_c)
    if not ok:
        return {"solvable": False, "unique": False, "validation": validation, "logic_deduced_cells": logic_cells}
    solved_by_logic = all(cell != UNKNOWN for row in initial for cell in row)
    backtracks = 0

    def search(board: list[list[int]]) -> None:
        nonlocal backtracks
        if len(solutions) >= limit:
            return
        target: tuple[int, int] | None = None
        for r in range(h):
            for c in range(w):
                if board[r][c] == UNKNOWN:
                    target = (r, c)
                    break
            if target is not None:
                break
        if target is None:
            solutions.append([row[:] for row in board])
            return
        tr, tc = target
        for guess in (FILLED, EMPTY):
            nxt = [row[:] for row in board]
            nxt[tr][tc] = guess
            feasible, _ = _propagate(nxt, norm_r, norm_c)
            if feasible:
                search(nxt)
            else:
                backtracks += 1
            if len(solutions) >= limit:
                return

    search(initial)
    if not solutions:
        return {"solvable": False, "unique": False, "logic_deduced_cells": logic_cells, "backtracks": backtracks}
    sol_ascii = _grid_to_ascii(solutions[0])
    return {
        "solvable": True,
        "unique": (len(solutions) == 1) if check_unique else None,
        "solutions_found": len(solutions),
        "solved_by_logic_only": solved_by_logic,
        "logic_deduced_cells": logic_cells,
        "backtracks": backtracks,
        "height": h,
        "width": w,
        "solution_rows": sol_ascii,
        "ascii_solution": "\n".join(sol_ascii),
    }


def generate_nonogram_clues(rows: list[str], check_unique: bool = True) -> dict[str, Any]:
    """Generate row/column clues from a binary grid and verify uniqueness."""
    grid = _parse_binary_rows(rows)
    h, w = len(grid), len(grid[0])
    row_clues = [_line_clues(r) for r in grid]
    col_clues = [_line_clues([grid[r][c] for r in range(h)]) for c in range(w)]
    solve_res = solve_nonogram(row_clues, col_clues, check_unique=check_unique)
    return {
        "height": h,
        "width": w,
        "row_clues": row_clues,
        "col_clues": col_clues,
        "solvable": solve_res["solvable"],
        "unique": solve_res.get("unique"),
        "solved_by_logic_only": solve_res.get("solved_by_logic_only"),
        "filled_cells": sum(1 for row in grid for v in row if v == FILLED),
        "source_rows": _grid_to_ascii(grid),
    }


def export_nonogram_svg(
    row_clues: list[list[int]],
    col_clues: list[list[int]],
    solution_rows: list[str] | None = None,
    cell_size: int = 24,
    title: str = "Nonogram Puzzle",
) -> dict[str, Any]:
    """Render a Nonogram puzzle or solution with clue margins as zero-CDN SVG."""
    h, w = len(row_clues), len(col_clues)
    max_r = max((len(g) for g in row_clues), default=1)
    max_c = max((len(g) for g in col_clues), default=1)
    pad_left = max_r * cell_size + 12
    pad_top = max_c * cell_size + 12
    svg_w = pad_left + w * cell_size + 8
    svg_h = pad_top + h * cell_size + 8
    parts = [f'<rect width="{svg_w}" height="{svg_h}" fill="#ffffff"/>']
    font_sz = max(9, int(cell_size * 0.52))

    for r, grp in enumerate(row_clues):
        for i, val in enumerate(reversed(grp)):
            x = pad_left - (i + 0.5) * cell_size - 4
            y = pad_top + (r + 0.68) * cell_size
            parts.append(f'<text x="{x:.1f}" y="{y:.1f}" font-family="sans-serif" font-size="{font_sz}" text-anchor="middle" fill="#1e293b">{val}</text>')
    for c, grp in enumerate(col_clues):
        for i, val in enumerate(reversed(grp)):
            x = pad_left + (c + 0.5) * cell_size
            y = pad_top - (i + 0.35) * cell_size - 4
            parts.append(f'<text x="{x:.1f}" y="{y:.1f}" font-family="sans-serif" font-size="{font_sz}" text-anchor="middle" fill="#1e293b">{val}</text>')

    for r in range(h):
        for c in range(w):
            is_filled = bool(solution_rows and r < len(solution_rows) and c < len(solution_rows[r]) and solution_rows[r][c] in ("#", "1", "X"))
            fill = "#0f172a" if is_filled else "#f8fafc"
            x = pad_left + c * cell_size
            y = pad_top + r * cell_size
            parts.append(f'<rect x="{x}" y="{y}" width="{cell_size}" height="{cell_size}" fill="{fill}" stroke="#94a3b8" stroke-width="1"/>')

    for r in range(0, h + 1, 5):
        y = pad_top + min(r, h) * cell_size
        parts.append(f'<line x1="{pad_left}" y1="{y}" x2="{pad_left + w * cell_size}" y2="{y}" stroke="#0f172a" stroke-width="2"/>')
    for c in range(0, w + 1, 5):
        x = pad_left + min(c, w) * cell_size
        parts.append(f'<line x1="{x}" y1="{pad_top}" x2="{x}" y2="{pad_top + h * cell_size}" stroke="#0f172a" stroke-width="2"/>')

    label = html.escape(title, quote=True)
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{svg_w}" height="{svg_h}" '
        f'viewBox="0 0 {svg_w} {svg_h}" role="img" aria-label="{label}">'
        + "".join(parts)
        + "</svg>"
    )
    return {"title": title, "width_px": svg_w, "height_px": svg_h, "zero_cdn": True, "svg": svg}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the corresponding Nonogram function."""
    args = arguments or {}
    if name == "generate_nonogram_clues":
        return generate_nonogram_clues(rows=list(args["rows"]), check_unique=bool(args.get("check_unique", True)))
    if name == "solve_nonogram":
        return solve_nonogram(
            row_clues=list(args["row_clues"]),
            col_clues=list(args["col_clues"]),
            check_unique=bool(args.get("check_unique", True)),
        )
    if name == "validate_nonogram_clues":
        return validate_nonogram_clues(row_clues=list(args["row_clues"]), col_clues=list(args["col_clues"]))
    if name == "export_nonogram_svg":
        return export_nonogram_svg(
            row_clues=list(args["row_clues"]),
            col_clues=list(args["col_clues"]),
            solution_rows=args.get("solution_rows"),
            cell_size=int(args.get("cell_size", 24)),
            title=str(args.get("title", "Nonogram Puzzle")),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Nonogram / Picross Generator & Line Solver CLI")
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
