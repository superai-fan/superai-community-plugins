"""Pure Python 3.12 stdlib generalized NxN K-in-a-row referee, Misere solver, and renderer."""

from __future__ import annotations

import argparse
import html
import json
from typing import Any

PLUGIN_ID = "superai-tic-tac-toe-nxn"
DIRS = ((0, 1), (1, 0), (1, 1), (1, -1))
WIN_SCORE = 1000

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_board",
        "description": "Validate an NxN K-in-a-row board under standard, Misere, or gravity rules.",
        "inputSchema": {
            "type": "object",
            "required": ["rows"],
            "properties": {
                "rows": {"type": "array", "items": {"type": "string"}},
                "k": {"type": "integer", "minimum": 3, "maximum": 7},
                "misere": {"type": "boolean", "default": False},
                "gravity": {"type": "boolean", "default": False},
            },
        },
    },
    {
        "name": "analyze_threats",
        "description": "Find immediate winning/losing lines, forced blocks, double-threat forks, and safe moves.",
        "inputSchema": {
            "type": "object",
            "required": ["rows"],
            "properties": {
                "rows": {"type": "array", "items": {"type": "string"}},
                "k": {"type": "integer", "minimum": 3, "maximum": 7},
                "player": {"type": "string", "enum": ["X", "O"]},
                "misere": {"type": "boolean", "default": False},
                "gravity": {"type": "boolean", "default": False},
            },
        },
    },
    {
        "name": "solve_best_move",
        "description": "Exact minimax solver for 3x3 (standard & Misere) and depth-bounded alpha-beta search for larger NxN boards.",
        "inputSchema": {
            "type": "object",
            "required": ["rows"],
            "properties": {
                "rows": {"type": "array", "items": {"type": "string"}},
                "k": {"type": "integer", "minimum": 3, "maximum": 7},
                "player": {"type": "string", "enum": ["X", "O"]},
                "misere": {"type": "boolean", "default": False},
                "gravity": {"type": "boolean", "default": False},
                "depth": {"type": "integer", "minimum": 1, "maximum": 6, "default": 3},
            },
        },
    },
    {
        "name": "render_board",
        "description": "Render an NxN K-in-a-row position as ASCII text and/or standalone zero-CDN SVG.",
        "inputSchema": {
            "type": "object",
            "required": ["rows"],
            "properties": {
                "rows": {"type": "array", "items": {"type": "string"}},
                "k": {"type": "integer", "minimum": 3, "maximum": 7},
                "misere": {"type": "boolean", "default": False},
                "gravity": {"type": "boolean", "default": False},
                "format": {"type": "string", "enum": ["ascii", "svg", "both"], "default": "both"},
                "highlight_cell": {"type": "array", "items": {"type": "integer"}},
                "title": {"type": "string", "default": "Tic-Tac-Toe Position"},
            },
        },
    },
]


def _normalize_cell(ch: str) -> str:
    u = ch.upper()
    if u in {".", "_", " "}:
        return "."
    if u in {"X", "1"}:
        return "X"
    if u in {"O", "2"}:
        return "O"
    raise ValueError(f"Unsupported board cell symbol: {ch!r}.")


def _parse_grid(rows: list[str], k: int | None) -> tuple[list[list[str]], int, int]:
    if not isinstance(rows, list) or not (3 <= len(rows) <= 7):
        raise ValueError("rows must be a list of length 3..7.")
    n = len(rows)
    grid: list[list[str]] = []
    for i, rstr in enumerate(rows):
        if len(rstr) != n:
            raise ValueError(f"Board must be square ({n}x{n}); row {i} has length {len(rstr)}.")
        grid.append([_normalize_cell(ch) for ch in rstr])
    win_k = k if k is not None else min(n, 4 if n >= 5 else n)
    if not isinstance(win_k, int) or isinstance(win_k, bool) or not (3 <= win_k <= n):
        raise ValueError(f"k must be an integer between 3 and board size {n}.")
    return grid, n, win_k


def _find_lines(grid: list[list[str]], n: int, k: int) -> dict[str, list[list[list[int]]]]:
    found: dict[str, list[list[list[int]]]] = {"X": [], "O": []}
    for r in range(n):
        for c in range(n):
            tok = grid[r][c]
            if tok == ".":
                continue
            for dr, dc in DIRS:
                er = r + (k - 1) * dr
                ec = c + (k - 1) * dc
                if not (0 <= er < n and 0 <= ec < n):
                    continue
                coords = [[r + t * dr, c + t * dc] for t in range(k)]
                if all(grid[rr][cc] == tok for rr, cc in coords):
                    found[tok].append(coords)
    return found


def _legal_moves(grid: list[list[str]], n: int, gravity: bool) -> list[tuple[int, int]]:
    moves: list[tuple[int, int]] = []
    if gravity:
        for c in range(n):
            for r in range(n - 1, -1, -1):
                if grid[r][c] == ".":
                    moves.append((r, c))
                    break
    else:
        for r in range(n):
            for c in range(n):
                if grid[r][c] == ".":
                    moves.append((r, c))
    return moves


def _gravity_errors(grid: list[list[str]], n: int) -> list[str]:
    issues: list[str] = []
    for c in range(n):
        seen_empty = False
        for r in range(n - 1, -1, -1):
            if grid[r][c] == ".":
                seen_empty = True
            elif seen_empty:
                issues.append(f"Gravity violation: floating '{grid[r][c]}' at ({r}, {c}).")
    return issues


def _creates_k(grid: list[list[str]], n: int, k: int, r: int, c: int, token: str) -> bool:
    for dr, dc in DIRS:
        cnt = 1
        for sign in (1, -1):
            rr, cc = r + sign * dr, c + sign * dc
            while 0 <= rr < n and 0 <= cc < n and grid[rr][cc] == token:
                cnt += 1
                rr += sign * dr
                cc += sign * dc
        if cnt >= k:
            return True
    return False


def validate_board(
    rows: list[str],
    k: int | None = None,
    misere: bool = False,
    gravity: bool = False,
) -> dict[str, Any]:
    """Validate an NxN K-in-a-row position under standard, Misere, or gravity rules."""
    grid, n, win_k = _parse_grid(rows, k)
    x_cnt = sum(cell == "X" for row in grid for cell in row)
    o_cnt = sum(cell == "O" for row in grid for cell in row)
    issues: list[str] = []
    if o_cnt > x_cnt or (x_cnt - o_cnt) > 1:
        issues.append(f"Invalid turn parity: X={x_cnt}, O={o_cnt}.")
    if gravity:
        issues.extend(_gravity_errors(grid, n))

    lines = _find_lines(grid, n, win_k)
    has_x = bool(lines["X"])
    has_o = bool(lines["O"])
    maker: str | None = None
    if has_x and has_o:
        issues.append("Impossible board: both X and O have completed K-in-a-row.")
    elif has_x:
        maker = "X"
    elif has_o:
        maker = "O"

    winner: str | None = None
    if maker in {"X", "O"}:
        winner = ("O" if maker == "X" else "X") if misere else maker

    total = x_cnt + o_cnt
    is_draw = (winner is None and not issues and total == n * n)
    status = "invalid" if issues else (
        "draw" if is_draw else (f"{winner}_wins" if winner else "ongoing")
    )
    winning_line = lines[maker][0] if maker in {"X", "O"} and lines[maker] else []
    next_p = None if (winner or is_draw or issues) else ("X" if x_cnt == o_cnt else "O")
    return {
        "valid": not issues,
        "size": n,
        "k": win_k,
        "misere": misere,
        "gravity": gravity,
        "status": status,
        "line_maker": maker,
        "winner": winner,
        "is_draw": is_draw,
        "counts": {"X": x_cnt, "O": o_cnt, "empty": n * n - total},
        "next_player": next_p,
        "legal_moves": [[r, c] for r, c in _legal_moves(grid, n, gravity)] if status == "ongoing" else [],
        "winning_line": winning_line,
        "issues": issues,
    }


def analyze_threats(
    rows: list[str],
    k: int | None = None,
    player: str | None = None,
    misere: bool = False,
    gravity: bool = False,
) -> dict[str, Any]:
    """Identify immediate K-in-a-row moves, blocks, forks, and safe moves."""
    state = validate_board(rows, k=k, misere=misere, gravity=gravity)
    if not state["valid"]:
        raise ValueError(f"Board is invalid: {'; '.join(state['issues'])}")
    grid, n, win_k = _parse_grid(rows, k)
    if state["status"] != "ongoing":
        return {
            "status": state["status"],
            "misere": misere,
            "immediate_lines": [],
            "must_block": [],
            "fork_moves": [],
            "safe_moves": [],
        }
    active = player.upper() if player else state["next_player"]
    if active not in {"X", "O"}:
        raise ValueError("player must be 'X' or 'O'.")
    opp = "O" if active == "X" else "X"
    legal = _legal_moves(grid, n, gravity)
    immediate_self: list[list[int]] = []
    must_block: list[list[int]] = []
    fork_moves: list[list[int]] = []
    safe_moves: list[list[int]] = []

    for r, c in legal:
        grid[r][c] = active
        self_k = _creates_k(grid, n, win_k, r, c, active)
        if self_k:
            immediate_self.append([r, c])
        else:
            follow_ups = 0
            for rr, cc in _legal_moves(grid, n, gravity):
                grid[rr][cc] = active
                if _creates_k(grid, n, win_k, rr, cc, active):
                    follow_ups += 1
                grid[rr][cc] = "."
            if follow_ups >= 2:
                fork_moves.append([r, c])
            safe_moves.append([r, c])
        grid[r][c] = "."

        grid[r][c] = opp
        if _creates_k(grid, n, win_k, r, c, opp):
            must_block.append([r, c])
        grid[r][c] = "."

    return {
        "status": state["status"],
        "player": active,
        "misere": misere,
        "immediate_wins": [] if misere else immediate_self,
        "self_losing_moves": immediate_self if misere else [],
        "must_block": [] if misere else must_block,
        "fork_moves": fork_moves,
        "safe_moves": safe_moves if misere else [[r, c] for r, c in legal],
    }


def _heuristic_eval(grid: list[list[str]], n: int, k: int, token: str, misere: bool) -> int:
    opp = "O" if token == "X" else "X"
    score = 0
    sign = -1 if misere else 1
    for r in range(n):
        for c in range(n):
            for dr, dc in DIRS:
                er = r + (k - 1) * dr
                ec = c + (k - 1) * dc
                if not (0 <= er < n and 0 <= ec < n):
                    continue
                window = [grid[r + t * dr][c + t * dc] for t in range(k)]
                pc = window.count(token)
                oc = window.count(opp)
                if pc > 0 and oc == 0:
                    score += sign * (pc ** 2) * (10 if pc == k - 1 else 2)
                elif oc > 0 and pc == 0:
                    score -= sign * (oc ** 2) * (12 if oc == k - 1 else 2)
    return score


def solve_best_move(
    rows: list[str],
    k: int | None = None,
    player: str | None = None,
    misere: bool = False,
    gravity: bool = False,
    depth: int = 3,
) -> dict[str, Any]:
    """Solve 3x3 exactly with memoized minimax or larger boards with alpha-beta search."""
    if not (1 <= depth <= 6):
        raise ValueError("depth must be between 1 and 6.")
    state = validate_board(rows, k=k, misere=misere, gravity=gravity)
    if not state["valid"]:
        raise ValueError(f"Board is invalid: {'; '.join(state['issues'])}")
    grid, n, win_k = _parse_grid(rows, k)
    if state["status"] != "ongoing":
        return {
            "status": state["status"],
            "exact": n == 3,
            "best_move": None,
            "best_score": 0,
            "move_scores": {},
            "nodes_visited": 0,
        }
    active = player.upper() if player else state["next_player"]
    if active not in {"X", "O"}:
        raise ValueError("player must be 'X' or 'O'.")
    exact = (n == 3 and win_k == 3)
    max_depth = 9 if exact else depth
    nodes = 0
    memo: dict[tuple[str, str], tuple[int, int]] = {}  # (flag, val): 0=exact, 1=lower, 2=upper

    def negamax(tok: str, rem: int, alpha: int, beta: int) -> int:
        nonlocal nodes
        nodes += 1
        alpha_orig = alpha
        key = (tok, "".join("".join(r) for r in grid))
        if exact and key in memo:
            flag, cached = memo[key]
            if flag == 0:
                return cached
            if flag == 1 and cached > alpha:
                alpha = cached
            elif flag == 2 and cached < beta:
                beta = cached
            if alpha >= beta:
                return cached
        legal = _legal_moves(grid, n, gravity)
        if not legal:
            return 0
        if rem == 0:
            return _heuristic_eval(grid, n, win_k, tok, misere)
        opp = "O" if tok == "X" else "X"
        best = -WIN_SCORE * 2
        for r, c in legal:
            grid[r][c] = tok
            if _creates_k(grid, n, win_k, r, c, tok):
                val = -(WIN_SCORE + rem) if misere else (WIN_SCORE + rem)
            else:
                val = -negamax(opp, rem - 1, -beta, -alpha)
            grid[r][c] = "."
            if val > best:
                best = val
            if val > alpha:
                alpha = val
            if alpha >= beta:
                break
        if exact:
            if best <= alpha_orig:
                memo[key] = (2, best)
            elif best >= beta:
                memo[key] = (1, best)
            else:
                memo[key] = (0, best)
        return best

    opp = "O" if active == "X" else "X"
    move_scores: dict[str, int] = {}
    best_move: list[int] | None = None
    best_val = -WIN_SCORE * 2
    for r, c in _legal_moves(grid, n, gravity):
        grid[r][c] = active
        if _creates_k(grid, n, win_k, r, c, active):
            val = -(WIN_SCORE + max_depth) if misere else (WIN_SCORE + max_depth)
        else:
            val = -negamax(opp, max_depth - 1, -WIN_SCORE * 2, WIN_SCORE * 2)
        grid[r][c] = "."
        move_scores[f"{r},{c}"] = val
        if val > best_val:
            best_val = val
            best_move = [r, c]
    outcome = "draw"
    if best_val >= WIN_SCORE:
        outcome = f"{active}_forced_win"
    elif best_val <= -WIN_SCORE:
        outcome = f"{opp}_forced_win"
    return {
        "player": active,
        "exact": exact,
        "misere": misere,
        "best_move": best_move,
        "best_score": best_val,
        "projected_outcome": outcome if exact else "heuristic",
        "move_scores": dict(sorted(move_scores.items(), key=lambda kv: -kv[1])),
        "nodes_visited": nodes,
    }


def _render_ascii(grid: list[list[str]], n: int, win_set: set[tuple[int, int]], highlight: tuple[int, int] | None) -> str:
    lines = ["   " + " ".join(str(c) for c in range(n))]
    lines.append("  +" + "--" * n + "+")
    for r in range(n):
        row_cells = []
        for c in range(n):
            ch = grid[r][c]
            if (r, c) in win_set:
                row_cells.append(ch.lower())
            elif highlight == (r, c) and ch == ".":
                row_cells.append("*")
            else:
                row_cells.append(ch)
        lines.append(f"{r} | " + " ".join(row_cells) + "|")
    lines.append("  +" + "--" * n + "+")
    return "\n".join(lines)


def _render_svg(grid: list[list[str]], n: int, win_set: set[tuple[int, int]], highlight: tuple[int, int] | None, title: str) -> str:
    cell = 64
    pad = 20
    w = n * cell + pad * 2
    h = n * cell + pad * 2 + 34
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}">',
        f'<rect width="{w}" height="{h}" fill="#0f172a" rx="10"/>',
        f'<text x="{w // 2}" y="24" text-anchor="middle" fill="#f8fafc" font-family="sans-serif" font-size="14" font-weight="bold">{html.escape(title)}</text>',
        f'<rect x="{pad}" y="38" width="{n * cell}" height="{n * cell}" fill="#1e293b" rx="6"/>',
    ]
    for i in range(1, n):
        x = pad + i * cell
        y = 38 + i * cell
        parts.append(f'<line x1="{x}" y1="38" x2="{x}" y2="{38 + n * cell}" stroke="#475569" stroke-width="2"/>')
        parts.append(f'<line x1="{pad}" y1="{y}" x2="{pad + n * cell}" y2="{y}" stroke="#475569" stroke-width="2"/>')
    for r in range(n):
        for c in range(n):
            cx = pad + c * cell + cell // 2
            cy = 38 + r * cell + cell // 2
            if (r, c) in win_set:
                parts.append(f'<rect x="{pad + c * cell + 3}" y="{38 + r * cell + 3}" width="{cell - 6}" height="{cell - 6}" fill="#14532d" rx="4"/>')
            elif highlight == (r, c):
                parts.append(f'<rect x="{pad + c * cell + 3}" y="{38 + r * cell + 3}" width="{cell - 6}" height="{cell - 6}" fill="none" stroke="#38bdf8" stroke-width="3" rx="4"/>')
            ch = grid[r][c]
            if ch == "X":
                parts.append(f'<line x1="{cx - 16}" y1="{cy - 16}" x2="{cx + 16}" y2="{cy + 16}" stroke="#f43f5e" stroke-width="5" stroke-linecap="round"/>')
                parts.append(f'<line x1="{cx + 16}" y1="{cy - 16}" x2="{cx - 16}" y2="{cy + 16}" stroke="#f43f5e" stroke-width="5" stroke-linecap="round"/>')
            elif ch == "O":
                parts.append(f'<circle cx="{cx}" cy="{cy}" r="18" fill="none" stroke="#38bdf8" stroke-width="5"/>')
    parts.append("</svg>")
    return "\n".join(parts)


def render_board(
    rows: list[str],
    k: int | None = None,
    misere: bool = False,
    gravity: bool = False,
    format: str = "both",
    highlight_cell: list[int] | None = None,
    title: str = "Tic-Tac-Toe Position",
) -> dict[str, Any]:
    """Render an NxN board as ASCII text, standalone zero-CDN SVG, or both."""
    if format not in {"ascii", "svg", "both"}:
        raise ValueError("format must be 'ascii', 'svg', or 'both'.")
    state = validate_board(rows, k=k, misere=misere, gravity=gravity)
    grid, n, _ = _parse_grid(rows, k)
    win_set = {(coord[0], coord[1]) for coord in state["winning_line"]}
    hl = (highlight_cell[0], highlight_cell[1]) if highlight_cell and len(highlight_cell) == 2 else None
    out: dict[str, Any] = {"status": state["status"], "winner": state["winner"]}
    if format in {"ascii", "both"}:
        out["ascii"] = _render_ascii(grid, n, win_set, hl)
    if format in {"svg", "both"}:
        out["svg"] = _render_svg(grid, n, win_set, hl, title)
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
    parser = argparse.ArgumentParser(description="Generalized N×N K-in-a-Row & Gravity Lab CLI")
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
