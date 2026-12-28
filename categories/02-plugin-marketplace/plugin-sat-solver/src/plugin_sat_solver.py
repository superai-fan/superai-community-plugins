"""Pure-Python DPLL SAT solver for plugin installation resolution.

Pure Python 3.12 standard library implementation with zero network calls.
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-plugin-sat-solver"

Literal = tuple[str, bool]  # (var_name, is_positive)
Clause = list[Literal]

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "solve_install_constraints",
        "description": "Solve plugin requires, conflicts, and platform constraints using DPLL SAT solving.",
        "inputSchema": {
            "type": "object",
            "required": ["plugins"],
            "properties": {
                "plugins": {"type": "array"},
                "required": {"type": "array"},
                "forbidden": {"type": "array"},
                "platform": {"type": "string"},
                "extra_clauses": {"type": "array"},
            },
        },
    },
    {
        "name": "explain_unsat_conflicts",
        "description": "Find a minimal unsatisfiable core explaining why plugin constraints conflict.",
        "inputSchema": {
            "type": "object",
            "required": ["plugins"],
            "properties": {
                "plugins": {"type": "array"},
                "required": {"type": "array"},
                "forbidden": {"type": "array"},
                "platform": {"type": "string"},
                "extra_clauses": {"type": "array"},
            },
        },
    },
    {
        "name": "compute_minimal_changes",
        "description": "Find a satisfying plugin install set minimizing installs/removals from current state.",
        "inputSchema": {
            "type": "object",
            "required": ["plugins", "current_installed"],
            "properties": {
                "plugins": {"type": "array"},
                "current_installed": {"type": "array"},
                "required": {"type": "array"},
                "forbidden": {"type": "array"},
                "platform": {"type": "string"},
            },
        },
    },
    {
        "name": "check_platform_matrix",
        "description": "Evaluate install constraint solvability across multiple target platforms.",
        "inputSchema": {
            "type": "object",
            "required": ["plugins", "platforms"],
            "properties": {
                "plugins": {"type": "array"},
                "platforms": {"type": "array"},
                "required": {"type": "array"},
                "forbidden": {"type": "array"},
            },
        },
    },
    {
        "name": "render_resolution_report",
        "description": "Render a Markdown installation resolution plan or conflict explanation.",
        "inputSchema": {
            "type": "object",
            "required": ["plugins"],
            "properties": {
                "plugins": {"type": "array"},
                "required": {"type": "array"},
                "forbidden": {"type": "array"},
                "platform": {"type": "string"},
                "title": {"type": "string"},
            },
        },
    },
]


def _simplify(clauses: list[Clause], var: str, val: bool) -> list[Clause] | None:
    updated: list[Clause] = []
    for clause in clauses:
        satisfied = False
        reduced: Clause = []
        for lit_var, lit_pos in clause:
            if lit_var == var:
                if lit_pos == val:
                    satisfied = True
                    break
                continue
            reduced.append((lit_var, lit_pos))
        if satisfied:
            continue
        if not reduced:
            return None
        updated.append(reduced)
    return updated


def _dpll(
    clauses: list[Clause],
    assignment: dict[str, bool],
    prefer: dict[str, bool] | None = None,
) -> dict[str, bool] | None:
    work_clauses = clauses
    work_assign = dict(assignment)

    # Unit propagation loop
    changed = True
    while changed:
        changed = False
        if not work_clauses:
            return work_assign
        unit_lit: Literal | None = None
        for clause in work_clauses:
            if not clause:
                return None
            if len(clause) == 1:
                unit_lit = clause[0]
                break
        if unit_lit is not None:
            var, val = unit_lit
            if var in work_assign and work_assign[var] != val:
                return None
            work_assign[var] = val
            nxt = _simplify(work_clauses, var, val)
            if nxt is None:
                return None
            work_clauses = nxt
            changed = True

    if not work_clauses:
        return work_assign

    # Pure literal elimination
    polarity: dict[str, set[bool]] = {}
    for clause in work_clauses:
        for var, pos in clause:
            polarity.setdefault(var, set()).add(pos)
    for var, pols in polarity.items():
        if len(pols) == 1:
            val = next(iter(pols))
            work_assign[var] = val
            nxt = _simplify(work_clauses, var, val)
            if nxt is None:
                return None
            return _dpll(nxt, work_assign, prefer)

    # Choose shortest-clause variable for branching
    shortest = min(work_clauses, key=len)
    branch_var = shortest[0][0]
    first_val = prefer.get(branch_var, False) if prefer else False
    for val in (first_val, not first_val):
        nxt = _simplify(work_clauses, branch_var, val)
        if nxt is not None:
            trial = dict(work_assign)
            trial[branch_var] = val
            sol = _dpll(nxt, trial, prefer)
            if sol is not None:
                return sol
    return None


def _build_named_clauses(args: dict[str, Any]) -> tuple[list[str], list[tuple[str, Clause]]]:
    raw_plugins = args.get("plugins")
    if not isinstance(raw_plugins, list):
        raise ValueError("'plugins' must be a list.")
    plugin_ids: set[str] = set()
    named: list[tuple[str, Clause]] = []
    platform = str(args.get("platform") or "").strip().lower() or None

    for entry in raw_plugins:
        if not isinstance(entry, dict):
            raise ValueError("Each plugin entry must be an object.")
        pid = str(entry.get("id") or "").strip()
        if not pid:
            raise ValueError("Each plugin requires a non-empty 'id'.")
        plugin_ids.add(pid)

        platforms = [str(p).strip().lower() for p in entry.get("platforms") or [] if str(p).strip()]
        if platform and platforms and platform not in platforms:
            named.append((f"platform_block:{pid}!={platform}", [(pid, False)]))

        for req in entry.get("requires") or []:
            if isinstance(req, str) and req.strip():
                dep = req.strip()
                plugin_ids.add(dep)
                named.append((f"requires:{pid}->{dep}", [(pid, False), (dep, True)]))
            elif isinstance(req, list):
                alts = [str(x).strip() for x in req if str(x).strip()]
                if alts:
                    for dep in alts:
                        plugin_ids.add(dep)
                    clause: Clause = [(pid, False)] + [(dep, True) for dep in alts]
                    named.append((f"requires_any:{pid}->{'|'.join(alts)}", clause))

        for conf in entry.get("conflicts") or []:
            other = str(conf).strip()
            if other and other != pid:
                plugin_ids.add(other)
                a, b = sorted((pid, other))
                label = f"conflict:{a}<X>{b}"
                if not any(lbl == label for lbl, _ in named):
                    named.append((label, [(a, False), (b, False)]))

    for req_id in args.get("required") or []:
        rid = str(req_id).strip()
        if rid:
            plugin_ids.add(rid)
            named.append((f"required:{rid}", [(rid, True)]))

    for forb_id in args.get("forbidden") or []:
        fid = str(forb_id).strip()
        if fid:
            plugin_ids.add(fid)
            named.append((f"forbidden:{fid}", [(fid, False)]))

    for idx, raw_clause in enumerate(args.get("extra_clauses") or []):
        if not isinstance(raw_clause, list):
            raise ValueError("Each extra clause must be a list of literals.")
        clause_out: Clause = []
        for token in raw_clause:
            text = str(token).strip()
            if not text:
                continue
            if text.startswith("!"):
                var = text[1:].strip()
                clause_out.append((var, False))
            else:
                var = text
                clause_out.append((var, True))
            if var:
                plugin_ids.add(var)
        if clause_out:
            named.append((f"extra:{idx + 1}", clause_out))

    return sorted(plugin_ids), named


def _tool_solve_install_constraints(args: dict[str, Any]) -> dict[str, Any]:
    all_vars, named = _build_named_clauses(args)
    clauses = [cl for _, cl in named]
    sol = _dpll(clauses, {})
    if sol is None:
        return {
            "satisfiable": False,
            "selected": [],
            "excluded": all_vars,
            "clause_count": len(clauses),
        }
    selected = sorted(v for v in all_vars if sol.get(v, False))
    excluded = sorted(v for v in all_vars if not sol.get(v, False))
    return {
        "satisfiable": True,
        "selected": selected,
        "excluded": excluded,
        "clause_count": len(clauses),
    }


def _tool_explain_unsat_conflicts(args: dict[str, Any]) -> dict[str, Any]:
    _, named = _build_named_clauses(args)
    if _dpll([cl for _, cl in named], {}) is not None:
        return {"satisfiable": True, "minimal_unsat_core": [], "core_size": 0}

    # Greedy deletion-based minimal unsatisfiable subset extraction
    core = list(named)
    idx = 0
    while idx < len(core):
        trial = core[:idx] + core[idx + 1 :]
        if _dpll([cl for _, cl in trial], {}) is None:
            core = trial
        else:
            idx += 1

    return {
        "satisfiable": False,
        "minimal_unsat_core": [label for label, _ in core],
        "core_size": len(core),
    }


def _tool_compute_minimal_changes(args: dict[str, Any]) -> dict[str, Any]:
    current_raw = args.get("current_installed")
    if not isinstance(current_raw, list):
        raise ValueError("'current_installed' must be a list of plugin IDs.")
    current_set = {str(x).strip() for x in current_raw if str(x).strip()}
    all_vars, named = _build_named_clauses(args)
    clauses = [cl for _, cl in named]
    prefer = {var: (var in current_set) for var in all_vars}

    best_sol: dict[str, bool] | None = None
    best_dist = len(all_vars) + 1

    def _search(curr_clauses: list[Clause], assign: dict[str, bool]) -> None:
        nonlocal best_sol, best_dist
        # Compute lower-bound distance on already-assigned vars
        dist_lb = sum(1 for var, val in assign.items() if val != (var in current_set))
        if dist_lb >= best_dist:
            return
        if not curr_clauses:
            final_assign = dict(assign)
            for var in all_vars:
                if var not in final_assign:
                    final_assign[var] = var in current_set
            final_dist = sum(1 for var in all_vars if final_assign[var] != (var in current_set))
            if final_dist < best_dist:
                best_dist = final_dist
                best_sol = final_assign
            return
        # Unit propagation
        unit_lit: Literal | None = None
        for clause in curr_clauses:
            if not clause:
                return
            if len(clause) == 1:
                unit_lit = clause[0]
                break
        if unit_lit is not None:
            var, val = unit_lit
            if var in assign and assign[var] != val:
                return
            nxt = _simplify(curr_clauses, var, val)
            if nxt is not None:
                nxt_assign = dict(assign)
                nxt_assign[var] = val
                _search(nxt, nxt_assign)
            return
        shortest = min(curr_clauses, key=len)
        branch_var = shortest[0][0]
        first = prefer.get(branch_var, False)
        for val in (first, not first):
            nxt = _simplify(curr_clauses, branch_var, val)
            if nxt is not None:
                nxt_assign = dict(assign)
                nxt_assign[branch_var] = val
                _search(nxt, nxt_assign)

    if len(all_vars) <= 22:
        _search(clauses, {})
    else:
        sol = _dpll(clauses, {}, prefer=prefer)
        if sol is not None:
            best_sol = {v: sol.get(v, v in current_set) for v in all_vars}
            best_dist = sum(1 for v in all_vars if best_sol[v] != (v in current_set))

    if best_sol is None:
        return {"satisfiable": False, "selected": [], "to_install": [], "to_remove": [], "change_count": 0}
    selected = sorted(v for v in all_vars if best_sol.get(v, False))
    selected_set = set(selected)
    to_install = sorted(selected_set - current_set)
    to_remove = sorted(current_set - selected_set)
    return {
        "satisfiable": True,
        "selected": selected,
        "to_install": to_install,
        "to_remove": to_remove,
        "change_count": len(to_install) + len(to_remove),
    }


def _tool_check_platform_matrix(args: dict[str, Any]) -> dict[str, Any]:
    platforms = args.get("platforms")
    if not isinstance(platforms, list):
        raise ValueError("'platforms' must be a list of platform names.")
    results: dict[str, Any] = {}
    ok_count = 0
    for plat in platforms:
        p_name = str(plat).strip()
        if not p_name:
            continue
        sub_args = {
            "plugins": args["plugins"],
            "required": args.get("required") or [],
            "forbidden": args.get("forbidden") or [],
            "platform": p_name,
        }
        solved = _tool_solve_install_constraints(sub_args)
        if solved["satisfiable"]:
            ok_count += 1
            results[p_name] = {"satisfiable": True, "selected": solved["selected"]}
        else:
            explained = _tool_explain_unsat_conflicts(sub_args)
            results[p_name] = {"satisfiable": False, "core": explained["minimal_unsat_core"]}
    return {
        "platforms": results,
        "summary": {
            "total_platforms": len(results),
            "satisfiable_platforms": ok_count,
            "unsatisfiable_platforms": len(results) - ok_count,
        },
    }


def _tool_render_resolution_report(args: dict[str, Any]) -> dict[str, Any]:
    solved = _tool_solve_install_constraints(args)
    title = str(args.get("title") or "Plugin Constraint Resolution Report").strip()
    lines = [f"# {title}", ""]
    if solved["satisfiable"]:
        lines.append("- Status: **SATISFIABLE**")
        lines.append(f"- Selected plugins ({len(solved['selected'])}): " + (", ".join(f"`{p}`" for p in solved["selected"]) or "_none_"))
        lines.append(f"- Clauses evaluated: **{solved['clause_count']}**")
    else:
        explained = _tool_explain_unsat_conflicts(args)
        lines.append("- Status: **UNSATISFIABLE**")
        lines.append("")
        lines.append("## Minimal Conflict Core")
        lines.append("")
        for label in explained["minimal_unsat_core"]:
            lines.append(f"- `{label}`")
    return {"markdown": "\n".join(lines) + "\n", "satisfiable": solved["satisfiable"]}


_DISPATCH = {
    "solve_install_constraints": _tool_solve_install_constraints,
    "explain_unsat_conflicts": _tool_explain_unsat_conflicts,
    "compute_minimal_changes": _tool_compute_minimal_changes,
    "check_platform_matrix": _tool_check_platform_matrix,
    "render_resolution_report": _tool_render_resolution_report,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool call and return a standardized envelope."""
    handler = _DISPATCH.get(name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {name}"}
    payload = {} if args is None else args
    if not isinstance(payload, dict):
        return {"ok": False, "error": "Tool arguments must be a JSON object."}
    try:
        result = handler(payload)
    except (ValueError, TypeError) as exc:
        return {"ok": False, "error": str(exc)}
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog="plugin-sat-solver")
    parser.add_argument("--list-tools", action="store_true", help="List available tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments.")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        print(json.dumps({"ok": False, "error": "Specify --list-tools or --tool <name>."}))
        return 2
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON for --args: {exc.msg}"}))
        return 2
    response = handle_tool(ns.tool, parsed_args)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
