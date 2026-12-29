"""Pure Python 3.12 stdlib Killer Sudoku cage partitioner, validator, solver, and SVG renderer."""

from __future__ import annotations

import argparse
import html
import itertools
import json
from typing import Any

PLUGIN_ID = "superai-sudoku-killer-lab"

BOX_DIMS: dict[int, tuple[int, int]] = {
    4: (2, 2),
    6: (2, 3),
    9: (3, 3),
}

CAGE_PALETTE: tuple[str, ...] = (
    "#fef9c3", "#dbeafe", "#dcfce7", "#fce7f3", "#ede9fe", "#ffedd5",
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "list_cage_combinations",
        "description": "List all unique digit combinations summing to target across count cells with optional filters.",
        "inputSchema": {
            "type": "object",
            "required": ["target", "count"],
            "properties": {
                "target": {"type": "integer", "minimum": 1, "maximum": 45},
                "count": {"type": "integer", "minimum": 1, "maximum": 9},
                "max_digit": {"type": "integer", "minimum": 4, "maximum": 9, "default": 9},
                "include": {"type": "array", "items": {"type": "integer"}, "default": []},
                "exclude": {"type": "array", "items": {"type": "integer"}, "default": []},
            },
        },
    },
    {
        "name": "validate_cages",
        "description": "Validate Killer Sudoku cage coverage, sum invariants (Rule of 45), and optional candidate grid.",
        "inputSchema": {
            "type": "object",
            "required": ["size", "cages"],
            "properties": {
                "size": {"type": "integer", "enum": [4, 6, 9]},
                "cages": {"type": "array", "items": {"type": "object"}},
                "grid": {"type": "array", "items": {"type": "array", "items": {"type": "integer"}}},
            },
        },
    },
    {
        "name": "solve_killer",
        "description": "Solve a 4x4, 6x6, or constrained 9x9 Killer Sudoku using cage-pruned backtracking.",
        "inputSchema": {
            "type": "object",
            "required": ["size", "cages"],
            "properties": {
                "size": {"type": "integer", "enum": [4, 6, 9]},
                "cages": {"type": "array", "items": {"type": "object"}},
                "givens": {"type": "array", "items": {"type": "array", "items": {"type": "integer"}}},
                "max_nodes": {"type": "integer", "minimum": 100, "maximum": 50000, "default": 15000},
            },
        },
    },
    {
        "name": "render_killer_svg",
        "description": "Render a Killer Sudoku puzzle with tinted cages and corner sum labels as zero-CDN SVG.",
        "inputSchema": {
            "type": "object",
            "required": ["size", "cages"],
            "properties": {
                "size": {"type": "integer", "enum": [4, 6, 9]},
                "cages": {"type": "array", "items": {"type": "object"}},
                "grid": {"type": "array", "items": {"type": "array", "items": {"type": "integer"}}},
                "title": {"type": "string", "default": "Killer Sudoku"},
            },
        },
    },
]


def list_cage_combinations(
    target: int,
    count: int,
    max_digit: int = 9,
    include: list[int] | None = None,
    exclude: list[int] | None = None,
) -> dict[str, Any]:
    """Return unique digit subsets of size count summing to target."""
    if not (4 <= max_digit <= 9):
        raise ValueError("max_digit must be between 4 and 9.")
    if not (1 <= count <= max_digit):
        raise ValueError(f"count must be between 1 and {max_digit}.")
    inc = {int(d) for d in (include or [])}
    exc = {int(d) for d in (exclude or [])}
    if inc & exc:
        raise ValueError("include and exclude digit sets must be disjoint.")
    if any(not (1 <= d <= max_digit) for d in inc | exc):
        raise ValueError(f"Digits must be in 1..{max_digit}.")

    min_sum = sum(range(1, count + 1))
    max_sum = sum(range(max_digit - count + 1, max_digit + 1))
    if not (min_sum <= target <= max_sum):
        return {
            "target": target,
            "count": count,
            "max_digit": max_digit,
            "combination_count": 0,
            "combinations": [],
            "fixed_digits": [],
            "impossible_reason": f"Sum {target} outside [{min_sum}, {max_sum}] for {count} unique digits.",
        }

    available = [d for d in range(1, max_digit + 1) if d not in exc]
    combos = [
        list(c)
        for c in itertools.combinations(available, count)
        if sum(c) == target and inc.issubset(c)
    ]
    fixed = sorted(set.intersection(*(set(c) for c in combos))) if combos else []
    return {
        "target": target,
        "count": count,
        "max_digit": max_digit,
        "combination_count": len(combos),
        "unique_solution": len(combos) == 1,
        "fixed_digits": fixed,
        "combinations": combos,
    }


def _normalize_cages(size: int, cages: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[str]]:
    if size not in BOX_DIMS:
        raise ValueError("size must be 4, 6, or 9.")
    if not isinstance(cages, list) or not cages:
        raise ValueError("cages must be a non-empty list.")
    issues: list[str] = []
    norm: list[dict[str, Any]] = []
    seen_cells: dict[tuple[int, int], int] = {}
    total_sum = 0

    for idx, raw in enumerate(cages):
        if "sum" not in raw or "cells" not in raw:
            raise ValueError(f"Cage {idx} requires 'sum' and 'cells'.")
        target = int(raw["sum"])
        cells_raw = raw["cells"]
        if not cells_raw:
            issues.append(f"Cage {idx} has no cells.")
            continue
        cells: list[tuple[int, int]] = []
        for coord in cells_raw:
            r, c = int(coord[0]), int(coord[1])
            if not (0 <= r < size and 0 <= c < size):
                issues.append(f"Cage {idx} cell ({r}, {c}) out of bounds for size {size}.")
                continue
            if (r, c) in seen_cells:
                issues.append(f"Cell ({r}, {c}) duplicated in cages {seen_cells[(r, c)]} and {idx}.")
            else:
                seen_cells[(r, c)] = idx
            cells.append((r, c))
        if len(cells) > size:
            issues.append(f"Cage {idx} has {len(cells)} cells (> {size}).")
        min_s = sum(range(1, len(cells) + 1))
        max_s = sum(range(size - len(cells) + 1, size + 1))
        if cells and not (min_s <= target <= max_s):
            issues.append(f"Cage {idx} sum {target} impossible for {len(cells)} cells in 1..{size}.")
        total_sum += target
        norm.append({"id": idx, "sum": target, "cells": cells})

    expected_board_sum = size * (size * (size + 1) // 2)
    if len(seen_cells) != size * size:
        issues.append(f"Cages cover {len(seen_cells)}/{size * size} cells.")
    if total_sum != expected_board_sum:
        issues.append(f"Total cage sum {total_sum} != expected Rule-of-{size * (size + 1) // 2} total {expected_board_sum}.")
    return norm, issues


def validate_cages(
    size: int,
    cages: list[dict[str, Any]],
    grid: list[list[int]] | None = None,
) -> dict[str, Any]:
    """Validate cage layout, Rule-of-45 totals, and optional filled/partial grid."""
    norm_cages, issues = _normalize_cages(size, cages)
    if grid is not None:
        if len(grid) != size or any(len(r) != size for r in grid):
            issues.append(f"Grid dimensions must be {size}x{size}.")
        else:
            br, bc = BOX_DIMS[size]
            for r in range(size):
                vals = [v for v in grid[r] if v != 0]
                if len(vals) != len(set(vals)):
                    issues.append(f"Duplicate digit in row {r}.")
            for c in range(size):
                vals = [grid[r][c] for r in range(size) if grid[r][c] != 0]
                if len(vals) != len(set(vals)):
                    issues.append(f"Duplicate digit in column {c}.")
            for box_r in range(0, size, br):
                for box_c in range(0, size, bc):
                    vals = [
                        grid[r][c]
                        for r in range(box_r, box_r + br)
                        for c in range(box_c, box_c + bc)
                        if grid[r][c] != 0
                    ]
                    if len(vals) != len(set(vals)):
                        issues.append(f"Duplicate digit in box ({box_r},{box_c}).")
            for cage in norm_cages:
                cvals = [grid[r][c] for r, c in cage["cells"] if grid[r][c] != 0]
                if len(cvals) != len(set(cvals)):
                    issues.append(f"Duplicate digit in cage {cage['id']}.")
                if sum(cvals) > cage["sum"]:
                    issues.append(f"Cage {cage['id']} partial sum {sum(cvals)} exceeds {cage['sum']}.")
                if len(cvals) == len(cage["cells"]) and sum(cvals) != cage["sum"]:
                    issues.append(f"Cage {cage['id']} filled sum {sum(cvals)} != {cage['sum']}.")
    return {
        "valid": len(issues) == 0,
        "size": size,
        "cage_count": len(norm_cages),
        "expected_house_sum": size * (size + 1) // 2,
        "total_cage_sum": sum(c["sum"] for c in norm_cages),
        "issues": issues,
    }


def solve_killer(
    size: int,
    cages: list[dict[str, Any]],
    givens: list[list[int]] | None = None,
    max_nodes: int = 15000,
) -> dict[str, Any]:
    """Solve a Killer Sudoku puzzle with cage-sum and house constraint pruning."""
    norm_cages, issues = _normalize_cages(size, cages)
    if issues:
        raise ValueError(f"Invalid cage setup: {'; '.join(issues)}")
    br, bc = BOX_DIMS[size]
    grid = [row[:] for row in givens] if givens is not None else [[0] * size for _ in range(size)]
    cell_to_cage: dict[tuple[int, int], dict[str, Any]] = {}
    for cage in norm_cages:
        for cell in cage["cells"]:
            cell_to_cage[cell] = cage

    def candidates_at(r: int, c: int) -> list[int]:
        used = set(grid[r]) | {grid[rr][c] for rr in range(size)}
        r0, c0 = (r // br) * br, (c // bc) * bc
        for rr in range(r0, r0 + br):
            for cc in range(c0, c0 + bc):
                used.add(grid[rr][cc])
        cage = cell_to_cage[(r, c)]
        cage_used = {grid[cr][cc] for cr, cc in cage["cells"] if grid[cr][cc] != 0}
        used |= cage_used
        partial = sum(grid[cr][cc] for cr, cc in cage["cells"] if grid[cr][cc] != 0)
        rem_empty = sum(1 for cr, cc in cage["cells"] if grid[cr][cc] == 0)
        out = []
        for d in range(1, size + 1):
            if d in used:
                continue
            new_sum = partial + d
            if rem_empty == 1:
                if new_sum != cage["sum"]:
                    continue
            else:
                if new_sum + sum(range(1, rem_empty)) > cage["sum"]:
                    continue
                if new_sum + sum(range(size - rem_empty + 2, size + 1)) < cage["sum"]:
                    continue
            out.append(d)
        return out

    nodes = 0
    solved = False

    def backtrack() -> bool:
        nonlocal nodes, solved
        nodes += 1
        if nodes > max_nodes:
            return False
        best_cell: tuple[int, int] | None = None
        best_cands: list[int] = []
        for r in range(size):
            for c in range(size):
                if grid[r][c] == 0:
                    cands = candidates_at(r, c)
                    if not cands:
                        return False
                    if best_cell is None or len(cands) < len(best_cands):
                        best_cell = (r, c)
                        best_cands = cands
                        if len(cands) == 1:
                            break
            if best_cell is not None and len(best_cands) == 1:
                break
        if best_cell is None:
            solved = True
            return True
        r, c = best_cell
        for d in best_cands:
            grid[r][c] = d
            if backtrack():
                return True
            grid[r][c] = 0
        return False

    backtrack()
    return {
        "solved": solved,
        "size": size,
        "nodes_visited": nodes,
        "solution": grid if solved else None,
        "valid_solution": validate_cages(size, cages, grid)["valid"] if solved else False,
    }


def render_killer_svg(
    size: int,
    cages: list[dict[str, Any]],
    grid: list[list[int]] | None = None,
    title: str = "Killer Sudoku",
) -> dict[str, Any]:
    """Render a Killer Sudoku puzzle with tinted cages and target-sum labels as zero-CDN SVG."""
    norm_cages, _ = _normalize_cages(size, cages)
    cell_px = 52
    pad = 20
    w = size * cell_px + pad * 2
    h = size * cell_px + pad * 2 + 30
    br, bc = BOX_DIMS[size]
    cell_cage_id: dict[tuple[int, int], int] = {}
    cage_anchor: dict[int, tuple[int, int]] = {}
    for cage in norm_cages:
        for cell in cage["cells"]:
            cell_cage_id[cell] = cage["id"]
        cage_anchor[cage["id"]] = min(cage["cells"])

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}">',
        f'<rect width="{w}" height="{h}" fill="#ffffff" rx="10"/>',
        f'<text x="{w // 2}" y="22" text-anchor="middle" fill="#0f172a" font-family="sans-serif" font-size="15" font-weight="bold">{html.escape(title)}</text>',
    ]
    ox, oy = pad, pad + 18
    for r in range(size):
        for c in range(size):
            x, y = ox + c * cell_px, oy + r * cell_px
            cid = cell_cage_id.get((r, c), 0)
            fill = CAGE_PALETTE[cid % len(CAGE_PALETTE)]
            parts.append(f'<rect x="{x}" y="{y}" width="{cell_px}" height="{cell_px}" fill="{fill}" stroke="#cbd5e1" stroke-width="1"/>')
            if cage_anchor.get(cid) == (r, c):
                target = norm_cages[cid]["sum"]
                parts.append(f'<text x="{x + 5}" y="{y + 13}" fill="#1e293b" font-family="monospace" font-size="11" font-weight="bold">{target}</text>')
            if grid and grid[r][c] != 0:
                parts.append(f'<text x="{x + cell_px // 2}" y="{y + cell_px // 2 + 9}" text-anchor="middle" fill="#0f172a" font-family="sans-serif" font-size="22" font-weight="bold">{grid[r][c]}</text>')
    # Thick box dividers
    for r in range(0, size + 1, br):
        y = oy + r * cell_px
        parts.append(f'<line x1="{ox}" y1="{y}" x2="{ox + size * cell_px}" y2="{y}" stroke="#0f172a" stroke-width="3"/>')
    for c in range(0, size + 1, bc):
        x = ox + c * cell_px
        parts.append(f'<line x1="{x}" y1="{oy}" x2="{x}" y2="{oy + size * cell_px}" stroke="#0f172a" stroke-width="3"/>')
    parts.append("</svg>")
    return {"size": size, "cage_count": len(norm_cages), "svg": "\n".join(parts)}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if name == "list_cage_combinations":
        return list_cage_combinations(**args)
    if name == "validate_cages":
        return validate_cages(**args)
    if name == "solve_killer":
        return solve_killer(**args)
    if name == "render_killer_svg":
        return render_killer_svg(**args)
    raise ValueError(f"Unknown tool: {name}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Killer Sudoku Cage & Partition Solver CLI")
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
