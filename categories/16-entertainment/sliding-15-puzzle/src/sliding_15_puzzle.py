"""Pure-Python 3x3/4x4 sliding N-puzzle solvability checker, Linear-Conflict A* solver, and generator."""

from __future__ import annotations

import argparse
import heapq
import json
import math
import random
import sys
from typing import Any

PLUGIN_ID = "superai-sliding-15-puzzle"

# Blank movement deltas: U/D/L/R moves the empty tile (0).
BLANK_MOVES = {
    "U": (-1, 0),
    "D": (1, 0),
    "L": (0, -1),
    "R": (0, 1),
}
OPPOSITE = {"U": "D", "D": "U", "L": "R", "R": "L"}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "check_puzzle_solvability",
        "description": "Compute inversion count, parity solvability, Manhattan distance, and linear conflicts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tiles": {"type": "array", "items": {"type": "integer"}, "description": "Flat row-major tiles (length 9 or 16, 0 is blank)."},
            },
            "required": ["tiles"],
        },
    },
    {
        "name": "solve_sliding_puzzle",
        "description": "Find an optimal shortest move sequence using Manhattan + Linear-Conflict A* search.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tiles": {"type": "array", "items": {"type": "integer"}},
                "max_nodes": {"type": "integer", "description": "Expansion node cap (default 40000)."},
            },
            "required": ["tiles"],
        },
    },
    {
        "name": "generate_sliding_puzzle",
        "description": "Generate a guaranteed-solvable seeded 3x3 or 4x4 sliding puzzle.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "size": {"type": "integer", "enum": [3, 4], "description": "Board dimension (default 3)."},
                "scramble_steps": {"type": "integer", "description": "Number of random legal slides (default 20)."},
                "seed": {"type": "integer", "description": "Random seed (default 42)."},
            },
        },
    },
    {
        "name": "replay_sliding_moves",
        "description": "Replay a blank-move string (U/D/L/R) on a puzzle board and render the resulting state.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tiles": {"type": "array", "items": {"type": "integer"}},
                "moves": {"type": "string", "description": "Move string of U/D/L/R characters."},
            },
            "required": ["tiles", "moves"],
        },
    },
]


def _validate_tiles(tiles: list[int] | tuple[int, ...]) -> tuple[tuple[int, ...], int]:
    arr = tuple(int(t) for t in tiles)
    size = int(math.isqrt(len(arr)))
    if size * size != len(arr) or size not in (2, 3, 4):
        raise ValueError(f"tiles length must be 4, 9, or 16; got {len(arr)}.")
    if set(arr) != set(range(len(arr))):
        raise ValueError(f"tiles must contain exact permutation 0..{len(arr) - 1}.")
    return arr, size


def _inversions(arr: tuple[int, ...]) -> int:
    nonzero = [x for x in arr if x != 0]
    inv = 0
    for i in range(len(nonzero)):
        for j in range(i + 1, len(nonzero)):
            if nonzero[i] > nonzero[j]:
                inv += 1
    return inv


def _manhattan_and_linear(arr: tuple[int, ...], size: int) -> tuple[int, int]:
    manhattan = 0
    for idx, val in enumerate(arr):
        if val == 0:
            continue
        tr, tc = divmod(val - 1, size)
        r, c = divmod(idx, size)
        manhattan += abs(r - tr) + abs(c - tc)

    conflicts = 0
    # Row conflicts.
    for r in range(size):
        row_goals = []
        for c in range(size):
            val = arr[r * size + c]
            if val != 0 and (val - 1) // size == r:
                row_goals.append((val - 1) % size)
        for i in range(len(row_goals)):
            for j in range(i + 1, len(row_goals)):
                if row_goals[i] > row_goals[j]:
                    conflicts += 1
    # Column conflicts.
    for c in range(size):
        col_goals = []
        for r in range(size):
            val = arr[r * size + c]
            if val != 0 and (val - 1) % size == c:
                col_goals.append((val - 1) // size)
        for i in range(len(col_goals)):
            for j in range(i + 1, len(col_goals)):
                if col_goals[i] > col_goals[j]:
                    conflicts += 1
    return manhattan, conflicts


def _render_board(arr: tuple[int, ...], size: int) -> str:
    w = 2 if size >= 4 else 1
    sep = "+" + "+".join("-" * (w + 2) for _ in range(size)) + "+"
    lines = [sep]
    for r in range(size):
        cells = []
        for c in range(size):
            val = arr[r * size + c]
            cells.append(" " * w if val == 0 else f"{val:>{w}}")
        lines.append("|" + "|".join(f" {cell} " for cell in cells) + "|")
        lines.append(sep)
    return "\n".join(lines)


def check_puzzle_solvability(tiles: list[int]) -> dict[str, Any]:
    """Check inversion-parity solvability and heuristic distances for an N-puzzle."""
    arr, size = _validate_tiles(tiles)
    inv = _inversions(arr)
    blank_row = arr.index(0) // size
    blank_from_bottom = size - blank_row
    if size % 2 == 1:
        solvable = inv % 2 == 0
    else:
        solvable = ((inv + blank_from_bottom) % 2 == 1)
    manh, lin_conf = _manhattan_and_linear(arr, size)
    goal = tuple(list(range(1, size * size)) + [0])
    return {
        "size": size,
        "solvable": solvable,
        "already_solved": arr == goal,
        "inversions": inv,
        "blank_row_from_bottom": blank_from_bottom,
        "manhattan_distance": manh,
        "linear_conflicts": lin_conf,
        "heuristic_lower_bound": manh + 2 * lin_conf,
        "board": _render_board(arr, size),
    }


def solve_sliding_puzzle(tiles: list[int], max_nodes: int = 40000) -> dict[str, Any]:
    """Solve an N-puzzle optimally using A* with Manhattan + Linear-Conflict heuristic."""
    info = check_puzzle_solvability(tiles)
    if not info["solvable"]:
        return {"solved": False, "solvable": False, "moves": "", "step_count": None, "nodes_expanded": 0}
    if max_nodes < 10 or max_nodes > 300000:
        raise ValueError("max_nodes must be between 10 and 300000.")

    start, size = _validate_tiles(tiles)
    goal = tuple(list(range(1, size * size)) + [0])
    if start == goal:
        return {"solved": True, "solvable": True, "moves": "", "step_count": 0, "nodes_expanded": 0, "final_board": _render_board(goal, size)}

    m0, lc0 = _manhattan_and_linear(start, size)
    heap: list[tuple[int, int, tuple[int, ...], str]] = [(m0 + 2 * lc0, 0, start, "")]
    best_g: dict[tuple[int, ...], int] = {start: 0}
    expanded = 0

    while heap and expanded < max_nodes:
        _, g_cost, state, path = heapq.heappop(heap)
        if g_cost > best_g.get(state, 10**9):
            continue
        expanded += 1
        zero_idx = state.index(0)
        zr, zc = divmod(zero_idx, size)
        prev_move = path[-1] if path else None
        for mchar, (dr, dc) in BLANK_MOVES.items():
            if prev_move and mchar == OPPOSITE[prev_move]:
                continue
            nr, nc = zr + dr, zc + dc
            if not (0 <= nr < size and 0 <= nc < size):
                continue
            n_idx = nr * size + nc
            lst = list(state)
            lst[zero_idx], lst[n_idx] = lst[n_idx], lst[zero_idx]
            nxt = tuple(lst)
            if nxt == goal:
                sol_moves = path + mchar
                return {
                    "solved": True,
                    "solvable": True,
                    "moves": sol_moves,
                    "step_count": len(sol_moves),
                    "nodes_expanded": expanded,
                    "final_board": _render_board(goal, size),
                }
            nxt_g = g_cost + 1
            if nxt_g < best_g.get(nxt, 10**9):
                best_g[nxt] = nxt_g
                mm, ll = _manhattan_and_linear(nxt, size)
                heapq.heappush(heap, (nxt_g + mm + 2 * ll, nxt_g, nxt, path + mchar))

    return {
        "solved": False,
        "solvable": True,
        "moves": "",
        "step_count": None,
        "nodes_expanded": expanded,
        "limit_reached": expanded >= max_nodes,
    }


def generate_sliding_puzzle(
    size: int = 3,
    scramble_steps: int = 20,
    seed: int = 42,
) -> dict[str, Any]:
    """Generate a guaranteed-solvable seeded N-puzzle by applying random valid moves."""
    if size not in (3, 4):
        raise ValueError("size must be 3 or 4.")
    if scramble_steps < 1 or scramble_steps > 200:
        raise ValueError("scramble_steps must be between 1 and 200.")
    rng = random.Random(seed)
    state = list(range(1, size * size)) + [0]
    last_move: str | None = None
    scramble_moves: list[str] = []

    for _ in range(scramble_steps):
        zi = state.index(0)
        zr, zc = divmod(zi, size)
        options = []
        for mchar, (dr, dc) in BLANK_MOVES.items():
            if last_move and mchar == OPPOSITE[last_move]:
                continue
            nr, nc = zr + dr, zc + dc
            if 0 <= nr < size and 0 <= nc < size:
                options.append((mchar, nr * size + nc))
        chosen_move, ni = rng.choice(options)
        state[zi], state[ni] = state[ni], state[zi]
        scramble_moves.append(chosen_move)
        last_move = chosen_move

    check = check_puzzle_solvability(state)
    return {
        "size": size,
        "seed": seed,
        "scramble_steps": scramble_steps,
        "tiles": state,
        "solvable": check["solvable"],
        "manhattan_distance": check["manhattan_distance"],
        "board": check["board"],
    }


def replay_sliding_moves(tiles: list[int], moves: str) -> dict[str, Any]:
    """Replay a blank-move string (U/D/L/R) and report validity and final state."""
    arr, size = _validate_tiles(tiles)
    goal = tuple(list(range(1, size * size)) + [0])
    state = list(arr)
    for idx, ch in enumerate(moves.upper()):
        if ch not in BLANK_MOVES:
            return {"valid": False, "error": f"Invalid move {ch!r} at step {idx + 1}.", "steps_executed": idx}
        dr, dc = BLANK_MOVES[ch]
        zi = state.index(0)
        zr, zc = divmod(zi, size)
        nr, nc = zr + dr, zc + dc
        if not (0 <= nr < size and 0 <= nc < size):
            return {"valid": False, "error": f"Move '{ch}' out of bounds at step {idx + 1}.", "steps_executed": idx}
        ni = nr * size + nc
        state[zi], state[ni] = state[ni], state[zi]
    final_t = tuple(state)
    return {
        "valid": True,
        "solved": final_t == goal,
        "steps_executed": len(moves),
        "final_tiles": list(final_t),
        "board": _render_board(final_t, size),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the corresponding sliding puzzle function."""
    args = arguments or {}
    if name == "check_puzzle_solvability":
        return check_puzzle_solvability(tiles=list(args["tiles"]))
    if name == "solve_sliding_puzzle":
        return solve_sliding_puzzle(tiles=list(args["tiles"]), max_nodes=int(args.get("max_nodes", 40000)))
    if name == "generate_sliding_puzzle":
        return generate_sliding_puzzle(
            size=int(args.get("size", 3)),
            scramble_steps=int(args.get("scramble_steps", 20)),
            seed=int(args.get("seed", 42)),
        )
    if name == "replay_sliding_moves":
        return replay_sliding_moves(tiles=list(args["tiles"]), moves=str(args["moves"]))
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="N-Puzzle Solvability & Manhattan A* Solver CLI")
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
