"""Pure-Python cellular automata simulator (Life, HighLife, Brian's Brain, custom B/S) with period detection and SVG export."""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-cellular-life-sim"

NAMED_RULES: dict[str, str] = {
    "life": "B3/S23",
    "conway": "B3/S23",
    "highlife": "B36/S23",
    "seeds": "B2/S",
    "day_and_night": "B3678/S34678",
    "maze": "B3/S12345",
    "brians_brain": "BRIANS_BRAIN",
}

CLASSIC_PATTERNS: dict[str, list[str]] = {
    "block": ["##", "##"],
    "blinker": ["###"],
    "toad": [".###", "###."],
    "beacon": ["##..", "##..", "..##", "..##"],
    "glider": [".#.", "..#", "###"],
    "lwss": [".#..#", "#....", "#...#", "####."],
    "r_pentomino": [".##", "##.", ".#."],
}

NEIGHBORS_8 = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "simulate_automaton",
        "description": "Simulate Conway's Life, HighLife, Seeds, Day & Night, Brian's Brain, or custom B/S rules with period detection.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rows": {"type": "array", "items": {"type": "string"}, "description": "Initial grid rows ('.'=dead, '#'=alive, 'o'=dying for Brian's Brain)."},
                "rule": {"type": "string", "description": "Named rule or B.../S... notation (default life)."},
                "steps": {"type": "integer", "description": "Maximum evolution steps (default 20)."},
                "wrap": {"type": "boolean", "description": "Toroidal wrap-around edges (default true)."},
                "include_frames": {"type": "boolean", "description": "Include ASCII frame snapshots (default false)."},
            },
            "required": ["rows"],
        },
    },
    {
        "name": "load_classic_pattern",
        "description": "Center a classic preset pattern onto an empty grid of chosen dimensions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "pattern": {"type": "string", "enum": list(CLASSIC_PATTERNS.keys()), "description": "Preset pattern name."},
                "width": {"type": "integer", "description": "Grid width (default 12)."},
                "height": {"type": "integer", "description": "Grid height (default 12)."},
            },
            "required": ["pattern"],
        },
    },
    {
        "name": "list_rules_and_patterns",
        "description": "List supported cellular automaton rules and built-in classic pattern presets.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "export_automaton_svg",
        "description": "Export a cellular automaton frame as standalone zero-CDN SVG.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rows": {"type": "array", "items": {"type": "string"}, "description": "Grid rows to render."},
                "cell_size": {"type": "integer", "description": "Cell width/height in px (default 16)."},
                "title": {"type": "string", "description": "Accessible SVG title."},
            },
            "required": ["rows"],
        },
    },
]


def _parse_rule(rule: str) -> tuple[str, set[int], set[int]]:
    raw = rule.strip()
    lower = raw.lower().replace("-", "_").replace(" ", "_")
    spec = NAMED_RULES.get(lower, raw.upper())
    if spec == "BRIANS_BRAIN":
        return "brians_brain", {2}, set()
    match = re.fullmatch(r"B([0-8]*)/S([0-8]*)", spec)
    if not match:
        raise ValueError(f"Invalid rule {rule!r}. Use a named rule or 'B.../S...' notation.")
    birth = {int(ch) for ch in match.group(1)}
    survive = {int(ch) for ch in match.group(2)}
    return f"B{''.join(str(x) for x in sorted(birth))}/S{''.join(str(x) for x in sorted(survive))}", birth, survive


def _parse_grid(rows: list[str]) -> list[list[int]]:
    if not rows:
        raise ValueError("rows cannot be empty.")
    width = len(rows[0])
    if width == 0 or any(len(r) != width for r in rows):
        raise ValueError("All grid rows must be non-empty and equal length.")
    if len(rows) > 80 or width > 80:
        raise ValueError("Grid dimensions must be at most 80x80.")
    grid: list[list[int]] = []
    for r in rows:
        row: list[int] = []
        for ch in r:
            if ch in ("#", "1", "X", "@", "*"):
                row.append(1)
            elif ch in ("o", "O", "2"):
                row.append(2)  # dying state for Brian's Brain
            elif ch in (".", "0", "_", " "):
                row.append(0)
            else:
                raise ValueError(f"Invalid cell glyph {ch!r}.")
        grid.append(row)
    return grid


def _format_grid(grid: list[list[int]]) -> list[str]:
    glyphs = {0: ".", 1: "#", 2: "o"}
    return ["".join(glyphs[val] for val in row) for row in grid]


def _grid_hash(grid: list[list[int]]) -> str:
    payload = "\n".join(_format_grid(grid)).encode("ascii")
    return hashlib.sha256(payload).hexdigest()[:20]


def _step_grid(
    grid: list[list[int]],
    rule_id: str,
    birth: set[int],
    survive: set[int],
    wrap: bool,
) -> list[list[int]]:
    h = len(grid)
    w = len(grid[0])
    nxt = [[0 for _ in range(w)] for _ in range(h)]
    is_brain = rule_id == "brians_brain"

    for r in range(h):
        for c in range(w):
            state = grid[r][c]
            if is_brain:
                if state == 1:
                    nxt[r][c] = 2
                    continue
                if state == 2:
                    nxt[r][c] = 0
                    continue
            alive_neighbors = 0
            for dr, dc in NEIGHBORS_8:
                nr, nc = r + dr, c + dc
                if wrap:
                    nr %= h
                    nc %= w
                elif not (0 <= nr < h and 0 <= nc < w):
                    continue
                if grid[nr][nc] == 1:
                    alive_neighbors += 1
            if state == 1:
                nxt[r][c] = 1 if alive_neighbors in survive else 0
            else:
                nxt[r][c] = 1 if alive_neighbors in birth else 0
    return nxt


def simulate_automaton(
    rows: list[str],
    rule: str = "life",
    steps: int = 20,
    wrap: bool = True,
    include_frames: bool = False,
) -> dict[str, Any]:
    """Run a cellular automaton forward and detect extinction, still lifes, or oscillator periods."""
    if steps < 1 or steps > 200:
        raise ValueError("steps must be between 1 and 200.")
    rule_id, birth, survive = _parse_rule(rule)
    grid = _parse_grid(rows)
    seen: dict[str, int] = {_grid_hash(grid): 0}
    pop_history: list[int] = [sum(1 for r in grid for v in r if v == 1)]
    frames: list[list[str]] = [_format_grid(grid)] if include_frames else []

    status = "running"
    period: int | None = None
    detected_at: int | None = None
    executed_steps = 0

    for step in range(1, steps + 1):
        grid = _step_grid(grid, rule_id, birth, survive, wrap=wrap)
        executed_steps = step
        alive = sum(1 for r in grid for v in r if v == 1)
        dying = sum(1 for r in grid for v in r if v == 2)
        pop_history.append(alive)
        if include_frames:
            frames.append(_format_grid(grid))
        if alive == 0 and dying == 0:
            status = "extinct"
            detected_at = step
            break
        sig = _grid_hash(grid)
        if sig in seen:
            period = step - seen[sig]
            detected_at = step
            status = "still_life" if period == 1 else "oscillator"
            break
        seen[sig] = step

    final_rows = _format_grid(grid)
    result: dict[str, Any] = {
        "rule": rule_id,
        "wrap": wrap,
        "steps_requested": steps,
        "steps_executed": executed_steps,
        "status": status,
        "period": period,
        "detected_at_step": detected_at,
        "initial_population": pop_history[0],
        "final_population": pop_history[-1],
        "peak_population": max(pop_history),
        "population_history": pop_history,
        "final_rows": final_rows,
        "ascii_final": "\n".join(final_rows),
    }
    if include_frames:
        result["frames"] = frames
    return result


def load_classic_pattern(pattern: str, width: int = 12, height: int = 12) -> dict[str, Any]:
    """Center a built-in classic pattern on a blank grid."""
    key = pattern.strip().lower().replace("-", "_")
    if key not in CLASSIC_PATTERNS:
        raise ValueError(f"Unknown pattern {pattern!r}. Choose from {sorted(CLASSIC_PATTERNS)}.")
    stamp = CLASSIC_PATTERNS[key]
    ph, pw = len(stamp), len(stamp[0])
    if width < pw or height < ph:
        raise ValueError(f"Grid ({width}x{height}) is smaller than pattern '{key}' ({pw}x{ph}).")
    grid = [["." for _ in range(width)] for _ in range(height)]
    ox = (width - pw) // 2
    oy = (height - ph) // 2
    for r in range(ph):
        for c in range(pw):
            grid[oy + r][ox + c] = stamp[r][c]
    rows = ["".join(r) for r in grid]
    return {
        "pattern": key,
        "width": width,
        "height": height,
        "alive_count": sum(1 for r in rows for ch in r if ch == "#"),
        "rows": rows,
        "ascii": "\n".join(rows),
    }


def list_rules_and_patterns() -> dict[str, Any]:
    """Return all built-in rules and classic pattern metadata."""
    return {
        "rules": dict(NAMED_RULES),
        "patterns": {name: {"height": len(rows), "width": len(rows[0]), "rows": rows} for name, rows in CLASSIC_PATTERNS.items()},
    }


def export_automaton_svg(
    rows: list[str],
    cell_size: int = 16,
    title: str = "Cellular Automaton",
) -> dict[str, Any]:
    """Render a cellular automaton frame as standalone zero-CDN SVG."""
    grid = _parse_grid(rows)
    if cell_size < 4 or cell_size > 48:
        raise ValueError("cell_size must be between 4 and 48.")
    h, w = len(grid), len(grid[0])
    svg_w, svg_h = w * cell_size, h * cell_size
    parts = [f'<rect width="{svg_w}" height="{svg_h}" fill="#0f172a"/>']
    for r in range(h):
        for c in range(w):
            val = grid[r][c]
            if val == 0:
                continue
            color = "#22d3ee" if val == 1 else "#f59e0b"
            parts.append(
                f'<rect x="{c * cell_size + 1}" y="{r * cell_size + 1}" '
                f'width="{max(1, cell_size - 2)}" height="{max(1, cell_size - 2)}" rx="2" fill="{color}"/>'
            )
    label = html.escape(title, quote=True)
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{svg_w}" height="{svg_h}" '
        f'viewBox="0 0 {svg_w} {svg_h}" role="img" aria-label="{label}">'
        + "".join(parts)
        + "</svg>"
    )
    return {"title": title, "width_px": svg_w, "height_px": svg_h, "zero_cdn": True, "svg": svg}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the corresponding cellular automata function."""
    args = arguments or {}
    if name == "simulate_automaton":
        return simulate_automaton(
            rows=list(args["rows"]),
            rule=str(args.get("rule", "life")),
            steps=int(args.get("steps", 20)),
            wrap=bool(args.get("wrap", True)),
            include_frames=bool(args.get("include_frames", False)),
        )
    if name == "load_classic_pattern":
        return load_classic_pattern(
            pattern=str(args["pattern"]),
            width=int(args.get("width", 12)),
            height=int(args.get("height", 12)),
        )
    if name == "list_rules_and_patterns":
        return list_rules_and_patterns()
    if name == "export_automaton_svg":
        return export_automaton_svg(
            rows=list(args["rows"]),
            cell_size=int(args.get("cell_size", 16)),
            title=str(args.get("title", "Cellular Automaton")),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Cellular Automata & Reaction-Grid Studio CLI")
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
