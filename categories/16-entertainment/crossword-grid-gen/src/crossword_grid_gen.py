"""Pure-Python crossword and word-search generator, auditor, and zero-CDN HTML/ASCII exporter."""

from __future__ import annotations

import argparse
import html
import json
import random
import re
import sys
from collections import deque
from typing import Any

PLUGIN_ID = "superai-crossword-grid-gen"

DIRECTIONS_4 = [(0, 1), (1, 0)]
DIRECTIONS_8 = [(0, 1), (1, 0), (1, 1), (1, -1), (0, -1), (-1, 0), (-1, -1), (-1, 1)]
ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "generate_crossword",
        "description": "Generate a deterministic crossword layout with intersection scoring, numbered clues, and ASCII grids.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "entries": {
                    "type": "array",
                    "items": {"type": "object"},
                    "description": "List of {word, clue} objects (or strings).",
                },
                "seed": {"type": "integer", "description": "Optional deterministic seed (default 42)."},
                "max_size": {"type": "integer", "description": "Maximum canvas dimension (default 21)."},
            },
            "required": ["entries"],
        },
    },
    {
        "name": "generate_word_search",
        "description": "Generate a seeded word-search puzzle grid with answer key coordinates and ASCII display.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "words": {"type": "array", "items": {"type": "string"}, "description": "Words to place."},
                "size": {"type": "integer", "description": "Square grid size (default 12)."},
                "allow_diagonals": {"type": "boolean", "description": "Allow diagonal directions (default true)."},
                "allow_backwards": {"type": "boolean", "description": "Allow reversed word directions (default true)."},
                "seed": {"type": "integer", "description": "Optional deterministic seed (default 42)."},
            },
            "required": ["words"],
        },
    },
    {
        "name": "audit_crossword_grid",
        "description": "Audit a crossword grid for 180-degree symmetry, white-cell connectivity, density, and short entries.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rows": {"type": "array", "items": {"type": "string"}, "description": "Grid rows where '#' or '.' is a block."},
                "block_char": {"type": "string", "description": "Block character (default '#')."},
            },
            "required": ["rows"],
        },
    },
    {
        "name": "export_puzzle_html",
        "description": "Export a crossword or word-search puzzle dict into standalone zero-CDN printable HTML.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "puzzle": {"type": "object", "description": "Output dict from generate_crossword or generate_word_search."},
                "title": {"type": "string", "description": "Printable puzzle title."},
                "show_solution": {"type": "boolean", "description": "Reveal letters in the exported HTML grid."},
            },
            "required": ["puzzle"],
        },
    },
]


def _normalize_word(raw: str) -> str:
    cleaned = re.sub(r"[^A-Za-z]", "", raw).upper()
    if len(cleaned) < 2:
        raise ValueError(f"Word must have at least 2 ASCII letters, got {raw!r}.")
    return cleaned


def _parse_entries(entries: list[Any]) -> list[tuple[str, str]]:
    parsed: list[tuple[str, str]] = []
    seen: set[str] = set()
    for item in entries:
        if isinstance(item, str):
            word, clue = _normalize_word(item), f"Clue for {item.strip()}"
        elif isinstance(item, dict):
            word = _normalize_word(str(item.get("word", "")))
            clue = str(item.get("clue", f"Clue for {word}")).strip()
        else:
            raise ValueError(f"Invalid entry item: {item!r}")
        if word in seen:
            continue
        seen.add(word)
        parsed.append((word, clue))
    if not parsed:
        raise ValueError("At least one valid word entry is required.")
    return parsed


def _can_place(
    board: dict[tuple[int, int], str],
    word: str,
    r: int,
    c: int,
    dr: int,
    dc: int,
    max_span: int,
) -> int:
    # Ensure cell before start and cell after end are empty.
    if (r - dr, c - dc) in board or (r + len(word) * dr, c + len(word) * dc) in board:
        return -1
    intersections = 0
    for i, ch in enumerate(word):
        nr, nc = r + i * dr, c + i * dc
        if abs(nr) > max_span or abs(nc) > max_span:
            return -1
        existing = board.get((nr, nc))
        if existing is not None:
            if existing != ch:
                return -1
            intersections += 1
        else:
            # Avoid unintended side-by-side contact with parallel words.
            pr, pc = dc, dr
            if (nr + pr, nc + pc) in board or (nr - pr, nc - pc) in board:
                return -1
    return intersections


def _place_word(board: dict[tuple[int, int], str], word: str, r: int, c: int, dr: int, dc: int) -> None:
    for i, ch in enumerate(word):
        board[(r + i * dr, c + i * dc)] = ch


def _crop_and_number_crossword(
    board: dict[tuple[int, int], str],
    placed: list[dict[str, Any]],
) -> dict[str, Any]:
    rows = [r for r, _ in board]
    cols = [c for _, c in board]
    min_r, max_r = min(rows), max(rows)
    min_c, max_c = min(cols), max(cols)
    height = max_r - min_r + 1
    width = max_c - min_c + 1
    solution_grid = [["#" for _ in range(width)] for _ in range(height)]
    blank_grid = [["#" for _ in range(width)] for _ in range(height)]
    for (r, c), ch in board.items():
        solution_grid[r - min_r][c - min_c] = ch
        blank_grid[r - min_r][c - min_c] = "."

    starts_map: dict[tuple[int, int], list[dict[str, Any]]] = {}
    for item in placed:
        sr = item["row"] - min_r
        sc = item["col"] - min_c
        item["row"] = sr
        item["col"] = sc
        starts_map.setdefault((sr, sc), []).append(item)

    clue_number = 1
    numbers_grid = [[0 for _ in range(width)] for _ in range(height)]
    across_clues: list[dict[str, Any]] = []
    down_clues: list[dict[str, Any]] = []
    for r in range(height):
        for c in range(width):
            if (r, c) not in starts_map:
                continue
            numbers_grid[r][c] = clue_number
            for item in sorted(starts_map[(r, c)], key=lambda x: x["direction"]):
                clue_obj = {
                    "number": clue_number,
                    "direction": item["direction"],
                    "row": r,
                    "col": c,
                    "length": len(item["word"]),
                    "answer": item["word"],
                    "clue": item["clue"],
                }
                if item["direction"] == "across":
                    across_clues.append(clue_obj)
                else:
                    down_clues.append(clue_obj)
            clue_number += 1

    return {
        "height": height,
        "width": width,
        "solution_rows": ["".join(row) for row in solution_grid],
        "blank_rows": ["".join(row) for row in blank_grid],
        "numbers_grid": numbers_grid,
        "across_clues": across_clues,
        "down_clues": down_clues,
    }


def generate_crossword(
    entries: list[Any],
    seed: int = 42,
    max_size: int = 21,
) -> dict[str, Any]:
    """Generate a compact crossword puzzle with intersection scoring and numbered clues."""
    if max_size < 5 or max_size > 41:
        raise ValueError("max_size must be between 5 and 41.")
    parsed = _parse_entries(entries)
    rng = random.Random(seed)
    parsed.sort(key=lambda pair: (-len(pair[0]), pair[0]))
    # Slight deterministic shuffle among equal-length entries.
    groups: dict[int, list[tuple[str, str]]] = {}
    for pair in parsed:
        groups.setdefault(len(pair[0]), []).append(pair)
    ordered: list[tuple[str, str]] = []
    for length in sorted(groups.keys(), reverse=True):
        grp = groups[length]
        rng.shuffle(grp)
        ordered.extend(grp)

    board: dict[tuple[int, int], str] = {}
    placed: list[dict[str, Any]] = []
    unplaced: list[str] = []
    max_span = max_size // 2

    first_word, first_clue = ordered[0]
    _place_word(board, first_word, 0, -(len(first_word) // 2), 0, 1)
    placed.append({"word": first_word, "clue": first_clue, "row": 0, "col": -(len(first_word) // 2), "direction": "across"})

    total_intersections = 0
    for word, clue in ordered[1:]:
        best: tuple[int, int, int, int, int, int] | None = None
        letter_positions: dict[str, list[tuple[int, int]]] = {}
        for pos, ch in board.items():
            letter_positions.setdefault(ch, []).append(pos)
        for i, ch in enumerate(word):
            for br, bc in letter_positions.get(ch, []):
                for dr, dc in DIRECTIONS_4:
                    sr, sc = br - i * dr, bc - i * dc
                    hits = _can_place(board, word, sr, sc, dr, dc, max_span)
                    if hits <= 0:
                        continue
                    xs = [p[1] for p in board] + [sc, sc + (len(word) - 1) * dc]
                    ys = [p[0] for p in board] + [sr, sr + (len(word) - 1) * dr]
                    area = (max(xs) - min(xs) + 1) * (max(ys) - min(ys) + 1)
                    score = hits * 100 - area
                    cand = (score, hits, sr, sc, dr, dc)
                    if best is None or cand[0] > best[0]:
                        best = cand
        if best is not None:
            _, hits, sr, sc, dr, dc = best
            _place_word(board, word, sr, sc, dr, dc)
            placed.append(
                {
                    "word": word,
                    "clue": clue,
                    "row": sr,
                    "col": sc,
                    "direction": "across" if dr == 0 else "down",
                }
            )
            total_intersections += hits
        else:
            unplaced.append(word)

    grid_info = _crop_and_number_crossword(board, placed)
    audit = audit_crossword_grid(grid_info["solution_rows"], block_char="#")
    return {
        "puzzle_type": "crossword",
        "seed": seed,
        "placed_count": len(placed),
        "unplaced_words": unplaced,
        "total_intersections": total_intersections,
        "ascii_blank": "\n".join(" ".join(row) for row in grid_info["blank_rows"]),
        "ascii_solution": "\n".join(" ".join(row) for row in grid_info["solution_rows"]),
        "audit": audit,
        **grid_info,
    }


def generate_word_search(
    words: list[str],
    size: int = 12,
    allow_diagonals: bool = True,
    allow_backwards: bool = True,
    seed: int = 42,
) -> dict[str, Any]:
    """Generate a seeded word-search grid with configurable directions and answer key."""
    if size < 5 or size > 30:
        raise ValueError("size must be between 5 and 30.")
    clean_words = sorted({_normalize_word(w) for w in words}, key=lambda x: (-len(x), x))
    if not clean_words:
        raise ValueError("words list cannot be empty.")
    dirs: list[tuple[int, int]] = [(0, 1), (1, 0)]
    if allow_diagonals:
        dirs.extend([(1, 1), (1, -1)])
    if allow_backwards:
        dirs.extend([(-dr, -dc) for dr, dc in list(dirs)])

    rng = random.Random(seed)
    grid = [["" for _ in range(size)] for _ in range(size)]
    placements: list[dict[str, Any]] = []
    unplaced: list[str] = []

    for word in clean_words:
        if len(word) > size:
            unplaced.append(word)
            continue
        candidates: list[tuple[int, int, int, int, int]] = []
        for dr, dc in dirs:
            for r in range(size):
                for c in range(size):
                    er = r + (len(word) - 1) * dr
                    ec = c + (len(word) - 1) * dc
                    if not (0 <= er < size and 0 <= ec < size):
                        continue
                    overlaps = 0
                    ok = True
                    for i, ch in enumerate(word):
                        cell = grid[r + i * dr][c + i * dc]
                        if cell != "" and cell != ch:
                            ok = False
                            break
                        if cell == ch:
                            overlaps += 1
                    if ok:
                        candidates.append((overlaps, r, c, dr, dc))
        if not candidates:
            unplaced.append(word)
            continue
        rng.shuffle(candidates)
        # Prefer overlapping placements for denser puzzles while remaining deterministic.
        candidates.sort(key=lambda t: -t[0])
        top_overlap = candidates[0][0]
        top_pool = [cand for cand in candidates if cand[0] == top_overlap]
        _, sr, sc, dr, dc = rng.choice(top_pool)
        for i, ch in enumerate(word):
            grid[sr + i * dr][sc + i * dc] = ch
        placements.append(
            {
                "word": word,
                "start": [sr, sc],
                "end": [sr + (len(word) - 1) * dr, sc + (len(word) - 1) * dc],
                "direction": [dr, dc],
            }
        )

    solution_rows = ["".join(cell if cell else "." for cell in row) for row in grid]
    for r in range(size):
        for c in range(size):
            if grid[r][c] == "":
                grid[r][c] = rng.choice(ALPHABET)
    puzzle_rows = ["".join(row) for row in grid]
    return {
        "puzzle_type": "word_search",
        "size": size,
        "seed": seed,
        "word_count": len(placements),
        "placed_words": [p["word"] for p in placements],
        "unplaced_words": unplaced,
        "placements": placements,
        "puzzle_rows": puzzle_rows,
        "solution_rows": solution_rows,
        "ascii_puzzle": "\n".join(" ".join(row) for row in puzzle_rows),
        "ascii_solution": "\n".join(" ".join(row) for row in solution_rows),
    }


def audit_crossword_grid(rows: list[str], block_char: str = "#") -> dict[str, Any]:
    """Audit a crossword grid for symmetry, connectivity, density, and short slots."""
    if not rows:
        raise ValueError("rows cannot be empty.")
    height = len(rows)
    width = len(rows[0])
    if any(len(r) != width for r in rows):
        raise ValueError("All grid rows must have identical length.")
    total_cells = height * width
    white_cells = [(r, c) for r in range(height) for c in range(width) if rows[r][c] != block_char]
    block_count = total_cells - len(white_cells)
    symmetric = True
    for r in range(height):
        for c in range(width):
            is_blk = rows[r][c] == block_char
            mir_blk = rows[height - 1 - r][width - 1 - c] == block_char
            if is_blk != mir_blk:
                symmetric = False
                break
        if not symmetric:
            break
    connected = True
    if white_cells:
        white_set = set(white_cells)
        visited = {white_cells[0]}
        queue: deque[tuple[int, int]] = deque([white_cells[0]])
        while queue:
            r, c = queue.popleft()
            for dr, dc in ((0, 1), (0, -1), (1, 0), (-1, 0)):
                nxt = (r + dr, c + dc)
                if nxt in white_set and nxt not in visited:
                    visited.add(nxt)
                    queue.append(nxt)
        connected = len(visited) == len(white_set)
    # Count horizontal/vertical runs >= 2.
    across_runs = 0
    down_runs = 0
    for r in range(height):
        run = 0
        for c in range(width):
            if rows[r][c] != block_char:
                run += 1
            else:
                if run >= 2:
                    across_runs += 1
                run = 0
        if run >= 2:
            across_runs += 1
    for c in range(width):
        run = 0
        for r in range(height):
            if rows[r][c] != block_char:
                run += 1
            else:
                if run >= 2:
                    down_runs += 1
                run = 0
        if run >= 2:
            down_runs += 1
    return {
        "height": height,
        "width": width,
        "white_cells": len(white_cells),
        "block_cells": block_count,
        "fill_density": round(len(white_cells) / max(1, total_cells), 3),
        "rotational_symmetry_180": symmetric,
        "white_cells_connected": connected,
        "across_slots": across_runs,
        "down_slots": down_runs,
    }


def export_puzzle_html(
    puzzle: dict[str, Any],
    title: str = "Puzzle Sheet",
    show_solution: bool = False,
) -> dict[str, Any]:
    """Export a crossword or word-search puzzle into standalone zero-CDN HTML."""
    ptype = str(puzzle.get("puzzle_type", ""))
    esc_title = html.escape(title, quote=True)
    if ptype == "crossword":
        rows = puzzle["solution_rows"] if show_solution else puzzle["blank_rows"]
        nums = puzzle.get("numbers_grid", [])
        table_rows: list[str] = []
        for r, row_str in enumerate(rows):
            cells: list[str] = []
            for c, ch in enumerate(row_str):
                if ch == "#":
                    cells.append("<td class='blk'></td>")
                else:
                    num = nums[r][c] if r < len(nums) and c < len(nums[r]) else 0
                    num_span = f"<span class='n'>{num}</span>" if num else ""
                    letter = "" if ch == "." else html.escape(ch)
                    cells.append(f"<td>{num_span}{letter}</td>")
            table_rows.append("<tr>" + "".join(cells) + "</tr>")
        across_li = "".join(f"<li><b>{c['number']}.</b> {html.escape(c['clue'])} ({c['length']})</li>" for c in puzzle.get("across_clues", []))
        down_li = "".join(f"<li><b>{c['number']}.</b> {html.escape(c['clue'])} ({c['length']})</li>" for c in puzzle.get("down_clues", []))
        body_extra = f"<div class='clues'><div><h2>Across</h2><ol>{across_li}</ol></div><div><h2>Down</h2><ol>{down_li}</ol></div></div>"
    elif ptype == "word_search":
        rows = puzzle["solution_rows"] if show_solution else puzzle["puzzle_rows"]
        table_rows = []
        for row_str in rows:
            cells = [f"<td>{html.escape(ch if ch != '.' else '')}</td>" for ch in row_str]
            table_rows.append("<tr>" + "".join(cells) + "</tr>")
        word_items = "".join(f"<li>{html.escape(w)}</li>" for w in puzzle.get("placed_words", []))
        body_extra = f"<div><h2>Word Bank</h2><ul class='bank'>{word_items}</ul></div>"
    else:
        raise ValueError(f"Unsupported puzzle_type {ptype!r}.")

    doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>{esc_title}</title>
<style>
  body {{ font-family: system-ui, sans-serif; margin: 24px; color: #1a202c; }}
  h1 {{ margin-top: 0; }}
  table {{ border-collapse: collapse; margin-bottom: 18px; }}
  td {{ width: 32px; height: 32px; border: 1px solid #334155; text-align: center; vertical-align: middle; font-weight: 600; position: relative; }}
  td.blk {{ background: #1e293b; }}
  .n {{ position: absolute; top: 1px; left: 2px; font-size: 9px; font-weight: 400; color: #475569; }}
  .clues {{ display: flex; gap: 32px; flex-wrap: wrap; }}
  .bank {{ columns: 3; list-style: none; padding: 0; }}
</style>
</head>
<body>
<h1>{esc_title}</h1>
<table>{''.join(table_rows)}</table>
{body_extra}
</body>
</html>"""
    return {"title": title, "puzzle_type": ptype, "zero_cdn": True, "show_solution": show_solution, "html": doc}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the corresponding crossword/word-search function."""
    args = arguments or {}
    if name == "generate_crossword":
        return generate_crossword(
            entries=list(args["entries"]),
            seed=int(args.get("seed", 42)),
            max_size=int(args.get("max_size", 21)),
        )
    if name == "generate_word_search":
        return generate_word_search(
            words=list(args["words"]),
            size=int(args.get("size", 12)),
            allow_diagonals=bool(args.get("allow_diagonals", True)),
            allow_backwards=bool(args.get("allow_backwards", True)),
            seed=int(args.get("seed", 42)),
        )
    if name == "audit_crossword_grid":
        return audit_crossword_grid(
            rows=list(args["rows"]),
            block_char=str(args.get("block_char", "#")),
        )
    if name == "export_puzzle_html":
        return export_puzzle_html(
            puzzle=args["puzzle"],
            title=str(args.get("title", "Puzzle Sheet")),
            show_solution=bool(args.get("show_solution", False)),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Crossword & Word-Search Grid Studio CLI")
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
