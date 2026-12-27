"""Pure Python 3.12 stdlib 9x9 Go / Weiqi liberty, capture, ko, scoring, and SVG engine."""

from __future__ import annotations

import argparse
import html
import json
from collections import deque
from typing import Any

PLUGIN_ID = "superai-board-go-scoring"
SIZE = 9
COLS = "ABCDEFGHJ"  # Standard Go skips 'I'
ORTHO = ((-1, 0), (1, 0), (0, -1), (0, 1))
STAR_POINTS = ((2, 2), (2, 6), (4, 4), (6, 2), (6, 6))

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "analyze_position",
        "description": "Compute connected Go groups, liberty counts, atari alerts, and zero-liberty violations on a 9x9 board.",
        "inputSchema": {
            "type": "object",
            "required": ["rows"],
            "properties": {
                "rows": {"type": "array", "items": {"type": "string"}},
            },
        },
    },
    {
        "name": "play_moves",
        "description": "Replay 9x9 Go moves enforcing captures, suicide prohibition, and simple-ko rules.",
        "inputSchema": {
            "type": "object",
            "required": ["moves"],
            "properties": {
                "moves": {"type": "array", "items": {"type": "string"}},
                "rows": {"type": "array", "items": {"type": "string"}},
                "start_player": {"type": "string", "enum": ["B", "W"], "default": "B"},
            },
        },
    },
    {
        "name": "score_board",
        "description": "Compute flood-fill territories, dame, Chinese area score, and Japanese territory score with komi.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rows": {"type": "array", "items": {"type": "string"}},
                "moves": {"type": "array", "items": {"type": "string"}},
                "komi": {"type": "number", "default": 5.5},
                "captures_b": {"type": "integer", "minimum": 0, "default": 0},
                "captures_w": {"type": "integer", "minimum": 0, "default": 0},
            },
        },
    },
    {
        "name": "render_board",
        "description": "Render a 9x9 Go position as ASCII text and/or standalone zero-CDN SVG.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rows": {"type": "array", "items": {"type": "string"}},
                "moves": {"type": "array", "items": {"type": "string"}},
                "format": {"type": "string", "enum": ["ascii", "svg", "both"], "default": "both"},
                "title": {"type": "string", "default": "Go 9x9 Position"},
            },
        },
    },
]


def _empty_grid() -> list[list[str]]:
    return [["." for _ in range(SIZE)] for _ in range(SIZE)]


def _opponent(color: str) -> str:
    return "W" if color == "B" else "B"


def _coord_str(r: int, c: int) -> str:
    return f"{COLS[c]}{SIZE - r}"


def _parse_coord(text: str) -> tuple[int, int] | str:
    cleaned = text.strip().upper()
    if cleaned in {"PASS", "--", "P"}:
        return "PASS"
    if len(cleaned) < 2 or cleaned[0] not in COLS or not cleaned[1:].isdigit():
        raise ValueError(f"Invalid Go coordinate {text!r}. Use A1..J9 (no 'I') or 'pass'.")
    c = COLS.index(cleaned[0])
    row_num = int(cleaned[1:])
    if not (1 <= row_num <= SIZE):
        raise ValueError(f"Row out of range in {text!r}. Use 1..{SIZE}.")
    r = SIZE - row_num
    return r, c


def _parse_rows(rows: list[str]) -> list[list[str]]:
    if len(rows) != SIZE:
        raise ValueError(f"Expected exactly {SIZE} rows, got {len(rows)}.")
    grid: list[list[str]] = []
    for idx, line in enumerate(rows):
        if len(line) != SIZE:
            raise ValueError(f"Row {idx} must have length {SIZE}, got {len(line)}.")
        row: list[str] = []
        for ch in line:
            u = ch.upper()
            if u in {".", "+", "_", " "}:
                row.append(".")
            elif u in {"B", "X", "1"}:
                row.append("B")
            elif u in {"W", "O", "2"}:
                row.append("W")
            else:
                raise ValueError(f"Unsupported board cell symbol: {ch!r}.")
        grid.append(row)
    return grid


def _board_signature(grid: list[list[str]]) -> str:
    return "".join("".join(r) for r in grid)


def _group_and_liberties(grid: list[list[str]], sr: int, sc: int) -> tuple[set[tuple[int, int]], set[tuple[int, int]]]:
    color = grid[sr][sc]
    group: set[tuple[int, int]] = {(sr, sc)}
    liberties: set[tuple[int, int]] = set()
    queue = deque([(sr, sc)])
    while queue:
        r, c = queue.popleft()
        for dr, dc in ORTHO:
            rr, cc = r + dr, c + dc
            if not (0 <= rr < SIZE and 0 <= cc < SIZE):
                continue
            cell = grid[rr][cc]
            if cell == ".":
                liberties.add((rr, cc))
            elif cell == color and (rr, cc) not in group:
                group.add((rr, cc))
                queue.append((rr, cc))
    return group, liberties


def analyze_position(rows: list[str]) -> dict[str, Any]:
    """Analyze connected groups, liberty counts, and atari threats on a 9x9 Go board."""
    grid = _parse_rows(rows)
    visited: set[tuple[int, int]] = set()
    groups: list[dict[str, Any]] = []
    atari_groups: list[dict[str, Any]] = []
    illegal_zero_lib: list[dict[str, Any]] = []

    for r in range(SIZE):
        for c in range(SIZE):
            if grid[r][c] == "." or (r, c) in visited:
                continue
            stones, libs = _group_and_liberties(grid, r, c)
            visited.update(stones)
            entry = {
                "color": grid[r][c],
                "stone_count": len(stones),
                "liberty_count": len(libs),
                "stones": sorted(_coord_str(sr, sc) for sr, sc in stones),
                "liberties": sorted(_coord_str(lr, lc) for lr, lc in libs),
                "in_atari": len(libs) == 1,
            }
            groups.append(entry)
            if len(libs) == 1:
                atari_groups.append(entry)
            elif len(libs) == 0:
                illegal_zero_lib.append(entry)

    b_stones = sum(cell == "B" for row in grid for cell in row)
    w_stones = sum(cell == "W" for row in grid for cell in row)
    return {
        "valid": len(illegal_zero_lib) == 0,
        "counts": {"B": b_stones, "W": w_stones, "empty": SIZE * SIZE - b_stones - w_stones},
        "group_count": len(groups),
        "atari_count": len(atari_groups),
        "atari_groups": atari_groups,
        "zero_liberty_groups": illegal_zero_lib,
        "groups": groups,
    }


def play_moves(
    moves: list[str],
    rows: list[str] | None = None,
    start_player: str = "B",
) -> dict[str, Any]:
    """Replay a 9x9 Go move list handling captures, suicide bans, and simple ko."""
    if not isinstance(moves, list):
        raise ValueError("moves must be a list of algebraic coordinates.")
    grid = _parse_rows(rows) if rows is not None else _empty_grid()
    current = start_player.upper()
    if current not in {"B", "W"}:
        raise ValueError("start_player must be 'B' or 'W'.")

    captures = {"B": 0, "W": 0}
    history: list[dict[str, Any]] = []
    prev_sig: str | None = None
    consecutive_passes = 0

    for idx, raw in enumerate(moves):
        parsed = _parse_coord(raw)
        if parsed == "PASS":
            history.append({"ply": idx, "player": current, "move": "pass", "captured": []})
            consecutive_passes += 1
            prev_sig = _board_signature(grid)
            current = _opponent(current)
            continue
        r, c = parsed
        if grid[r][c] != ".":
            raise ValueError(f"Illegal move {raw!r} at ply {idx}: intersection occupied.")

        before_sig = _board_signature(grid)
        grid[r][c] = current
        opp = _opponent(current)
        captured_coords: list[tuple[int, int]] = []

        for dr, dc in ORTHO:
            rr, cc = r + dr, c + dc
            if 0 <= rr < SIZE and 0 <= cc < SIZE and grid[rr][cc] == opp:
                grp, libs = _group_and_liberties(grid, rr, cc)
                if not libs:
                    for gr, gc in grp:
                        grid[gr][gc] = "."
                        captured_coords.append((gr, gc))

        # Check suicide after opponent captures
        _, my_libs = _group_and_liberties(grid, r, c)
        if not my_libs:
            grid[r][c] = "."
            raise ValueError(f"Illegal suicide move {raw!r} for {current} at ply {idx}.")

        after_sig = _board_signature(grid)
        # Simple ko: board cannot immediately recreate state prior to opponent's last move
        if prev_sig is not None and after_sig == prev_sig:
            grid[r][c] = "."
            for cr, cc in captured_coords:
                grid[cr][cc] = opp
            raise ValueError(f"Illegal simple-ko violation at {raw!r} (ply {idx}).")

        if captured_coords:
            captures[current] += len(captured_coords)
        history.append({
            "ply": idx,
            "player": current,
            "move": _coord_str(r, c),
            "captured": sorted(_coord_str(cr, cc) for cr, cc in captured_coords),
        })
        prev_sig = before_sig
        consecutive_passes = 0
        current = opp

    return {
        "valid": True,
        "plies_played": len(moves),
        "next_player": current,
        "ended_by_double_pass": consecutive_passes >= 2,
        "captures": captures,
        "rows": ["".join(r) for r in grid],
        "history": history,
    }


def _resolve_grid(
    rows: list[str] | None,
    moves: list[str] | None,
) -> tuple[list[list[str]], dict[str, int]]:
    if rows is not None and moves is not None:
        played = play_moves(moves, rows=rows)
        return _parse_rows(played["rows"]), played["captures"]
    if rows is not None:
        return _parse_rows(rows), {"B": 0, "W": 0}
    if moves:
        played = play_moves(moves)
        return _parse_rows(played["rows"]), played["captures"]
    return _empty_grid(), {"B": 0, "W": 0}


def score_board(
    rows: list[str] | None = None,
    moves: list[str] | None = None,
    komi: float = 5.5,
    captures_b: int = 0,
    captures_w: int = 0,
) -> dict[str, Any]:
    """Score a 9x9 Go board under both Chinese (area) and Japanese (territory) rules."""
    grid, replay_caps = _resolve_grid(rows, moves)
    cap_b = captures_b or replay_caps["B"]
    cap_w = captures_w or replay_caps["W"]

    visited: set[tuple[int, int]] = set()
    territory_b = 0
    territory_w = 0
    dame = 0
    regions: list[dict[str, Any]] = []

    for r in range(SIZE):
        for c in range(SIZE):
            if grid[r][c] != "." or (r, c) in visited:
                continue
            region: set[tuple[int, int]] = {(r, c)}
            borders: set[str] = set()
            queue = deque([(r, c)])
            while queue:
                cr, cc = queue.popleft()
                for dr, dc in ORTHO:
                    rr, cc2 = cr + dr, cc + dc
                    if not (0 <= rr < SIZE and 0 <= cc2 < SIZE):
                        continue
                    cell = grid[rr][cc2]
                    if cell == "." and (rr, cc2) not in region:
                        region.add((rr, cc2))
                        queue.append((rr, cc2))
                    elif cell in {"B", "W"}:
                        borders.add(cell)
            visited.update(region)
            if borders == {"B"}:
                owner = "B"
                territory_b += len(region)
            elif borders == {"W"}:
                owner = "W"
                territory_w += len(region)
            else:
                owner = "dame"
                dame += len(region)
            regions.append({"owner": owner, "size": len(region)})

    stones_b = sum(cell == "B" for row in grid for cell in row)
    stones_w = sum(cell == "W" for row in grid for cell in row)

    cn_b = float(stones_b + territory_b)
    cn_w = float(stones_w + territory_w + komi)
    jp_b = float(territory_b + cap_b)
    jp_w = float(territory_w + cap_w + komi)
    return {
        "komi": komi,
        "stones": {"B": stones_b, "W": stones_w},
        "territory": {"B": territory_b, "W": territory_w, "dame": dame},
        "captures": {"B": cap_b, "W": cap_w},
        "chinese_area": {
            "B": round(cn_b, 1),
            "W": round(cn_w, 1),
            "winner": "B" if cn_b > cn_w else ("W" if cn_w > cn_b else "DRAW"),
            "margin": round(abs(cn_b - cn_w), 1),
        },
        "japanese_territory": {
            "B": round(jp_b, 1),
            "W": round(jp_w, 1),
            "winner": "B" if jp_b > jp_w else ("W" if jp_w > jp_b else "DRAW"),
            "margin": round(abs(jp_b - jp_w), 1),
        },
        "region_count": len(regions),
    }


def _render_ascii(grid: list[list[str]]) -> str:
    lines = ["   " + " ".join(COLS)]
    for r in range(SIZE):
        row_cells = []
        for c in range(SIZE):
            ch = grid[r][c]
            row_cells.append("+" if (ch == "." and (r, c) in STAR_POINTS) else ch)
        lines.append(f"{SIZE - r:2d} " + " ".join(row_cells))
    lines.append("   " + " ".join(COLS))
    return "\n".join(lines)


def _render_svg(grid: list[list[str]], title: str) -> str:
    cell = 44
    pad = 36
    span = (SIZE - 1) * cell
    w = span + pad * 2
    h = span + pad * 2 + 26
    ox, oy = pad, pad + 18
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}">',
        f'<rect width="{w}" height="{h}" fill="#d6a55f" rx="8"/>',
        f'<text x="{w // 2}" y="22" text-anchor="middle" fill="#1c1917" font-family="sans-serif" font-size="14" font-weight="bold">{html.escape(title)}</text>',
    ]
    for i in range(SIZE):
        x = ox + i * cell
        y = oy + i * cell
        parts.append(f'<line x1="{x}" y1="{oy}" x2="{x}" y2="{oy + span}" stroke="#44403c" stroke-width="1.5"/>')
        parts.append(f'<line x1="{ox}" y1="{y}" x2="{ox + span}" y2="{y}" stroke="#44403c" stroke-width="1.5"/>')
        parts.append(f'<text x="{x}" y="{oy + span + 20}" text-anchor="middle" fill="#292524" font-family="monospace" font-size="11">{COLS[i]}</text>')
        parts.append(f'<text x="{ox - 18}" y="{y + 4}" text-anchor="middle" fill="#292524" font-family="monospace" font-size="11">{SIZE - i}</text>')
    for sr, sc in STAR_POINTS:
        parts.append(f'<circle cx="{ox + sc * cell}" cy="{oy + sr * cell}" r="4" fill="#292524"/>')
    for r in range(SIZE):
        for c in range(SIZE):
            ch = grid[r][c]
            cx, cy = ox + c * cell, oy + r * cell
            if ch == "B":
                parts.append(f'<circle cx="{cx}" cy="{cy}" r="18" fill="#171717" stroke="#404040" stroke-width="1.5"/>')
            elif ch == "W":
                parts.append(f'<circle cx="{cx}" cy="{cy}" r="18" fill="#fafafa" stroke="#737373" stroke-width="1.5"/>')
    parts.append("</svg>")
    return "\n".join(parts)


def render_board(
    rows: list[str] | None = None,
    moves: list[str] | None = None,
    format: str = "both",
    title: str = "Go 9x9 Position",
) -> dict[str, Any]:
    """Render a 9x9 Go board as ASCII text, standalone zero-CDN SVG, or both."""
    if format not in {"ascii", "svg", "both"}:
        raise ValueError("format must be 'ascii', 'svg', or 'both'.")
    grid, caps = _resolve_grid(rows, moves)
    out: dict[str, Any] = {"captures": caps}
    if format in {"ascii", "both"}:
        out["ascii"] = _render_ascii(grid)
    if format in {"svg", "both"}:
        out["svg"] = _render_svg(grid, title)
    return out


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if name == "analyze_position":
        return analyze_position(**args)
    if name == "play_moves":
        return play_moves(**args)
    if name == "score_board":
        return score_board(**args)
    if name == "render_board":
        return render_board(**args)
    raise ValueError(f"Unknown tool: {name}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Go / Weiqi 9×9 Territory & Liberty Engine CLI")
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
