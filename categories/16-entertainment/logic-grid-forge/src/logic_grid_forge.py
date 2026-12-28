"""Pure-Python Einstein/Zebra logic grid constraint solver, uniqueness verifier, and preset puzzle studio."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-logic-grid-forge"

CLUE_TYPES = ("same", "not_same", "at_position", "left_of", "before", "adjacent")

PRESETS: dict[str, dict[str, Any]] = {
    "tea_house": {
        "title": "Quiet Tea House (3 Guests)",
        "categories": {
            "guest": ["Lin", "Mina", "Omar"],
            "tea": ["Oolong", "Matcha", "Mint"],
            "snack": ["Scone", "Tart", "Mochi"],
        },
        "clues": [
            {"type": "at_position", "a": ["guest", "Lin"], "position": 1, "text": "Lin sits in seat 1."},
            {"type": "same", "a": ["guest", "Omar"], "b": ["tea", "Mint"], "text": "Omar ordered Mint tea."},
            {"type": "left_of", "a": ["tea", "Oolong"], "b": ["tea", "Matcha"], "text": "Oolong is immediately left of Matcha."},
            {"type": "same", "a": ["tea", "Matcha"], "b": ["snack", "Mochi"], "text": "Matcha goes with Mochi."},
            {"type": "not_same", "a": ["guest", "Lin"], "b": ["snack", "Tart"], "text": "Lin did not order the Tart."},
            {"type": "adjacent", "a": ["guest", "Mina"], "b": ["snack", "Scone"], "text": "Mina sits next to the Scone."},
        ],
    },
    "studio_desks": {
        "title": "Maker Studio Desks (4 Creators)",
        "categories": {
            "creator": ["Ava", "Ben", "Kai", "Zoe"],
            "craft": ["Origami", "Synth", "Pottery", "Chess"],
            "color": ["Amber", "Cobalt", "Jade", "Slate"],
        },
        "clues": [
            {"type": "at_position", "a": ["color", "Cobalt"], "position": 2, "text": "The Cobalt desk is position 2."},
            {"type": "same", "a": ["creator", "Ava"], "b": ["craft", "Origami"], "text": "Ava works on Origami."},
            {"type": "left_of", "a": ["creator", "Ben"], "b": ["creator", "Kai"], "text": "Ben sits immediately left of Kai."},
            {"type": "same", "a": ["creator", "Kai"], "b": ["color", "Jade"], "text": "Kai has the Jade desk."},
            {"type": "same", "a": ["color", "Amber"], "b": ["craft", "Chess"], "text": "The Amber desk hosts Chess."},
            {"type": "at_position", "a": ["creator", "Zoe"], "position": 4, "text": "Zoe sits at desk 4."},
            {"type": "not_same", "a": ["craft", "Pottery"], "b": ["color", "Cobalt"], "text": "Pottery is not on the Cobalt desk."},
            {"type": "not_same", "a": ["creator", "Ava"], "b": ["color", "Amber"], "text": "Ava does not sit at the Amber desk."},
        ],
    },
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "solve_logic_grid",
        "description": "Solve a multi-attribute Zebra/Einstein logic grid puzzle with constraint pruning and backtracking.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "categories": {"type": "object", "description": "Map of category_name -> equal-length list of unique values."},
                "clues": {"type": "array", "items": {"type": "object"}, "description": "List of clue dicts."},
                "max_solutions": {"type": "integer", "description": "Maximum solutions to find (default 2)."},
            },
            "required": ["categories", "clues"],
        },
    },
    {
        "name": "verify_clue_uniqueness",
        "description": "Verify whether a logic grid clue set yields a unique solution and detect redundant clues.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "categories": {"type": "object"},
                "clues": {"type": "array", "items": {"type": "object"}},
                "check_redundant": {"type": "boolean", "description": "Test dropping each clue to identify redundancies (default true)."},
            },
            "required": ["categories", "clues"],
        },
    },
    {
        "name": "get_logic_preset",
        "description": "Load a built-in curated logic grid puzzle preset and optionally include its verified solution.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "preset": {"type": "string", "enum": list(PRESETS.keys())},
                "include_solution": {"type": "boolean", "description": "Include solved table (default false)."},
            },
            "required": ["preset"],
        },
    },
    {
        "name": "check_user_solution",
        "description": "Validate a player-submitted solution table against all logic grid clues.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "categories": {"type": "object"},
                "clues": {"type": "array", "items": {"type": "object"}},
                "rows": {"type": "array", "items": {"type": "object"}, "description": "List of slot dicts mapping category -> value."},
            },
            "required": ["categories", "clues", "rows"],
        },
    },
]


def _validate_inputs(categories: dict[str, list[str]], clues: list[dict[str, Any]]) -> tuple[list[str], int]:
    if len(categories) < 2:
        raise ValueError("At least 2 categories are required.")
    cat_names = list(categories.keys())
    size = len(categories[cat_names[0]])
    if size < 2 or size > 5:
        raise ValueError("Each category must have between 2 and 5 items.")
    for cname, vals in categories.items():
        if len(vals) != size:
            raise ValueError(f"Category '{cname}' length ({len(vals)}) != {size}.")
        if len(set(vals)) != size:
            raise ValueError(f"Category '{cname}' values must be unique.")
    for idx, cl in enumerate(clues):
        ctype = str(cl.get("type", "")).strip().lower()
        if ctype not in CLUE_TYPES:
            raise ValueError(f"Clue #{idx + 1} has unsupported type {ctype!r}.")
        cat_a, val_a = cl["a"]
        if cat_a not in categories or val_a not in categories[cat_a]:
            raise ValueError(f"Clue #{idx + 1} references unknown item {cl['a']!r}.")
        if ctype == "at_position":
            pos = int(cl["position"])
            if not (1 <= pos <= size):
                raise ValueError(f"Clue #{idx + 1} position {pos} out of range 1..{size}.")
        else:
            cat_b, val_b = cl["b"]
            if cat_b not in categories or val_b not in categories[cat_b]:
                raise ValueError(f"Clue #{idx + 1} references unknown item {cl['b']!r}.")
    return cat_names, size


def _find_pos(assigned: dict[str, list[str | None]], cat: str, val: str) -> int | None:
    arr = assigned[cat]
    for i, item in enumerate(arr):
        if item == val:
            return i
    return None


def _clues_consistent(assigned: dict[str, list[str | None]], clues: list[dict[str, Any]], complete: bool = False) -> bool:
    for cl in clues:
        ctype = cl["type"]
        ca, va = cl["a"]
        pa = _find_pos(assigned, ca, va)
        if ctype == "at_position":
            target = int(cl["position"]) - 1
            if pa is not None and pa != target:
                return False
            if assigned[ca][target] is not None and assigned[ca][target] != va:
                return False
            if complete and pa != target:
                return False
            continue
        cb, vb = cl["b"]
        pb = _find_pos(assigned, cb, vb)
        if pa is None or pb is None:
            if complete:
                return False
            continue
        if ctype == "same" and pa != pb:
            return False
        if ctype == "not_same" and pa == pb:
            return False
        if ctype == "left_of" and pb - pa != 1:
            return False
        if ctype == "before" and not (pa < pb):
            return False
        if ctype == "adjacent" and abs(pa - pb) != 1:
            return False
    return True


def _render_table(rows: list[dict[str, str]], cat_names: list[str]) -> str:
    cols = ["Slot"] + cat_names
    widths = [len(c) for c in cols]
    matrix = [[str(i + 1)] + [str(row[c]) for c in cat_names] for i, row in enumerate(rows)]
    for r in matrix:
        for i, cell in enumerate(r):
            widths[i] = max(widths[i], len(cell))
    sep = "+" + "+".join("-" * (w + 2) for w in widths) + "+"
    header = "|" + "|".join(f" {cols[i].ljust(widths[i])} " for i in range(len(cols))) + "|"
    body = ["|" + "|".join(f" {r[i].ljust(widths[i])} " for i in range(len(cols))) + "|" for r in matrix]
    return "\n".join([sep, header, sep] + body + [sep])


def solve_logic_grid(
    categories: dict[str, list[str]],
    clues: list[dict[str, Any]],
    max_solutions: int = 2,
) -> dict[str, Any]:
    """Solve a Zebra/Einstein logic grid using backtracking and incremental constraint pruning."""
    cat_names, size = _validate_inputs(categories, clues)
    assigned: dict[str, list[str | None]] = {c: [None] * size for c in cat_names}
    # Apply direct at_position clues eagerly.
    for cl in clues:
        if cl["type"] == "at_position":
            ca, va = cl["a"]
            pos = int(cl["position"]) - 1
            if assigned[ca][pos] is not None and assigned[ca][pos] != va:
                return {"solvable": False, "solution_count": 0, "unique": False, "solutions": [], "nodes_visited": 1}
            assigned[ca][pos] = va

    if not _clues_consistent(assigned, clues, complete=False):
        return {"solvable": False, "solution_count": 0, "unique": False, "solutions": [], "nodes_visited": 1}

    solutions: list[list[dict[str, str]]] = []
    nodes = 0

    def search() -> None:
        nonlocal nodes
        if len(solutions) >= max_solutions:
            return
        nodes += 1
        # Choose next unassigned (category, slot).
        target: tuple[str, int] | None = None
        for cname in cat_names:
            for pos in range(size):
                if assigned[cname][pos] is None:
                    target = (cname, pos)
                    break
            if target is not None:
                break
        if target is None:
            if _clues_consistent(assigned, clues, complete=True):
                rows = [{c: str(assigned[c][pos]) for c in cat_names} for pos in range(size)]
                solutions.append(rows)
            return
        cname, pos = target
        used = {val for val in assigned[cname] if val is not None}
        for val in categories[cname]:
            if val in used:
                continue
            assigned[cname][pos] = val
            if _clues_consistent(assigned, clues, complete=False):
                search()
            assigned[cname][pos] = None
            if len(solutions) >= max_solutions:
                return

    search()
    unique = len(solutions) == 1
    ascii_table = _render_table(solutions[0], cat_names) if solutions else ""
    return {
        "solvable": len(solutions) > 0,
        "solution_count": len(solutions),
        "unique": unique,
        "nodes_visited": nodes,
        "solutions": solutions,
        "ascii_table": ascii_table,
    }


def verify_clue_uniqueness(
    categories: dict[str, list[str]],
    clues: list[dict[str, Any]],
    check_redundant: bool = True,
) -> dict[str, Any]:
    """Check uniqueness and optionally detect clues whose removal preserves uniqueness."""
    base = solve_logic_grid(categories, clues, max_solutions=2)
    redundant_indices: list[int] = []
    if base["unique"] and check_redundant:
        for i in range(len(clues)):
            reduced = clues[:i] + clues[i + 1 :]
            sub = solve_logic_grid(categories, reduced, max_solutions=2)
            if sub["unique"]:
                redundant_indices.append(i)
    return {
        "solvable": base["solvable"],
        "unique": base["unique"],
        "solution_count": base["solution_count"],
        "clue_count": len(clues),
        "redundant_clue_indices": redundant_indices,
        "minimal_clue_set": base["unique"] and len(redundant_indices) == 0,
        "ascii_table": base["ascii_table"],
    }


def get_logic_preset(preset: str, include_solution: bool = False) -> dict[str, Any]:
    """Return a built-in curated Zebra logic puzzle preset."""
    key = preset.strip().lower().replace("-", "_")
    if key not in PRESETS:
        raise ValueError(f"Unknown preset {preset!r}. Choose from {sorted(PRESETS)}.")
    data = PRESETS[key]
    out: dict[str, Any] = {
        "preset": key,
        "title": data["title"],
        "categories": data["categories"],
        "clues": data["clues"],
    }
    if include_solution:
        solved = solve_logic_grid(data["categories"], data["clues"], max_solutions=2)
        out["unique"] = solved["unique"]
        out["solution"] = solved["solutions"][0] if solved["solutions"] else None
        out["ascii_table"] = solved["ascii_table"]
    return out


def check_user_solution(
    categories: dict[str, list[str]],
    clues: list[dict[str, Any]],
    rows: list[dict[str, str]],
) -> dict[str, Any]:
    """Validate a player-submitted solution table against all category and clue rules."""
    cat_names, size = _validate_inputs(categories, clues)
    if len(rows) != size:
        return {"valid": False, "violations": [f"Expected {size} rows, got {len(rows)}."]}
    assigned: dict[str, list[str | None]] = {c: [] for c in cat_names}
    violations: list[str] = []
    for pos, row in enumerate(rows):
        for c in cat_names:
            val = row.get(c)
            if val not in categories[c]:
                violations.append(f"Row {pos + 1} category '{c}' has invalid value {val!r}.")
            assigned[c].append(val)
    for c in cat_names:
        if len(set(assigned[c])) != size:
            violations.append(f"Category '{c}' contains duplicate assignments.")
    if violations:
        return {"valid": False, "violations": violations}
    for idx, cl in enumerate(clues):
        if not _clues_consistent(assigned, [cl], complete=True):
            label = cl.get("text") or f"Clue #{idx + 1} ({cl['type']})"
            violations.append(f"Violated: {label}")
    return {"valid": len(violations) == 0, "violations": violations}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the corresponding logic grid function."""
    args = arguments or {}
    if name == "solve_logic_grid":
        return solve_logic_grid(
            categories=dict(args["categories"]),
            clues=list(args["clues"]),
            max_solutions=int(args.get("max_solutions", 2)),
        )
    if name == "verify_clue_uniqueness":
        return verify_clue_uniqueness(
            categories=dict(args["categories"]),
            clues=list(args["clues"]),
            check_redundant=bool(args.get("check_redundant", True)),
        )
    if name == "get_logic_preset":
        return get_logic_preset(
            preset=str(args["preset"]),
            include_solution=bool(args.get("include_solution", False)),
        )
    if name == "check_user_solution":
        return check_user_solution(
            categories=dict(args["categories"]),
            clues=list(args["clues"]),
            rows=list(args["rows"]),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Einstein / Zebra Logic Grid Puzzle Studio CLI")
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
