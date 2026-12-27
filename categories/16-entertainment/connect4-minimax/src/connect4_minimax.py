"""Pure Python 3.12 stdlib Connect-Four referee, threat analyzer, solver, and renderer."""

from __future__ import annotations

import argparse
import html
import json
from typing import Any

PLUGIN_ID = "superai-connect4-minimax"
ROWS = 6
COLS = 7
CENTER_COL = 3
CONNECT = 4
ORDER_COLS = (3, 2, 4, 1, 5, 0, 6)
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
WIN_SCORE = 100000

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_board",
        "description": "Validate a 6x7 Connect-Four grid or move sequence for gravity, turn parity, and winning lines.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rows": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Optional 6 strings of length 7 using '.', 'X', 'O' from top row to bottom row.",
                },
                "moves": {
                    "type": "array",
                    "items": {"type": "integer"},
                    "description": "Optional chronological list of dropped column indices.",
                },
                "one_indexed": {
                    "type": "boolean",
                    "default": False,
                    "description": "Set true when moves use columns 1..7 instead of 0..6.",
                },
            },
        },
    },
    {
        "name": "analyze_threats",
        "description": "Analyze immediate wins, forced blocks, double-threat forks, unsafe drops, and row parity threats.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rows": {"type": "array", "items": {"type": "string"}},
                "moves": {"type": "array", "items": {"type": "integer"}},
                "one_indexed": {"type": "boolean", "default": False},
                "player": {"type": "string", "enum": ["X", "O"]},
            },
        },
    },
    {
        "name": "solve_best_move",
        "description": "Compute best Connect-Four column via depth-bounded alpha-beta minimax search with principal variation.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rows": {"type": "array", "items": {"type": "string"}},
                "moves": {"type": "array", "items": {"type": "integer"}},
                "one_indexed": {"type": "boolean", "default": False},
                "player": {"type": "string", "enum": ["X", "O"]},
                "depth": {"type": "integer", "minimum": 1, "maximum": 7, "default": 5},
            },
        },
    },
    {
        "name": "render_board",
        "description": "Render a Connect-Four board as ASCII text and/or standalone zero-CDN SVG graphic.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rows": {"type": "array", "items": {"type": "string"}},
                "moves": {"type": "array", "items": {"type": "integer"}},
                "one_indexed": {"type": "boolean", "default": False},
                "format": {"type": "string", "enum": ["ascii", "svg", "both"], "default": "both"},
                "highlight_col": {"type": "integer", "minimum": 0, "maximum": 6},
                "title": {"type": "string", "default": "Connect-Four Position"},
            },
        },
    },
]


def _empty_grid() -> list[list[str]]:
    return [["." for _ in range(COLS)] for _ in range(ROWS)]


def _clone_grid(grid: list[list[str]]) -> list[list[str]]:
    return [row[:] for row in grid]


def _normalize_cell(ch: str) -> str:
    upper = ch.upper()
    if upper in {".", "_", " ", "0"}:
        return "."
    if upper in {"X", "R", "1"}:
        return "X"
    if upper in {"O", "Y", "2"}:
        return "O"
    raise ValueError(f"Unsupported board cell symbol: {ch!r}")


def _drop_row(grid: list[list[str]], col: int) -> int | None:
    if not (0 <= col < COLS):
        return None
    for r in range(ROWS - 1, -1, -1):
        if grid[r][col] == ".":
            return r
    return None


def _build_grid_from_inputs(
    rows: list[str] | None = None,
    moves: list[int] | None = None,
    one_indexed: bool = False,
) -> tuple[list[list[str]], list[str], tuple[int, int] | None]:
    errors: list[str] = []
    last_move: tuple[int, int] | None = None
    if rows is not None and moves is not None:
        raise ValueError("Provide either 'rows' or 'moves', not both.")
    if rows is not None:
        if len(rows) != ROWS:
            raise ValueError(f"Expected exactly {ROWS} rows, got {len(rows)}.")
        grid = []
        for r_idx, row_str in enumerate(rows):
            if len(row_str) != COLS:
                raise ValueError(f"Row {r_idx} must have length {COLS}, got {len(row_str)}.")
            grid.append([_normalize_cell(ch) for ch in row_str])
        return grid, errors, last_move
    grid = _empty_grid()
    if moves:
        for idx, raw_col in enumerate(moves):
            col = raw_col - 1 if one_indexed else raw_col
            if not isinstance(raw_col, int) or isinstance(raw_col, bool):
                raise ValueError(f"Move {idx} must be an integer column.")
            if not (0 <= col < COLS):
                label = "1..7" if one_indexed else "0..6"
                raise ValueError(f"Move {idx} column {raw_col} out of range ({label}).")
            r = _drop_row(grid, col)
            if r is None:
                errors.append(f"Move {idx} drops into full column {raw_col}.")
                continue
            token = "X" if idx % 2 == 0 else "O"
            grid[r][col] = token
            last_move = (r, col)
    return grid, errors, last_move


def _find_winning_lines(grid: list[list[str]]) -> dict[str, list[list[list[int]]]]:
    found: dict[str, list[list[list[int]]]] = {"X": [], "O": []}
    for r in range(ROWS):
        for c in range(COLS):
            token = grid[r][c]
            if token == ".":
                continue
            for dr, dc in DIRECTIONS:
                end_r = r + (CONNECT - 1) * dr
                end_c = c + (CONNECT - 1) * dc
                if not (0 <= end_r < ROWS and 0 <= end_c < COLS):
                    continue
                coords = [[r + k * dr, c + k * dc] for k in range(CONNECT)]
                if all(grid[rr][cc] == token for rr, cc in coords):
                    found[token].append(coords)
    return found


def _count_discs(grid: list[list[str]]) -> tuple[int, int]:
    x_count = sum(cell == "X" for row in grid for cell in row)
    o_count = sum(cell == "O" for row in grid for cell in row)
    return x_count, o_count


def _gravity_issues(grid: list[list[str]]) -> list[str]:
    issues: list[str] = []
    for c in range(COLS):
        seen_empty = False
        for r in range(ROWS - 1, -1, -1):
            if grid[r][c] == ".":
                seen_empty = True
            elif seen_empty:
                issues.append(f"Floating disc '{grid[r][c]}' at row {r}, col {c}.")
    return issues


def _winner_from_lines(lines: dict[str, list[list[list[int]]]]) -> str | None:
    has_x = bool(lines["X"])
    has_o = bool(lines["O"])
    if has_x and has_o:
        return "BOTH"
    if has_x:
        return "X"
    if has_o:
        return "O"
    return None


def _next_player(x_count: int, o_count: int) -> str:
    return "X" if x_count == o_count else "O"


def _legal_columns(grid: list[list[str]]) -> list[int]:
    return [c for c in ORDER_COLS if grid[0][c] == "."]


def validate_board(
    rows: list[str] | None = None,
    moves: list[int] | None = None,
    one_indexed: bool = False,
) -> dict[str, Any]:
    """Validate a 6x7 Connect-Four position for legality, gravity, parity, and winner."""
    grid, move_errors, last_move = _build_grid_from_inputs(rows, moves, one_indexed)
    issues = list(move_errors)
    issues.extend(_gravity_issues(grid))
    x_count, o_count = _count_discs(grid)
    if o_count > x_count or (x_count - o_count) > 1:
        issues.append(f"Invalid turn parity: X={x_count}, O={o_count}.")
    lines = _find_winning_lines(grid)
    winner = _winner_from_lines(lines)
    if winner == "BOTH":
        issues.append("Impossible position: both X and O have connected four.")
    elif winner == "X" and x_count == o_count:
        issues.append("Impossible position: X won, yet O played an extra disc.")
    elif winner == "O" and x_count > o_count:
        issues.append("Impossible position: O won, yet X played an extra disc.")
    total = x_count + o_count
    is_draw = winner is None and total == ROWS * COLS
    status = "invalid" if issues else (
        "draw" if is_draw else (f"{winner}_wins" if winner in {"X", "O"} else "ongoing")
    )
    winning_line = (
        lines[winner][0] if winner in {"X", "O"} and lines[winner] else []
    )
    return {
        "valid": not issues,
        "status": status,
        "winner": None if winner == "BOTH" else winner,
        "is_draw": is_draw,
        "counts": {"X": x_count, "O": o_count, "total": total},
        "next_player": None if (winner is not None or is_draw) else _next_player(x_count, o_count),
        "legal_columns": sorted(_legal_columns(grid)) if winner is None and not is_draw else [],
        "winning_line": winning_line,
        "last_move": list(last_move) if last_move else None,
        "issues": issues,
        "rows": ["".join(row) for row in grid],
    }


def _creates_win_at(grid: list[list[str]], r: int, c: int, token: str) -> bool:
    for dr, dc in DIRECTIONS:
        count = 1
        for sign in (1, -1):
            rr, cc = r + sign * dr, c + sign * dc
            while 0 <= rr < ROWS and 0 <= cc < COLS and grid[rr][cc] == token:
                count += 1
                rr += sign * dr
                cc += sign * dc
        if count >= CONNECT:
            return True
    return False


def _immediate_winning_cols(grid: list[list[str]], token: str) -> list[int]:
    wins: list[int] = []
    for c in range(COLS):
        r = _drop_row(grid, c)
        if r is not None and _creates_win_at(grid, r, c, token):
            wins.append(c)
    return wins


def _collect_potential_threats(grid: list[list[str]], token: str) -> list[dict[str, Any]]:
    threats: list[dict[str, Any]] = []
    for r in range(ROWS):
        for c in range(COLS):
            if grid[r][c] != ".":
                continue
            if _creates_win_at(grid, r, c, token):
                # Bottom row (index 5) is row 1 in parity terms (odd for X).
                human_row = ROWS - r
                parity = "odd" if human_row % 2 == 1 else "even"
                playable_now = (r == ROWS - 1) or (grid[r + 1][c] != ".")
                threats.append({
                    "row": r,
                    "col": c,
                    "human_row": human_row,
                    "parity": parity,
                    "playable_now": playable_now,
                })
    return threats


def analyze_threats(
    rows: list[str] | None = None,
    moves: list[int] | None = None,
    one_indexed: bool = False,
    player: str | None = None,
) -> dict[str, Any]:
    """Identify immediate winning moves, forced blocks, forks, unsafe drops, and threats."""
    state = validate_board(rows, moves, one_indexed)
    if not state["valid"]:
        raise ValueError(f"Board is invalid: {'; '.join(state['issues'])}")
    grid = [list(r) for r in state["rows"]]
    if state["winner"] or state["is_draw"]:
        return {
            "status": state["status"],
            "player": player,
            "immediate_wins": [],
            "must_block": [],
            "fork_moves": [],
            "unsafe_columns": [],
            "player_threats": [],
            "opponent_threats": [],
        }
    active = player.upper() if player else state["next_player"]
    if active not in {"X", "O"}:
        raise ValueError("player must be 'X' or 'O'.")
    opp = "O" if active == "X" else "X"
    immediate_wins = _immediate_winning_cols(grid, active)
    must_block = _immediate_winning_cols(grid, opp)
    fork_moves: list[int] = []
    unsafe_columns: list[int] = []
    for c in range(COLS):
        r = _drop_row(grid, c)
        if r is None:
            continue
        grid[r][c] = active
        if not _creates_win_at(grid, r, c, active):
            follow_wins = _immediate_winning_cols(grid, active)
            if len(follow_wins) >= 2:
                fork_moves.append(c)
            if r > 0 and _creates_win_at(grid, r - 1, c, opp):
                unsafe_columns.append(c)
        grid[r][c] = "."
    return {
        "status": state["status"],
        "player": active,
        "opponent": opp,
        "immediate_wins": immediate_wins,
        "must_block": must_block,
        "fork_moves": fork_moves,
        "unsafe_columns": unsafe_columns,
        "player_threats": _collect_potential_threats(grid, active),
        "opponent_threats": _collect_potential_threats(grid, opp),
    }


def _score_window(window: list[str], player: str, opp: str) -> int:
    p_cnt = window.count(player)
    o_cnt = window.count(opp)
    e_cnt = window.count(".")
    if p_cnt == 4:
        return 1000
    if o_cnt == 4:
        return -1000
    if p_cnt == 3 and e_cnt == 1:
        return 50
    if p_cnt == 2 and e_cnt == 2:
        return 10
    if o_cnt == 3 and e_cnt == 1:
        return -65
    if o_cnt == 2 and e_cnt == 2:
        return -8
    return 0


def _evaluate_board(grid: list[list[str]], player: str) -> int:
    opp = "O" if player == "X" else "X"
    score = 0
    center_col = [grid[r][CENTER_COL] for r in range(ROWS)]
    score += center_col.count(player) * 6 - center_col.count(opp) * 6
    for r in range(ROWS):
        row = grid[r]
        for c in range(COLS - CONNECT + 1):
            score += _score_window(row[c : c + CONNECT], player, opp)
    for c in range(COLS):
        col = [grid[r][c] for r in range(ROWS)]
        for r in range(ROWS - CONNECT + 1):
            score += _score_window(col[r : r + CONNECT], player, opp)
    for r in range(ROWS - CONNECT + 1):
        for c in range(COLS - CONNECT + 1):
            diag_down = [grid[r + k][c + k] for k in range(CONNECT)]
            diag_up = [grid[r + CONNECT - 1 - k][c + k] for k in range(CONNECT)]
            score += _score_window(diag_down, player, opp)
            score += _score_window(diag_up, player, opp)
    return score


def _grid_key(grid: list[list[str]], token: str) -> str:
    return token + "".join("".join(row) for row in grid)


def solve_best_move(
    rows: list[str] | None = None,
    moves: list[int] | None = None,
    one_indexed: bool = False,
    player: str | None = None,
    depth: int = 5,
) -> dict[str, Any]:
    """Run depth-bounded alpha-beta minimax search and return best column and PV."""
    if not isinstance(depth, int) or isinstance(depth, bool) or not (1 <= depth <= 7):
        raise ValueError("depth must be an integer between 1 and 7.")
    state = validate_board(rows, moves, one_indexed)
    if not state["valid"]:
        raise ValueError(f"Board is invalid: {'; '.join(state['issues'])}")
    if state["winner"] or state["is_draw"]:
        return {
            "best_column": None,
            "best_score": 0,
            "depth": depth,
            "status": state["status"],
            "column_scores": {},
            "principal_variation": [],
            "nodes_visited": 0,
        }
    active = player.upper() if player else state["next_player"]
    if active not in {"X", "O"}:
        raise ValueError("player must be 'X' or 'O'.")
    grid = [list(r) for r in state["rows"]]
    nodes = 0
    cache: dict[tuple[str, int], tuple[int, list[int]]] = {}

    def negamax(d: int, alpha: int, beta: int, token: str) -> tuple[int, list[int]]:
        nonlocal nodes
        nodes += 1
        key = (_grid_key(grid, token), d)
        if key in cache and alpha <= -WIN_SCORE and beta >= WIN_SCORE:
            return cache[key]
        legal = _legal_columns(grid)
        if not legal:
            return 0, []
        # Fast immediate win cutoff
        for c in legal:
            r = _drop_row(grid, c)
            if r is not None and _creates_win_at(grid, r, c, token):
                return WIN_SCORE + d, [c]
        if d == 0:
            return _evaluate_board(grid, token), []
        opp = "O" if token == "X" else "X"
        best_val = -WIN_SCORE * 2
        best_pv: list[int] = []
        for c in legal:
            r = _drop_row(grid, c)
            assert r is not None
            grid[r][c] = token
            child_val, child_pv = negamax(d - 1, -beta, -alpha, opp)
            val = -child_val
            grid[r][c] = "."
            if val > best_val:
                best_val = val
                best_pv = [c] + child_pv
            if val > alpha:
                alpha = val
            if alpha >= beta:
                break
        if d <= 4:
            cache[key] = (best_val, best_pv)
        return best_val, best_pv

    column_scores: dict[str, int] = {}
    best_col: int | None = None
    best_score = -WIN_SCORE * 2
    best_pv: list[int] = []
    opp = "O" if active == "X" else "X"
    for c in _legal_columns(grid):
        r = _drop_row(grid, c)
        assert r is not None
        grid[r][c] = active
        if _creates_win_at(grid, r, c, active):
            val, pv = WIN_SCORE + depth, [c]
        else:
            child_val, child_pv = negamax(depth - 1, -WIN_SCORE * 2, WIN_SCORE * 2, opp)
            val, pv = -child_val, [c] + child_pv
        grid[r][c] = "."
        column_scores[str(c)] = val
        if val > best_score:
            best_score = val
            best_col = c
            best_pv = pv
    return {
        "player": active,
        "depth": depth,
        "best_column": best_col,
        "best_score": best_score,
        "forced_win": best_score >= WIN_SCORE,
        "forced_loss": best_score <= -WIN_SCORE,
        "column_scores": dict(sorted(column_scores.items(), key=lambda kv: int(kv[0]))),
        "principal_variation": best_pv,
        "nodes_visited": nodes,
    }


def _render_ascii(
    grid: list[list[str]],
    winning_set: set[tuple[int, int]],
    highlight_col: int | None,
) -> str:
    header = "  " + " ".join(f"{c}*" if c == highlight_col else f"{c} " for c in range(COLS))
    lines = [header.rstrip(), " +" + "--" * COLS + "+"]
    for r in range(ROWS):
        cells = []
        for c in range(COLS):
            ch = grid[r][c]
            if (r, c) in winning_set:
                cells.append(ch.lower() if ch != "." else ch)
            else:
                cells.append(ch)
        lines.append(f"{r}| " + " ".join(cells) + "|")
    lines.append(" +" + "--" * COLS + "+")
    return "\n".join(lines)


def _render_svg(
    grid: list[list[str]],
    winning_set: set[tuple[int, int]],
    highlight_col: int | None,
    title: str,
) -> str:
    cell = 64
    pad = 24
    width = COLS * cell + pad * 2
    height = ROWS * cell + pad * 2 + 44
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}">',
        f'<rect width="{width}" height="{height}" fill="#0f172a" rx="12"/>',
        f'<text x="{width // 2}" y="28" text-anchor="middle" fill="#f8fafc" '
        f'font-family="sans-serif" font-size="16" font-weight="bold">{html.escape(title)}</text>',
        f'<rect x="{pad}" y="44" width="{COLS * cell}" height="{ROWS * cell}" rx="12" fill="#1d4ed8"/>',
    ]
    if highlight_col is not None and 0 <= highlight_col < COLS:
        hx = pad + highlight_col * cell + 2
        parts.append(
            f'<rect x="{hx}" y="46" width="{cell - 4}" height="{ROWS * cell - 4}" '
            f'rx="8" fill="none" stroke="#38bdf8" stroke-width="3" stroke-dasharray="6,4"/>'
        )
    for r in range(ROWS):
        for c in range(COLS):
            cx = pad + c * cell + cell // 2
            cy = 44 + r * cell + cell // 2
            ch = grid[r][c]
            fill = "#0f172a" if ch == "." else ("#ef4444" if ch == "X" else "#facc15")
            stroke = "#22c55e" if (r, c) in winning_set else "#1e3a8a"
            sw = 5 if (r, c) in winning_set else 2
            parts.append(
                f'<circle cx="{cx}" cy="{cy}" r="24" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"/>'
            )
    for c in range(COLS):
        cx = pad + c * cell + cell // 2
        parts.append(
            f'<text x="{cx}" y="{height - 10}" text-anchor="middle" fill="#94a3b8" '
            f'font-family="monospace" font-size="13">{c}</text>'
        )
    parts.append("</svg>")
    return "\n".join(parts)


def render_board(
    rows: list[str] | None = None,
    moves: list[int] | None = None,
    one_indexed: bool = False,
    format: str = "both",
    highlight_col: int | None = None,
    title: str = "Connect-Four Position",
) -> dict[str, Any]:
    """Render a Connect-Four board as ASCII text, standalone zero-CDN SVG, or both."""
    if format not in {"ascii", "svg", "both"}:
        raise ValueError("format must be 'ascii', 'svg', or 'both'.")
    state = validate_board(rows, moves, one_indexed)
    grid = [list(r) for r in state["rows"]]
    win_set = {(coord[0], coord[1]) for coord in state["winning_line"]}
    out: dict[str, Any] = {"status": state["status"], "valid": state["valid"], "winner": state["winner"]}
    if format in {"ascii", "both"}:
        out["ascii"] = _render_ascii(grid, win_set, highlight_col)
    if format in {"svg", "both"}:
        out["svg"] = _render_svg(grid, win_set, highlight_col, title)
    return out


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if name == "validate_board":
        return validate_board(**args)
    if name == "analyze_threats":
        return analyze_threats(**args)
    if name == "solve_best_move":
        return solve_best_move(**args)
    if name == "render_board":
        return render_board(**args)
    raise ValueError(f"Unknown tool: {name}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Connect-Four Board Referee & AI Solver CLI")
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
