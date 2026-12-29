"""Pure-Python Sokoban level validator, corner-deadlock detector, A* solver, move replayer, and SVG exporter."""

from __future__ import annotations

import argparse
import heapq
import html
import json
import sys
from typing import Any

PLUGIN_ID = "superai-sokoban-level-lab"

MOVE_DELTAS = {
    "u": (-1, 0),
    "d": (1, 0),
    "l": (0, -1),
    "r": (0, 1),
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "validate_sokoban_level",
        "description": "Validate Sokoban map structure, box/goal parity, player count, and initial corner deadlocks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rows": {"type": "array", "items": {"type": "string"}, "description": "Standard Sokoban ASCII rows."},
            },
            "required": ["rows"],
        },
    },
    {
        "name": "solve_sokoban",
        "description": "Solve a compact Sokoban level using A* search with Manhattan heuristic and corner-deadlock pruning.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rows": {"type": "array", "items": {"type": "string"}},
                "max_nodes": {"type": "integer", "description": "Search expansion cap (default 25000)."},
            },
            "required": ["rows"],
        },
    },
    {
        "name": "replay_sokoban_moves",
        "description": "Replay a move string (u/d/l/r or U/D/L/R) on a Sokoban level and report validity and final state.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rows": {"type": "array", "items": {"type": "string"}},
                "moves": {"type": "string", "description": "Sequence of u/d/l/r (case-insensitive)."},
            },
            "required": ["rows", "moves"],
        },
    },
    {
        "name": "export_sokoban_svg",
        "description": "Render a Sokoban ASCII level as standalone zero-CDN SVG.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rows": {"type": "array", "items": {"type": "string"}},
                "cell_size": {"type": "integer", "description": "Tile size in px (default 32)."},
                "title": {"type": "string"},
            },
            "required": ["rows"],
        },
    },
]


def _parse_level(rows: list[str]) -> dict[str, Any]:
    if not rows:
        raise ValueError("rows cannot be empty.")
    width = max(len(r) for r in rows)
    if width == 0:
        raise ValueError("Level rows cannot be empty strings.")
    padded = [r.ljust(width) for r in rows]
    walls: set[tuple[int, int]] = set()
    goals: set[tuple[int, int]] = set()
    boxes: set[tuple[int, int]] = set()
    players: list[tuple[int, int]] = []
    invalid_chars: list[str] = []

    for r, line in enumerate(padded):
        for c, ch in enumerate(line):
            if ch == "#":
                walls.add((r, c))
            elif ch == ".":
                goals.add((r, c))
            elif ch == "$":
                boxes.add((r, c))
            elif ch == "*":
                boxes.add((r, c))
                goals.add((r, c))
            elif ch == "@":
                players.append((r, c))
            elif ch == "+":
                players.append((r, c))
                goals.add((r, c))
            elif ch not in (" ", "_"):
                invalid_chars.append(ch)

    return {
        "height": len(padded),
        "width": width,
        "rows": padded,
        "walls": walls,
        "goals": goals,
        "boxes": boxes,
        "players": players,
        "invalid_chars": sorted(set(invalid_chars)),
    }


def _corner_deadlocks(walls: set[tuple[int, int]], goals: set[tuple[int, int]], h: int, w: int) -> set[tuple[int, int]]:
    dead: set[tuple[int, int]] = set()
    for r in range(h):
        for c in range(w):
            pos = (r, c)
            if pos in walls or pos in goals:
                continue
            up = (r - 1, c) in walls or r == 0
            down = (r + 1, c) in walls or r == h - 1
            left = (r, c - 1) in walls or c == 0
            right = (r, c + 1) in walls or c == w - 1
            if (up or down) and (left or right):
                dead.add(pos)
    return dead


def validate_sokoban_level(rows: list[str]) -> dict[str, Any]:
    """Validate Sokoban level structure, player/box/goal counts, and corner deadlocks."""
    parsed = _parse_level(rows)
    issues: list[dict[str, str]] = []
    if parsed["invalid_chars"]:
        issues.append({"severity": "error", "code": "invalid_chars", "message": f"Invalid tile glyphs: {parsed['invalid_chars']}."})
    if len(parsed["players"]) != 1:
        issues.append({"severity": "error", "code": "player_count", "message": f"Expected exactly 1 player, found {len(parsed['players'])}."})
    if len(parsed["boxes"]) == 0:
        issues.append({"severity": "error", "code": "no_boxes", "message": "Level must contain at least 1 box."})
    if len(parsed["boxes"]) != len(parsed["goals"]):
        issues.append({"severity": "error", "code": "box_goal_mismatch", "message": f"Box count ({len(parsed['boxes'])}) != goal count ({len(parsed['goals'])})."})

    dead_squares = _corner_deadlocks(parsed["walls"], parsed["goals"], parsed["height"], parsed["width"])
    dead_boxes = sorted(list(parsed["boxes"] & dead_squares))
    if dead_boxes:
        issues.append({"severity": "warning", "code": "initial_deadlock", "message": f"Box(es) start on corner deadlock tiles: {dead_boxes}."})

    already_solved = parsed["boxes"] == parsed["goals"] and len(parsed["goals"]) > 0
    errors = sum(1 for i in issues if i["severity"] == "error")
    return {
        "valid": errors == 0,
        "height": parsed["height"],
        "width": parsed["width"],
        "box_count": len(parsed["boxes"]),
        "goal_count": len(parsed["goals"]),
        "already_solved": already_solved,
        "deadlock_squares": [list(p) for p in sorted(dead_squares)],
        "initial_deadlocked_boxes": [list(p) for p in dead_boxes],
        "issues": issues,
    }


def _heuristic(boxes: frozenset[tuple[int, int]], goals: set[tuple[int, int]]) -> int:
    total = 0
    for br, bc in boxes:
        if (br, bc) in goals:
            continue
        total += min(abs(br - gr) + abs(bc - gc) for gr, gc in goals)
    return total


def solve_sokoban(rows: list[str], max_nodes: int = 25000) -> dict[str, Any]:
    """Solve a compact Sokoban puzzle with A* search and corner-deadlock pruning."""
    val = validate_sokoban_level(rows)
    if not val["valid"]:
        return {"solved": False, "error": "Invalid Sokoban level.", "validation": val}
    if max_nodes < 10 or max_nodes > 200000:
        raise ValueError("max_nodes must be between 10 and 200000.")

    parsed = _parse_level(rows)
    walls = parsed["walls"]
    goals = parsed["goals"]
    h, w = parsed["height"], parsed["width"]
    dead_squares = _corner_deadlocks(walls, goals, h, w)
    start_player = parsed["players"][0]
    start_boxes = frozenset(parsed["boxes"])

    if start_boxes == goals:
        return {"solved": True, "moves": "", "step_count": 0, "push_count": 0, "nodes_expanded": 0}

    start_state = (start_player, start_boxes)
    heap: list[tuple[int, int, int, tuple[tuple[int, int], frozenset[tuple[int, int]]], str]] = [
        (_heuristic(start_boxes, goals), 0, 0, start_state, "")
    ]
    best_g: dict[tuple[tuple[int, int], frozenset[tuple[int, int]]], int] = {start_state: 0}
    expanded = 0

    while heap and expanded < max_nodes:
        _, g_cost, pushes, (player, boxes), path = heapq.heappop(heap)
        if g_cost > best_g.get((player, boxes), 10**9):
            continue
        expanded += 1
        pr, pc = player
        for mchar, (dr, dc) in MOVE_DELTAS.items():
            nr, nc = pr + dr, pc + dc
            if not (0 <= nr < h and 0 <= nc < w) or (nr, nc) in walls:
                continue
            if (nr, nc) in boxes:
                br, bc = nr + dr, nc + dc
                if not (0 <= br < h and 0 <= bc < w) or (br, bc) in walls or (br, bc) in boxes:
                    continue
                if (br, bc) in dead_squares:
                    continue
                new_boxes = frozenset((boxes - {(nr, nc)}) | {(br, bc)})
                new_pushes = pushes + 1
                step_char = mchar.upper()
            else:
                new_boxes = boxes
                new_pushes = pushes
                step_char = mchar

            if new_boxes == goals:
                sol_path = path + step_char
                return {
                    "solved": True,
                    "moves": sol_path,
                    "step_count": len(sol_path),
                    "push_count": new_pushes,
                    "nodes_expanded": expanded,
                }
            nxt_state = ((nr, nc), new_boxes)
            nxt_g = g_cost + 1
            if nxt_g < best_g.get(nxt_state, 10**9):
                best_g[nxt_state] = nxt_g
                f_score = nxt_g + _heuristic(new_boxes, goals)
                heapq.heappush(heap, (f_score, nxt_g, new_pushes, nxt_state, path + step_char))

    return {
        "solved": False,
        "moves": "",
        "step_count": None,
        "push_count": None,
        "nodes_expanded": expanded,
        "limit_reached": expanded >= max_nodes,
    }


def _render_state(walls: set[tuple[int, int]], goals: set[tuple[int, int]], boxes: set[tuple[int, int]], player: tuple[int, int], h: int, w: int) -> list[str]:
    out: list[str] = []
    for r in range(h):
        row: list[str] = []
        for c in range(w):
            p = (r, c)
            if p in walls:
                row.append("#")
            elif p == player:
                row.append("+" if p in goals else "@")
            elif p in boxes:
                row.append("*" if p in goals else "$")
            elif p in goals:
                row.append(".")
            else:
                row.append(" ")
        out.append("".join(row))
    return out


def replay_sokoban_moves(rows: list[str], moves: str) -> dict[str, Any]:
    """Replay a move sequence on a Sokoban map and verify legality and completion."""
    val = validate_sokoban_level(rows)
    if not val["valid"]:
        raise ValueError("Invalid Sokoban level.")
    parsed = _parse_level(rows)
    walls, goals = parsed["walls"], parsed["goals"]
    boxes = set(parsed["boxes"])
    player = parsed["players"][0]
    h, w = parsed["height"], parsed["width"]
    pushes = 0
    executed = 0

    for idx, ch in enumerate(moves):
        key = ch.lower()
        if key not in MOVE_DELTAS:
            return {"valid": False, "error": f"Invalid move char {ch!r} at step {idx + 1}.", "steps_executed": executed}
        dr, dc = MOVE_DELTAS[key]
        nr, nc = player[0] + dr, player[1] + dc
        if not (0 <= nr < h and 0 <= nc < w) or (nr, nc) in walls:
            return {"valid": False, "error": f"Blocked by wall at step {idx + 1} ('{ch}').", "steps_executed": executed}
        if (nr, nc) in boxes:
            br, bc = nr + dr, nc + dc
            if not (0 <= br < h and 0 <= bc < w) or (br, bc) in walls or (br, bc) in boxes:
                return {"valid": False, "error": f"Cannot push box at step {idx + 1} ('{ch}').", "steps_executed": executed}
            boxes.remove((nr, nc))
            boxes.add((br, bc))
            pushes += 1
        player = (nr, nc)
        executed += 1

    final_rows = _render_state(walls, goals, boxes, player, h, w)
    return {
        "valid": True,
        "solved": boxes == goals,
        "steps_executed": executed,
        "pushes": pushes,
        "final_rows": final_rows,
        "ascii_final": "\n".join(final_rows),
    }


def export_sokoban_svg(rows: list[str], cell_size: int = 32, title: str = "Sokoban Level") -> dict[str, Any]:
    """Render a Sokoban level as standalone zero-CDN SVG."""
    parsed = _parse_level(rows)
    h, w = parsed["height"], parsed["width"]
    svg_w, svg_h = w * cell_size, h * cell_size
    parts = [f'<rect width="{svg_w}" height="{svg_h}" fill="#f1f5f9"/>']
    for r in range(h):
        for c in range(w):
            p = (r, c)
            x, y = c * cell_size, r * cell_size
            if p in parsed["walls"]:
                parts.append(f'<rect x="{x}" y="{y}" width="{cell_size}" height="{cell_size}" fill="#334155" stroke="#1e293b"/>')
            else:
                if p in parsed["goals"]:
                    parts.append(f'<circle cx="{x + cell_size / 2:.1f}" cy="{y + cell_size / 2:.1f}" r="{cell_size * 0.18:.1f}" fill="#ef4444"/>')
                if p in parsed["boxes"]:
                    fill = "#16a34a" if p in parsed["goals"] else "#d97706"
                    pad = cell_size * 0.14
                    parts.append(f'<rect x="{x + pad:.1f}" y="{y + pad:.1f}" width="{cell_size - 2 * pad:.1f}" height="{cell_size - 2 * pad:.1f}" rx="4" fill="{fill}" stroke="#78350f"/>')
                if p in parsed["players"]:
                    parts.append(f'<circle cx="{x + cell_size / 2:.1f}" cy="{y + cell_size / 2:.1f}" r="{cell_size * 0.30:.1f}" fill="#2563eb"/>')
    label = html.escape(title, quote=True)
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{svg_w}" height="{svg_h}" '
        f'viewBox="0 0 {svg_w} {svg_h}" role="img" aria-label="{label}">'
        + "".join(parts)
        + "</svg>"
    )
    return {"title": title, "width_px": svg_w, "height_px": svg_h, "zero_cdn": True, "svg": svg}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the corresponding Sokoban lab function."""
    args = arguments or {}
    if name == "validate_sokoban_level":
        return validate_sokoban_level(rows=list(args["rows"]))
    if name == "solve_sokoban":
        return solve_sokoban(rows=list(args["rows"]), max_nodes=int(args.get("max_nodes", 25000)))
    if name == "replay_sokoban_moves":
        return replay_sokoban_moves(rows=list(args["rows"]), moves=str(args["moves"]))
    if name == "export_sokoban_svg":
        return export_sokoban_svg(
            rows=list(args["rows"]),
            cell_size=int(args.get("cell_size", 32)),
            title=str(args.get("title", "Sokoban Level")),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Sokoban Puzzle Validator & BFS/A* Solver CLI")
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
