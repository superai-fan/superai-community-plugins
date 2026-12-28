"""Pure-Python AST branch & MC/DC-lite obligation enumerator (superai-py-cov-branch-qa)."""

from __future__ import annotations

import argparse
import ast
import json
import sys
from typing import Any

PLUGIN_ID = "superai-py-cov-branch-qa"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "enumerate_branches",
        "description": "Extract conditional decision points and atomic conditions from Python source.",
        "inputSchema": {
            "type": "object",
            "properties": {"source": {"type": "string"}},
            "required": ["source"],
        },
    },
    {
        "name": "generate_mcdc_vectors",
        "description": "Build MC/DC-lite truth-table test vectors for compound boolean decisions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "max_atoms": {"type": "integer", "default": 5},
            },
            "required": ["source"],
        },
    },
    {
        "name": "detect_dead_branches",
        "description": "Flag constant-true, constant-false, and contradictory conditional branches.",
        "inputSchema": {
            "type": "object",
            "properties": {"source": {"type": "string"}},
            "required": ["source"],
        },
    },
    {
        "name": "summarize_test_obligations",
        "description": "Summarize per-function decision count, MC/DC vector count, and priority tier.",
        "inputSchema": {
            "type": "object",
            "properties": {"source": {"type": "string"}},
            "required": ["source"],
        },
    },
    {
        "name": "export_branch_checklist",
        "description": "Render a Markdown test checklist covering every discovered decision obligation.",
        "inputSchema": {
            "type": "object",
            "properties": {"source": {"type": "string"}},
            "required": ["source"],
        },
    },
]


def _collect_atoms(expr: ast.expr) -> list[str]:
    atoms: list[str] = []

    def visit(node: ast.expr) -> None:
        if isinstance(node, ast.BoolOp):
            for val in node.values:
                visit(val)
        elif isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            visit(node.operand)
        else:
            txt = ast.unparse(node)
            if txt not in atoms:
                atoms.append(txt)

    visit(expr)
    return atoms


def _eval_bool_ast(node: ast.expr, env: dict[str, bool]) -> bool:
    if isinstance(node, ast.BoolOp):
        if isinstance(node.op, ast.And):
            return all(_eval_bool_ast(v, env) for v in node.values)
        return any(_eval_bool_ast(v, env) for v in node.values)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
        return not _eval_bool_ast(node.operand, env)
    txt = ast.unparse(node)
    return env.get(txt, False)


def _extract_decisions(tree: ast.AST) -> list[dict[str, Any]]:
    decisions: list[dict[str, Any]] = []

    def walk_scope(stmts: list[ast.stmt], fn_name: str) -> None:
        for stmt in stmts:
            if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
                walk_scope(stmt.body, stmt.name)
            elif isinstance(stmt, ast.ClassDef):
                walk_scope(stmt.body, fn_name)
            elif isinstance(stmt, ast.If):
                atoms = _collect_atoms(stmt.test)
                decisions.append({
                    "function": fn_name,
                    "kind": "if",
                    "line": stmt.lineno,
                    "expression": ast.unparse(stmt.test),
                    "atoms": atoms,
                    "has_else": bool(stmt.orelse),
                    "_node": stmt.test,
                })
                walk_scope(stmt.body, fn_name)
                if len(stmt.orelse) == 1 and isinstance(stmt.orelse[0], ast.If):
                    elif_stmt = stmt.orelse[0]
                    decisions.append({
                        "function": fn_name,
                        "kind": "elif",
                        "line": elif_stmt.lineno,
                        "expression": ast.unparse(elif_stmt.test),
                        "atoms": _collect_atoms(elif_stmt.test),
                        "has_else": bool(elif_stmt.orelse),
                        "_node": elif_stmt.test,
                    })
                    walk_scope(elif_stmt.body, fn_name)
                    walk_scope(elif_stmt.orelse, fn_name)
                else:
                    walk_scope(stmt.orelse, fn_name)
            elif isinstance(stmt, ast.While):
                decisions.append({
                    "function": fn_name,
                    "kind": "while",
                    "line": stmt.lineno,
                    "expression": ast.unparse(stmt.test),
                    "atoms": _collect_atoms(stmt.test),
                    "has_else": bool(stmt.orelse),
                    "_node": stmt.test,
                })
                walk_scope(stmt.body, fn_name)
                walk_scope(stmt.orelse, fn_name)
            elif isinstance(stmt, ast.Assert):
                decisions.append({
                    "function": fn_name,
                    "kind": "assert",
                    "line": stmt.lineno,
                    "expression": ast.unparse(stmt.test),
                    "atoms": _collect_atoms(stmt.test),
                    "has_else": False,
                    "_node": stmt.test,
                })
            else:
                for sub in ast.walk(stmt):
                    if isinstance(sub, ast.IfExp):
                        decisions.append({
                            "function": fn_name,
                            "kind": "ternary",
                            "line": sub.lineno,
                            "expression": ast.unparse(sub.test),
                            "atoms": _collect_atoms(sub.test),
                            "has_else": True,
                            "_node": sub.test,
                        })
                for child_list_name in ("body", "orelse", "finalbody"):
                    child_list = getattr(stmt, child_list_name, None)
                    if isinstance(child_list, list) and child_list and isinstance(child_list[0], ast.stmt):
                        walk_scope(child_list, fn_name)
                if isinstance(stmt, ast.Try):
                    for handler in stmt.handlers:
                        walk_scope(handler.body, fn_name)

    if isinstance(tree, ast.Module):
        walk_scope(tree.body, "<module>")
    decisions.sort(key=lambda d: (d["line"], d["kind"]))
    return decisions


def _public_decision(d: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in d.items() if k != "_node"}


def enumerate_branches(source: str) -> dict[str, Any]:
    if not isinstance(source, str):
        raise ValueError("source must be a string")
    decisions = _extract_decisions(ast.parse(source))
    return {
        "decision_count": len(decisions),
        "branch_outcomes": len(decisions) * 2,
        "decisions": [_public_decision(d) for d in decisions],
    }


def _mcdc_for_node(node: ast.expr, atoms: list[str], max_atoms: int) -> dict[str, Any]:
    count = len(atoms)
    if count == 0:
        return {"atoms": [], "vectors": [], "covered_atoms": [], "truncated": False}
    if count == 1:
        a = atoms[0]
        r_t = _eval_bool_ast(node, {a: True})
        r_f = _eval_bool_ast(node, {a: False})
        return {
            "atoms": atoms,
            "vectors": [
                {"inputs": {a: True}, "outcome": r_t},
                {"inputs": {a: False}, "outcome": r_f},
            ],
            "covered_atoms": atoms if r_t != r_f else [],
            "truncated": False,
        }
    if count > max_atoms:
        # Emit concise baseline + single-atom toggle hints without exponential blowup.
        base = {a: True for a in atoms}
        rows = [{"inputs": dict(base), "outcome": _eval_bool_ast(node, base)}]
        for a in atoms:
            alt = dict(base)
            alt[a] = False
            rows.append({"inputs": alt, "outcome": _eval_bool_ast(node, alt)})
        return {"atoms": atoms, "vectors": rows, "covered_atoms": atoms, "truncated": True}

    table: list[tuple[dict[str, bool], bool]] = []
    for mask in range(1 << count):
        env = {atoms[i]: bool((mask >> i) & 1) for i in range(count)}
        table.append((env, _eval_bool_ast(node, env)))
    selected_idx: set[int] = set()
    covered: list[str] = []
    for bit_idx, atom in enumerate(atoms):
        step = 1 << bit_idx
        for mask in range(1 << count):
            if mask & step:
                continue
            partner = mask | step
            if table[mask][1] != table[partner][1]:
                selected_idx.add(mask)
                selected_idx.add(partner)
                covered.append(atom)
                break
    vectors = [{"inputs": table[i][0], "outcome": table[i][1]} for i in sorted(selected_idx)]
    return {"atoms": atoms, "vectors": vectors, "covered_atoms": covered, "truncated": False}


def generate_mcdc_vectors(source: str, max_atoms: int = 5) -> dict[str, Any]:
    if not isinstance(source, str):
        raise ValueError("source must be a string")
    if max_atoms < 1 or max_atoms > 8:
        raise ValueError("max_atoms must be between 1 and 8")
    decisions = _extract_decisions(ast.parse(source))
    items: list[dict[str, Any]] = []
    total_vectors = 0
    for d in decisions:
        mc = _mcdc_for_node(d["_node"], d["atoms"], max_atoms)
        total_vectors += len(mc["vectors"])
        items.append({
            "function": d["function"],
            "line": d["line"],
            "kind": d["kind"],
            "expression": d["expression"],
            "atom_count": len(d["atoms"]),
            "vector_count": len(mc["vectors"]),
            "covered_atoms": mc["covered_atoms"],
            "truncated": mc["truncated"],
            "vectors": mc["vectors"],
        })
    return {
        "decision_count": len(items),
        "total_vectors": total_vectors,
        "decisions": items,
    }


def _const_bool_verdict(node: ast.expr) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, bool):
        return "always_true" if node.value else "always_false"
    if isinstance(node, ast.BoolOp):
        vals = [_const_bool_verdict(v) for v in node.values]
        if isinstance(node.op, ast.And) and "always_false" in vals:
            return "always_false"
        if isinstance(node.op, ast.Or) and "always_true" in vals:
            return "always_true"
        texts = [ast.unparse(v) for v in node.values]
        for t in texts:
            if f"not {t}" in texts or (t.startswith("not ") and t[4:] in texts):
                return "always_false" if isinstance(node.op, ast.And) else "always_true"
    return None


def detect_dead_branches(source: str) -> dict[str, Any]:
    if not isinstance(source, str):
        raise ValueError("source must be a string")
    decisions = _extract_decisions(ast.parse(source))
    dead: list[dict[str, Any]] = []
    for d in decisions:
        verdict = _const_bool_verdict(d["_node"])
        if verdict is not None:
            dead.append({
                "function": d["function"],
                "line": d["line"],
                "kind": d["kind"],
                "expression": d["expression"],
                "verdict": verdict,
                "hint": "Remove unreachable branch or replace placeholder condition.",
            })
    return {"dead_branch_count": len(dead), "dead_branches": dead}


def summarize_test_obligations(source: str) -> dict[str, Any]:
    mc = generate_mcdc_vectors(source)
    by_fn: dict[str, dict[str, Any]] = {}
    for d in mc["decisions"]:
        bucket = by_fn.setdefault(d["function"], {
            "function": d["function"],
            "decision_count": 0,
            "total_atoms": 0,
            "mcdc_vectors": 0,
        })
        bucket["decision_count"] += 1
        bucket["total_atoms"] += d["atom_count"]
        bucket["mcdc_vectors"] += d["vector_count"]
    rows = []
    for bucket in by_fn.values():
        vecs = bucket["mcdc_vectors"]
        priority = "high" if vecs >= 8 else ("medium" if vecs >= 4 else "low")
        bucket["priority"] = priority
        rows.append(bucket)
    rows.sort(key=lambda r: (-r["mcdc_vectors"], r["function"]))
    return {"function_count": len(rows), "total_vectors": mc["total_vectors"], "functions": rows}


def export_branch_checklist(source: str) -> dict[str, Any]:
    mc = generate_mcdc_vectors(source)
    lines = ["# Branch & MC/DC Test Checklist", ""]
    for d in mc["decisions"]:
        lines.append(f"- [ ] `{d['function']}:{d['line']}` ({d['kind']}) `{d['expression']}` — {d['vector_count']} vectors")
    if not mc["decisions"]:
        lines.append("No conditional branches discovered.")
    return {"decision_count": mc["decision_count"], "markdown": "\n".join(lines)}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    params = args or {}
    try:
        if name == "enumerate_branches":
            result = enumerate_branches(source=params["source"])
        elif name == "generate_mcdc_vectors":
            result = generate_mcdc_vectors(
                source=params["source"],
                max_atoms=int(params.get("max_atoms", 5)),
            )
        elif name == "detect_dead_branches":
            result = detect_dead_branches(source=params["source"])
        elif name == "summarize_test_obligations":
            result = summarize_test_obligations(source=params["source"])
        elif name == "export_branch_checklist":
            result = export_branch_checklist(source=params["source"])
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, ValueError, TypeError, SyntaxError) as err:
        return {"ok": False, "error": str(err)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Python Branch & MC/DC QA CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available tools as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.print_help(sys.stderr)
        return 2
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as err:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {err}"}))
        return 1
    out = handle_tool(ns.tool, parsed_args)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
