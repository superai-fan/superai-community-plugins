"""Pure-Python 9x9 Sudoku solver, uniqueness verifier, difficulty grader, generator, and hint lab."""

from __future__ import annotations

import argparse
import json
import random
import sys
from itertools import combinations
from typing import Any

PLUGIN_ID = "superai-puzzle-sudoku-lab"

ALL_DIGITS = set(range(1, 10))
TARGET_CLUES = {
    "easy": 38,
    "medium": 32,
    "hard": 27,
    "expert": 23,
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "solve_sudoku",
        "description": "Solve a 9x9 Sudoku puzzle, verify solution uniqueness, and return formatted board output.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "puzzle": {
                    "type": "string",
                    "description": "81-character Sudoku string (0 or . for empty cells) or multi-line grid.",
                },
                "check_unique": {"type": "boolean", "description": "Check whether the solution is unique (default true)."},
            },
            "required": ["puzzle"],
        },
    },
    {
        "name": "grade_sudoku_difficulty",
        "description": "Grade a Sudoku puzzle using naked singles, hidden singles, naked pairs, and backtracking depth.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "puzzle": {"type": "string", "description": "81-character Sudoku string or multi-line grid."},
            },
            "required": ["puzzle"],
        },
    },
    {
        "name": "get_sudoku_hints",
        "description": "Generate step-by-step human-readable Sudoku hints (naked single, hidden single, naked pair).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "puzzle": {"type": "string", "description": "81-character Sudoku string or multi-line grid."},
                "max_steps": {"type": "integer", "description": "Maximum number of hint steps to emit (default 5)."},
            },
            "required": ["puzzle"],
        },
    },
    {
        "name": "generate_sudoku_puzzle",
        "description": "Generate a deterministic unique-solution 9x9 Sudoku puzzle for a chosen difficulty and seed.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "difficulty": {
                    "type": "string",
                    "enum": ["easy", "medium", "hard", "expert"],
                    "description": "Target difficulty tier (default medium).",
                },
                "seed": {"type": "integer", "description": "Optional integer seed for reproducible puzzle generation."},
                "symmetry": {"type": "boolean", "description": "Remove clues in 180-degree rotational pairs (default true)."},
            },
        },
    },
]


def _units() -> list[tuple[str, list[tuple[int, int]]]]:
    units: list[tuple[str, list[tuple[int, int]]]] = []
    for r in range(9):
        units.append((f"row {r + 1}", [(r, c) for c in range(9)]))
    for c in range(9):
        units.append((f"col {c + 1}", [(r, c) for r in range(9)]))
    for br in range(0, 9, 3):
        for bc in range(0, 9, 3):
            box_idx = (br // 3) * 3 + (bc // 3) + 1
            units.append((f"box {box_idx}", [(br + dr, bc + dc) for dr in range(3) for dc in range(3)]))
    return units


UNITS = _units()


def _peers(r: int, c: int) -> set[tuple[int, int]]:
    out: set[tuple[int, int]] = set()
    for i in range(9):
        if i != c:
            out.add((r, i))
        if i != r:
            out.add((i, c))
    br, bc = (r // 3) * 3, (c // 3) * 3
    for dr in range(3):
        for dc in range(3):
            cell = (br + dr, bc + dc)
            if cell != (r, c):
                out.add(cell)
    return out


PEERS = {(r, c): _peers(r, c) for r in range(9) for c in range(9)}


def parse_sudoku(puzzle: str | list[list[int]]) -> list[list[int]]:
    """Parse an 81-char string, multi-line text, or 9x9 int matrix into a grid."""
    if isinstance(puzzle, list):
        if len(puzzle) != 9 or any(len(row) != 9 for row in puzzle):
            raise ValueError("Grid list must be 9x9.")
        grid = [[int(val) for val in row] for row in puzzle]
    else:
        tokens = [ch for ch in str(puzzle) if ch in "0123456789._"]
        if len(tokens) != 81:
            raise ValueError(f"Sudoku must contain exactly 81 cells (0/. for blank), got {len(tokens)}.")
        digits = [0 if ch in "0._" else int(ch) for ch in tokens]
        grid = [digits[i * 9 : (i + 1) * 9] for i in range(9)]
    for r in range(9):
        for c in range(9):
            val = grid[r][c]
            if not (0 <= val <= 9):
                raise ValueError(f"Invalid Sudoku digit {val} at row {r + 1}, col {c + 1}.")
    return grid


def find_conflicts(grid: list[list[int]]) -> list[dict[str, Any]]:
    """Return any duplicate non-zero digits in rows, columns, or 3x3 boxes."""
    conflicts: list[dict[str, Any]] = []
    for unit_name, cells in UNITS:
        seen: dict[int, list[tuple[int, int]]] = {}
        for r, c in cells:
            val = grid[r][c]
            if val != 0:
                seen.setdefault(val, []).append((r + 1, c + 1))
        for val, positions in sorted(seen.items()):
            if len(positions) > 1:
                conflicts.append({"unit": unit_name, "digit": val, "cells": [list(p) for p in positions]})
    return conflicts


def grid_to_string(grid: list[list[int]]) -> str:
    return "".join(str(grid[r][c]) for r in range(9) for c in range(9))


def render_sudoku(grid: list[list[int]]) -> str:
    lines: list[str] = ["+-------+-------+-------+"]
    for r in range(9):
        row_cells = ["." if grid[r][c] == 0 else str(grid[r][c]) for c in range(9)]
        line = "| " + " ".join(row_cells[0:3]) + " | " + " ".join(row_cells[3:6]) + " | " + " ".join(row_cells[6:9]) + " |"
        lines.append(line)
        if r in (2, 5, 8):
            lines.append("+-------+-------+-------+")
    return "\n".join(lines)


def _clone_grid(grid: list[list[int]]) -> list[list[int]]:
    return [row[:] for row in grid]


def _build_candidates(grid: list[list[int]]) -> dict[tuple[int, int], set[int]]:
    cands: dict[tuple[int, int], set[int]] = {}
    for r in range(9):
        for c in range(9):
            if grid[r][c] == 0:
                used = {grid[pr][pc] for pr, pc in PEERS[(r, c)] if grid[pr][pc] != 0}
                cands[(r, c)] = set(ALL_DIGITS - used)
    return cands


def _apply_naked_singles(grid: list[list[int]], cands: dict[tuple[int, int], set[int]]) -> list[dict[str, Any]]:
    steps: list[dict[str, Any]] = []
    singles = [(cell, next(iter(vals))) for cell, vals in sorted(cands.items()) if len(vals) == 1]
    for (r, c), val in singles:
        if grid[r][c] != 0:
            continue
        grid[r][c] = val
        cands.pop((r, c), None)
        for peer in PEERS[(r, c)]:
            if peer in cands:
                cands[peer].discard(val)
        steps.append(
            {
                "technique": "naked_single",
                "row": r + 1,
                "col": c + 1,
                "digit": val,
                "reason": f"Cell (r{r + 1}c{c + 1}) has only one legal candidate: {val}.",
            }
        )
    return steps


def _apply_hidden_singles(grid: list[list[int]], cands: dict[tuple[int, int], set[int]]) -> list[dict[str, Any]]:
    steps: list[dict[str, Any]] = []
    for unit_name, cells in UNITS:
        for digit in range(1, 10):
            if any(grid[r][c] == digit for r, c in cells):
                continue
            holders = [(r, c) for r, c in cells if (r, c) in cands and digit in cands[(r, c)]]
            if len(holders) == 1:
                r, c = holders[0]
                if grid[r][c] != 0:
                    continue
                grid[r][c] = digit
                cands.pop((r, c), None)
                for peer in PEERS[(r, c)]:
                    if peer in cands:
                        cands[peer].discard(digit)
                steps.append(
                    {
                        "technique": "hidden_single",
                        "row": r + 1,
                        "col": c + 1,
                        "digit": digit,
                        "unit": unit_name,
                        "reason": f"In {unit_name}, digit {digit} can only go in (r{r + 1}c{c + 1}).",
                    }
                )
    return steps


def _apply_naked_pairs(cands: dict[tuple[int, int], set[int]]) -> list[dict[str, Any]]:
    steps: list[dict[str, Any]] = []
    for unit_name, cells in UNITS:
        pair_cells = [cell for cell in cells if cell in cands and len(cands[cell]) == 2]
        for c1, c2 in combinations(pair_cells, 2):
            if cands[c1] != cands[c2]:
                continue
            pair_vals = sorted(cands[c1])
            eliminated: list[dict[str, Any]] = []
            for other in cells:
                if other in (c1, c2) or other not in cands:
                    continue
                removed = sorted(cands[other] & cands[c1])
                if removed:
                    cands[other].difference_update(pair_vals)
                    eliminated.append({"row": other[0] + 1, "col": other[1] + 1, "removed": removed})
            if eliminated:
                steps.append(
                    {
                        "technique": "naked_pair",
                        "unit": unit_name,
                        "pair_digits": pair_vals,
                        "pair_cells": [[c1[0] + 1, c1[1] + 1], [c2[0] + 1, c2[1] + 1]],
                        "eliminated": eliminated,
                        "reason": f"Naked pair {pair_vals} in {unit_name} locks those digits to (r{c1[0] + 1}c{c1[1] + 1}) and (r{c2[0] + 1}c{c2[1] + 1}).",
                    }
                )
    return steps


def _solve_all(
    grid: list[list[int]],
    limit: int = 2,
    rng: random.Random | None = None,
) -> tuple[list[list[list[int]]], int]:
    solutions: list[list[list[int]]] = []
    backtracks = 0

    def search(board: list[list[int]]) -> None:
        nonlocal backtracks
        if len(solutions) >= limit:
            return
        best_cell: tuple[int, int] | None = None
        best_cands: list[int] = []
        for r in range(9):
            for c in range(9):
                if board[r][c] == 0:
                    used = {board[pr][pc] for pr, pc in PEERS[(r, c)] if board[pr][pc] != 0}
                    avail = list(ALL_DIGITS - used)
                    if not avail:
                        return
                    if best_cell is None or len(avail) < len(best_cands):
                        best_cell = (r, c)
                        best_cands = avail
                        if len(best_cands) == 1:
                            break
            if best_cell is not None and len(best_cands) == 1:
                break
        if best_cell is None:
            solutions.append(_clone_grid(board))
            return
        if rng is not None:
            rng.shuffle(best_cands)
        r, c = best_cell
        for digit in best_cands:
            board[r][c] = digit
            search(board)
            board[r][c] = 0
            if len(solutions) >= limit:
                return
            backtracks += 1

    search(_clone_grid(grid))
    return solutions, backtracks


def _run_logic_solver(grid: list[list[int]]) -> tuple[list[list[int]], list[dict[str, Any]], dict[str, int]]:
    board = _clone_grid(grid)
    cands = _build_candidates(board)
    steps: list[dict[str, Any]] = []
    counts = {"naked_single": 0, "hidden_single": 0, "naked_pair": 0}
    while True:
        if any(len(vals) == 0 for vals in cands.values()):
            break
        ns = _apply_naked_singles(board, cands)
        if ns:
            counts["naked_single"] += len(ns)
            steps.extend(ns)
            continue
        hs = _apply_hidden_singles(board, cands)
        if hs:
            counts["hidden_single"] += len(hs)
            steps.extend(hs)
            continue
        np_steps = _apply_naked_pairs(cands)
        if np_steps:
            counts["naked_pair"] += len(np_steps)
            steps.extend(np_steps)
            continue
        break
    return board, steps, counts


def solve_sudoku(puzzle: str | list[list[int]], check_unique: bool = True) -> dict[str, Any]:
    """Solve a 9x9 Sudoku puzzle and optionally verify uniqueness."""
    grid = parse_sudoku(puzzle)
    conflicts = find_conflicts(grid)
    if conflicts:
        return {
            "solvable": False,
            "unique": False,
            "conflicts": conflicts,
            "error": "Initial Sudoku grid contains conflicting digits.",
        }
    limit = 2 if check_unique else 1
    solutions, backtracks = _solve_all(grid, limit=limit)
    if not solutions:
        return {
            "solvable": False,
            "unique": False,
            "conflicts": [],
            "backtracks": backtracks,
            "error": "Puzzle has no valid solution.",
        }
    solved = solutions[0]
    clues = sum(1 for r in range(9) for c in range(9) if grid[r][c] != 0)
    return {
        "solvable": True,
        "unique": (len(solutions) == 1) if check_unique else None,
        "solutions_found": len(solutions),
        "clues": clues,
        "backtracks": backtracks,
        "puzzle_string": grid_to_string(grid),
        "solution_string": grid_to_string(solved),
        "solution_grid": solved,
        "board": render_sudoku(solved),
    }


def grade_sudoku_difficulty(puzzle: str | list[list[int]]) -> dict[str, Any]:
    """Grade puzzle difficulty by combining human logic technique counts and search depth."""
    grid = parse_sudoku(puzzle)
    conflicts = find_conflicts(grid)
    if conflicts:
        raise ValueError("Invalid Sudoku puzzle: contains conflicting digits.")
    clues = sum(1 for r in range(9) for c in range(9) if grid[r][c] != 0)
    reduced, _, counts = _run_logic_solver(grid)
    remaining_blanks = sum(1 for r in range(9) for c in range(9) if reduced[r][c] == 0)
    solutions, backtracks = _solve_all(grid, limit=2)
    if not solutions:
        raise ValueError("Puzzle has no valid solution.")
    unique = len(solutions) == 1
    score = (
        counts["naked_single"] * 1
        + counts["hidden_single"] * 3
        + counts["naked_pair"] * 8
        + remaining_blanks * 4
        + min(backtracks, 200) * 1
    )
    if remaining_blanks == 0 and counts["naked_pair"] == 0 and counts["hidden_single"] <= 8:
        difficulty = "easy"
    elif remaining_blanks == 0 and counts["naked_pair"] == 0:
        difficulty = "medium"
    elif remaining_blanks <= 12:
        difficulty = "hard"
    else:
        difficulty = "expert"
    return {
        "clues": clues,
        "blanks": 81 - clues,
        "unique": unique,
        "difficulty": difficulty,
        "score": score,
        "solved_by_logic_only": remaining_blanks == 0,
        "remaining_blanks_after_logic": remaining_blanks,
        "technique_counts": counts,
        "search_backtracks": backtracks,
    }


def get_sudoku_hints(puzzle: str | list[list[int]], max_steps: int = 5) -> dict[str, Any]:
    """Return step-by-step human-readable hints for solving the Sudoku puzzle."""
    if max_steps < 1:
        raise ValueError("max_steps must be >= 1.")
    grid = parse_sudoku(puzzle)
    conflicts = find_conflicts(grid)
    if conflicts:
        raise ValueError("Invalid Sudoku puzzle: contains conflicting digits.")
    reduced, steps, counts = _run_logic_solver(grid)
    hints = steps[:max_steps]
    remaining = sum(1 for r in range(9) for c in range(9) if reduced[r][c] == 0)
    return {
        "hint_count": len(hints),
        "total_logic_steps_found": len(steps),
        "technique_counts": counts,
        "fully_solved_by_hints": remaining == 0,
        "remaining_blanks": remaining,
        "hints": hints,
    }


def _generate_full_solution(rng: random.Random) -> list[list[int]]:
    empty = [[0] * 9 for _ in range(9)]
    # Seed diagonal 3x3 boxes independently to accelerate randomized generation.
    for box_start in (0, 3, 6):
        nums = list(range(1, 10))
        rng.shuffle(nums)
        idx = 0
        for dr in range(3):
            for dc in range(3):
                empty[box_start + dr][box_start + dc] = nums[idx]
                idx += 1
    solutions, _ = _solve_all(empty, limit=1, rng=rng)
    return solutions[0]


def generate_sudoku_puzzle(
    difficulty: str = "medium",
    seed: int | None = None,
    symmetry: bool = True,
) -> dict[str, Any]:
    """Generate a reproducible unique-solution 9x9 Sudoku puzzle."""
    tier = difficulty.strip().lower()
    if tier not in TARGET_CLUES:
        raise ValueError(f"Unsupported difficulty {difficulty!r}. Choose from {sorted(TARGET_CLUES)}.")
    rng = random.Random(seed)
    solution = _generate_full_solution(rng)
    puzzle = _clone_grid(solution)
    target = TARGET_CLUES[tier]
    coords = [(r, c) for r in range(9) for c in range(9)]
    rng.shuffle(coords)
    clues = 81
    visited: set[tuple[int, int]] = set()
    for r, c in coords:
        if clues <= target:
            break
        if (r, c) in visited:
            continue
        mirror = (8 - r, 8 - c)
        cells_to_clear = [(r, c)]
        if symmetry and mirror != (r, c) and clues - 2 >= target:
            cells_to_clear.append(mirror)
        saved = [(cr, cc, puzzle[cr][cc]) for cr, cc in cells_to_clear]
        for cr, cc, _ in saved:
            puzzle[cr][cc] = 0
            visited.add((cr, cc))
        sols, _ = _solve_all(puzzle, limit=2)
        if len(sols) != 1:
            for cr, cc, old_val in saved:
                puzzle[cr][cc] = old_val
        else:
            clues -= len(saved)
    grading = grade_sudoku_difficulty(puzzle)
    return {
        "seed": seed,
        "requested_difficulty": tier,
        "actual_difficulty": grading["difficulty"],
        "clues": clues,
        "unique": grading["unique"],
        "puzzle_string": grid_to_string(puzzle),
        "solution_string": grid_to_string(solution),
        "puzzle_grid": puzzle,
        "board": render_sudoku(puzzle),
        "grading": grading,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the corresponding Sudoku lab function."""
    args = arguments or {}
    if name == "solve_sudoku":
        return solve_sudoku(puzzle=args["puzzle"], check_unique=bool(args.get("check_unique", True)))
    if name == "grade_sudoku_difficulty":
        return grade_sudoku_difficulty(puzzle=args["puzzle"])
    if name == "get_sudoku_hints":
        return get_sudoku_hints(puzzle=args["puzzle"], max_steps=int(args.get("max_steps", 5)))
    if name == "generate_sudoku_puzzle":
        return generate_sudoku_puzzle(
            difficulty=str(args.get("difficulty", "medium")),
            seed=args.get("seed"),
            symmetry=bool(args.get("symmetry", True)),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Sudoku Generator, Solver & Hint Lab CLI")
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
