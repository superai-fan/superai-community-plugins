"""Pure Python 3.12 stdlib 8x8 Othello / Reversi referee, mobility evaluator, and renderer."""

from __future__ import annotations

import argparse
import html
import json
from typing import Any

PLUGIN_ID = "superai-othello-referee"
SIZE = 8
COLS = "abcdefgh"
DIRS = ((-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1))
CORNERS = ((0, 0), (0, 7), (7, 0), (7, 7))
X_SQUARES = ((1, 1), (1, 6), (6, 1), (6, 6))

WEIGHT_MATRIX: tuple[tuple[int, ...], ...] = (
    (120, -20, 20, 5, 5, 20, -20, 120),
    (-20, -40, -5, -5, -5, -5, -40, -20),
    (20, -5, 15, 3, 3, 15, -5, 20),
    (5, -5, 3, 3, 3, 3, -5, 5),
    (5, -5, 3, 3, 3, 3, -5, 5),
    (20, -5, 15, 3, 3, 15, -5, 20),
    (-20, -40, -5, -5, -5, -5, -40, -20),
    (120, -20, 20, 5, 5, 20, -20, 120),
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "legal_moves",
        "description": "List all legal Othello moves for a player with flipped discs, pass detection, and game-over check.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rows": {"type": "array", "items": {"type": "string"}},
                "moves": {"type": "array", "items": {"type": "string"}},
                "player": {"type": "string", "enum": ["B", "W"], "default": "B"},
            },
        },
    },
    {
        "name": "apply_moves",
        "description": "Replay a sequence of Othello moves (e.g. ['d3', 'c3', 'c4']) with automatic pass and winner detection.",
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
        "name": "evaluate_position",
        "description": "Evaluate an Othello position via corner control, mobility, frontier discs, weights, and optional lookahead.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rows": {"type": "array", "items": {"type": "string"}},
                "moves": {"type": "array", "items": {"type": "string"}},
                "player": {"type": "string", "enum": ["B", "W"]},
                "depth": {"type": "integer", "minimum": 1, "maximum": 3, "default": 2},
            },
        },
    },
    {
        "name": "render_board",
        "description": "Render an 8x8 Othello board as ASCII text and/or standalone zero-CDN SVG graphic.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rows": {"type": "array", "items": {"type": "string"}},
                "moves": {"type": "array", "items": {"type": "string"}},
                "player": {"type": "string", "enum": ["B", "W"]},
                "show_legal": {"type": "boolean", "default": True},
                "format": {"type": "string", "enum": ["ascii", "svg", "both"], "default": "both"},
                "title": {"type": "string", "default": "Othello Position"},
            },
        },
    },
]


def _initial_grid() -> list[list[str]]:
    grid = [["." for _ in range(SIZE)] for _ in range(SIZE)]
    grid[3][3] = "W"
    grid[3][4] = "B"
    grid[4][3] = "B"
    grid[4][4] = "W"
    return grid


def _clone(grid: list[list[str]]) -> list[list[str]]:
    return [row[:] for row in grid]


def _opponent(player: str) -> str:
    return "W" if player == "B" else "B"


def _coord_to_alg(r: int, c: int) -> str:
    return f"{COLS[c]}{r + 1}"


def _parse_move(text: str) -> tuple[int, int] | str:
    cleaned = text.strip().lower()
    if cleaned in {"pass", "--", "p"}:
        return "PASS"
    if len(cleaned) != 2 or cleaned[0] not in COLS or not cleaned[1].isdigit():
        raise ValueError(f"Invalid Othello move notation: {text!r}. Use a1..h8 or 'pass'.")
    c = COLS.index(cleaned[0])
    r = int(cleaned[1]) - 1
    if not (0 <= r < SIZE):
        raise ValueError(f"Move row out of range in {text!r}. Use 1..8.")
    return r, c


def _parse_rows(rows: list[str]) -> list[list[str]]:
    if len(rows) != SIZE:
        raise ValueError(f"Expected {SIZE} rows, got {len(rows)}.")
    grid: list[list[str]] = []
    for idx, line in enumerate(rows):
        if len(line) != SIZE:
            raise ValueError(f"Row {idx} must have length {SIZE}, got {len(line)}.")
        row: list[str] = []
        for ch in line:
            u = ch.upper()
            if u in {".", "_", " "}:
                row.append(".")
            elif u in {"B", "X", "1"}:
                row.append("B")
            elif u in {"W", "O", "2"}:
                row.append("W")
            else:
                raise ValueError(f"Unsupported board cell symbol: {ch!r}.")
        grid.append(row)
    return grid


def _flips_for_move(grid: list[list[str]], r: int, c: int, player: str) -> list[tuple[int, int]]:
    if grid[r][c] != ".":
        return []
    opp = _opponent(player)
    flips: list[tuple[int, int]] = []
    for dr, dc in DIRS:
        line: list[tuple[int, int]] = []
        rr, cc = r + dr, c + dc
        while 0 <= rr < SIZE and 0 <= cc < SIZE and grid[rr][cc] == opp:
            line.append((rr, cc))
            rr += dr
            cc += dc
        if line and 0 <= rr < SIZE and 0 <= cc < SIZE and grid[rr][cc] == player:
            flips.extend(line)
    return flips


def _all_legal(grid: list[list[str]], player: str) -> dict[tuple[int, int], list[tuple[int, int]]]:
    moves: dict[tuple[int, int], list[tuple[int, int]]] = {}
    for r in range(SIZE):
        for c in range(SIZE):
            flips = _flips_for_move(grid, r, c, player)
            if flips:
                moves[(r, c)] = flips
    return moves


def _apply_one(grid: list[list[str]], r: int, c: int, player: str, flips: list[tuple[int, int]]) -> None:
    grid[r][c] = player
    for fr, fc in flips:
        grid[fr][fc] = player


def _counts(grid: list[list[str]]) -> dict[str, int]:
    b = sum(cell == "B" for row in grid for cell in row)
    w = sum(cell == "W" for row in grid for cell in row)
    return {"B": b, "W": w, "empty": SIZE * SIZE - b - w}


def _winner_of(counts: dict[str, int]) -> str:
    if counts["B"] > counts["W"]:
        return "B"
    if counts["W"] > counts["B"]:
        return "W"
    return "DRAW"


def _resolve_position(
    rows: list[str] | None,
    moves: list[str] | None,
    start_player: str = "B",
) -> tuple[list[list[str]], str, list[dict[str, Any]]]:
    if rows is not None and moves is not None:
        base = _parse_rows(rows)
        replayed = _replay(base, moves, start_player)
        return replayed["grid"], replayed["next_player"], replayed["history"]
    if rows is not None:
        return _parse_rows(rows), start_player, []
    if moves:
        replayed = _replay(_initial_grid(), moves, start_player)
        return replayed["grid"], replayed["next_player"], replayed["history"]
    return _initial_grid(), start_player, []


def _replay(grid: list[list[str]], moves: list[str], start_player: str) -> dict[str, Any]:
    board = _clone(grid)
    current = start_player.upper()
    if current not in {"B", "W"}:
        raise ValueError("start_player must be 'B' or 'W'.")
    history: list[dict[str, Any]] = []
    for idx, raw in enumerate(moves):
        parsed = _parse_move(raw)
        cur_legal = _all_legal(board, current)
        opp_legal = _all_legal(board, _opponent(current))
        if not cur_legal and not opp_legal:
            raise ValueError(f"Game already ended before move {idx} ({raw!r}).")
        if parsed == "PASS":
            if cur_legal:
                raise ValueError(f"Illegal pass at move {idx}: {current} has {len(cur_legal)} legal move(s).")
            history.append({"ply": idx, "player": current, "move": "pass", "flipped": 0})
            current = _opponent(current)
            continue
        if not cur_legal:
            # Implicit forced pass recorded before applying opponent move
            history.append({"ply": idx, "player": current, "move": "pass", "auto": True, "flipped": 0})
            current = _opponent(current)
            cur_legal = opp_legal
        r, c = parsed
        if (r, c) not in cur_legal:
            raise ValueError(f"Illegal move {raw!r} for player {current} at ply {idx}.")
        flips = cur_legal[(r, c)]
        _apply_one(board, r, c, current, flips)
        history.append({
            "ply": idx,
            "player": current,
            "move": _coord_to_alg(r, c),
            "flipped": len(flips),
            "flipped_coords": [_coord_to_alg(fr, fc) for fr, fc in flips],
        })
        nxt = _opponent(current)
        if _all_legal(board, nxt):
            current = nxt
        elif _all_legal(board, current):
            pass  # opponent must pass
        else:
            current = nxt
    cnt = _counts(board)
    b_moves = len(_all_legal(board, "B"))
    w_moves = len(_all_legal(board, "W"))
    game_over = (b_moves == 0 and w_moves == 0)
    return {
        "grid": board,
        "history": history,
        "next_player": None if game_over else current,
        "game_over": game_over,
        "counts": cnt,
        "winner": _winner_of(cnt) if game_over else None,
    }


def legal_moves(
    rows: list[str] | None = None,
    moves: list[str] | None = None,
    player: str = "B",
) -> dict[str, Any]:
    """Enumerate all legal Othello moves and flip details for a player."""
    p = player.upper()
    if p not in {"B", "W"}:
        raise ValueError("player must be 'B' or 'W'.")
    grid, _, _ = _resolve_position(rows, moves, "B")
    found = _all_legal(grid, p)
    opp_found = _all_legal(grid, _opponent(p))
    move_list = [
        {
            "move": _coord_to_alg(r, c),
            "row": r,
            "col": c,
            "flip_count": len(flips),
            "flipped": [_coord_to_alg(fr, fc) for fr, fc in flips],
            "is_corner": (r, c) in CORNERS,
            "is_x_square": (r, c) in X_SQUARES,
        }
        for (r, c), flips in sorted(found.items(), key=lambda kv: (-len(kv[1]), kv[0]))
    ]
    return {
        "player": p,
        "legal_count": len(move_list),
        "must_pass": len(move_list) == 0 and len(opp_found) > 0,
        "game_over": len(move_list) == 0 and len(opp_found) == 0,
        "moves": move_list,
        "counts": _counts(grid),
    }


def apply_moves(
    moves: list[str],
    rows: list[str] | None = None,
    start_player: str = "B",
) -> dict[str, Any]:
    """Replay and adjudicate a sequence of Othello moves."""
    if not isinstance(moves, list):
        raise ValueError("moves must be a list of algebraic coordinates like 'd3'.")
    base = _parse_rows(rows) if rows is not None else _initial_grid()
    res = _replay(base, moves, start_player)
    return {
        "valid": True,
        "plies_played": len(moves),
        "next_player": res["next_player"],
        "game_over": res["game_over"],
        "counts": res["counts"],
        "winner": res["winner"],
        "rows": ["".join(r) for r in res["grid"]],
        "history": res["history"],
    }


def _frontier_count(grid: list[list[str]], player: str) -> int:
    total = 0
    for r in range(SIZE):
        for c in range(SIZE):
            if grid[r][c] != player:
                continue
            for dr, dc in DIRS:
                rr, cc = r + dr, c + dc
                if 0 <= rr < SIZE and 0 <= cc < SIZE and grid[rr][cc] == ".":
                    total += 1
                    break
    return total


def _heuristic_score(grid: list[list[str]], player: str) -> dict[str, Any]:
    opp = _opponent(player)
    cnt = _counts(grid)
    if len(_all_legal(grid, "B")) == 0 and len(_all_legal(grid, "W")) == 0:
        diff = cnt[player] - cnt[opp]
        return {
            "total": diff * 1000,
            "positional": 0,
            "corner_score": 0,
            "mobility_score": 0,
            "frontier_score": 0,
            "disc_diff": diff,
        }
    pos_score = 0
    for r in range(SIZE):
        for c in range(SIZE):
            if grid[r][c] == player:
                pos_score += WEIGHT_MATRIX[r][c]
            elif grid[r][c] == opp:
                pos_score -= WEIGHT_MATRIX[r][c]
    my_corners = sum(1 for r, c in CORNERS if grid[r][c] == player)
    opp_corners = sum(1 for r, c in CORNERS if grid[r][c] == opp)
    corner_score = (my_corners - opp_corners) * 45

    my_mob = len(_all_legal(grid, player))
    opp_mob = len(_all_legal(grid, opp))
    mobility_score = (my_mob - opp_mob) * 12

    my_front = _frontier_count(grid, player)
    opp_front = _frontier_count(grid, opp)
    frontier_score = (opp_front - my_front) * 4

    # Disc parity counts more in the endgame
    disc_weight = 5 if cnt["empty"] <= 14 else 1
    disc_diff = cnt[player] - cnt[opp]
    total = pos_score + corner_score + mobility_score + frontier_score + disc_diff * disc_weight
    return {
        "total": total,
        "positional": pos_score,
        "corner_score": corner_score,
        "mobility_score": mobility_score,
        "frontier_score": frontier_score,
        "disc_diff": disc_diff,
    }


def evaluate_position(
    rows: list[str] | None = None,
    moves: list[str] | None = None,
    player: str | None = None,
    depth: int = 2,
) -> dict[str, Any]:
    """Evaluate position with positional weights, mobility, and alpha-beta lookahead."""
    if not (1 <= depth <= 3):
        raise ValueError("depth must be between 1 and 3.")
    grid, inferred_next, _ = _resolve_position(rows, moves, "B")
    active = player.upper() if player else (inferred_next or "B")
    if active not in {"B", "W"}:
        raise ValueError("player must be 'B' or 'W'.")

    def negamax(board: list[list[str]], d: int, alpha: int, beta: int, tok: str) -> int:
        legal = _all_legal(board, tok)
        if not legal:
            opp = _opponent(tok)
            if not _all_legal(board, opp):
                return _heuristic_score(board, tok)["total"]
            return -negamax(board, d - 1, -beta, -alpha, opp) if d > 0 else _heuristic_score(board, tok)["total"]
        if d == 0:
            return _heuristic_score(board, tok)["total"]
        best = -10 ** 9
        opp = _opponent(tok)
        ordered = sorted(legal.items(), key=lambda kv: WEIGHT_MATRIX[kv[0][0]][kv[0][1]], reverse=True)
        for (r, c), flips in ordered:
            nxt = _clone(board)
            _apply_one(nxt, r, c, tok, flips)
            val = -negamax(nxt, d - 1, -beta, -alpha, opp)
            if val > best:
                best = val
            if val > alpha:
                alpha = val
            if alpha >= beta:
                break
        return best

    static_eval = _heuristic_score(grid, active)
    legal = _all_legal(grid, active)
    move_scores: dict[str, int] = {}
    best_move: str | None = None
    best_val = -10 ** 9
    opp = _opponent(active)
    for (r, c), flips in sorted(legal.items()):
        nxt = _clone(grid)
        _apply_one(nxt, r, c, active, flips)
        val = -negamax(nxt, depth - 1, -10 ** 9, 10 ** 9, opp)
        alg = _coord_to_alg(r, c)
        move_scores[alg] = val
        if val > best_val:
            best_val = val
            best_move = alg
    return {
        "player": active,
        "depth": depth,
        "best_move": best_move,
        "best_score": best_val if best_move else static_eval["total"],
        "static_breakdown": static_eval,
        "move_scores": dict(sorted(move_scores.items(), key=lambda kv: -kv[1])),
        "counts": _counts(grid),
    }


def _render_ascii(grid: list[list[str]], legal_set: set[tuple[int, int]]) -> str:
    lines = ["   " + " ".join(COLS)]
    lines.append("  +" + "--" * SIZE + "+")
    for r in range(SIZE):
        cells = [
            "*" if (r, c) in legal_set and grid[r][c] == "." else grid[r][c]
            for c in range(SIZE)
        ]
        lines.append(f"{r + 1} | " + " ".join(cells) + "|")
    lines.append("  +" + "--" * SIZE + "+")
    return "\n".join(lines)


def _render_svg(grid: list[list[str]], legal_set: set[tuple[int, int]], title: str) -> str:
    cell = 52
    pad = 28
    width = SIZE * cell + pad * 2
    height = SIZE * cell + pad * 2 + 32
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}">',
        f'<rect width="{width}" height="{height}" fill="#111827" rx="10"/>',
        f'<text x="{width // 2}" y="24" text-anchor="middle" fill="#f9fafb" '
        f'font-family="sans-serif" font-size="15" font-weight="bold">{html.escape(title)}</text>',
        f'<rect x="{pad}" y="38" width="{SIZE * cell}" height="{SIZE * cell}" fill="#15803d" stroke="#052e16" stroke-width="3"/>',
    ]
    for i in range(1, SIZE):
        x = pad + i * cell
        y = 38 + i * cell
        parts.append(f'<line x1="{x}" y1="38" x2="{x}" y2="{38 + SIZE * cell}" stroke="#14532d" stroke-width="1"/>')
        parts.append(f'<line x1="{pad}" y1="{y}" x2="{pad + SIZE * cell}" y2="{y}" stroke="#14532d" stroke-width="1"/>')
    for r in range(SIZE):
        for c in range(SIZE):
            cx = pad + c * cell + cell // 2
            cy = 38 + r * cell + cell // 2
            ch = grid[r][c]
            if ch == "B":
                parts.append(f'<circle cx="{cx}" cy="{cy}" r="19" fill="#0f172a" stroke="#475569" stroke-width="2"/>')
            elif ch == "W":
                parts.append(f'<circle cx="{cx}" cy="{cy}" r="19" fill="#f8fafc" stroke="#94a3b8" stroke-width="2"/>')
            elif (r, c) in legal_set:
                parts.append(f'<circle cx="{cx}" cy="{cy}" r="6" fill="#fde047" fill-opacity="0.85"/>')
    for c in range(SIZE):
        cx = pad + c * cell + cell // 2
        parts.append(f'<text x="{cx}" y="{height - 8}" text-anchor="middle" fill="#9ca3af" font-family="monospace" font-size="12">{COLS[c]}</text>')
    for r in range(SIZE):
        cy = 38 + r * cell + cell // 2 + 4
        parts.append(f'<text x="14" y="{cy}" text-anchor="middle" fill="#9ca3af" font-family="monospace" font-size="12">{r + 1}</text>')
    parts.append("</svg>")
    return "\n".join(parts)


def render_board(
    rows: list[str] | None = None,
    moves: list[str] | None = None,
    player: str | None = None,
    show_legal: bool = True,
    format: str = "both",
    title: str = "Othello Position",
) -> dict[str, Any]:
    """Render an 8x8 Othello board as ASCII text, standalone zero-CDN SVG, or both."""
    if format not in {"ascii", "svg", "both"}:
        raise ValueError("format must be 'ascii', 'svg', or 'both'.")
    grid, inferred_next, _ = _resolve_position(rows, moves, "B")
    active = player.upper() if player else (inferred_next or "B")
    legal_set = set(_all_legal(grid, active).keys()) if show_legal and active in {"B", "W"} else set()
    out: dict[str, Any] = {"player": active, "counts": _counts(grid)}
    if format in {"ascii", "both"}:
        out["ascii"] = _render_ascii(grid, legal_set)
    if format in {"svg", "both"}:
        out["svg"] = _render_svg(grid, legal_set, title)
    return out


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if name == "legal_moves":
        return legal_moves(**args)
    if name == "apply_moves":
        return apply_moves(**args)
    if name == "evaluate_position":
        return evaluate_position(**args)
    if name == "render_board":
        return render_board(**args)
    raise ValueError(f"Unknown tool: {name}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Reversi / Othello Rules & Mobility Engine CLI")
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
