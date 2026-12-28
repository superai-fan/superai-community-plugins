"""Pure-Python AST comprehension & loop-refactor linter (superai-py-comprehen-lint)."""

from __future__ import annotations

import argparse
import ast
import json
import sys
from typing import Any

PLUGIN_ID = "superai-py-comprehen-lint"

_REDUCTION_FUNCS = frozenset({"any", "all", "sum", "min", "max", "tuple", "frozenset", "set"})
_SEVERITY_WEIGHTS = {"high": 15, "medium": 10, "low": 5}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "lint_loops",
        "description": "Run CL001-CL007 loop and comprehension checks on Python source.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "max_generators": {"type": "integer", "default": 2},
            },
            "required": ["source"],
        },
    },
    {
        "name": "lint_loops_batch",
        "description": "Audit multiple {path, source} Python files and rank loop scores.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {"path": {"type": "string"}, "source": {"type": "string"}},
                        "required": ["path", "source"],
                    },
                },
                "max_generators": {"type": "integer", "default": 2},
            },
            "required": ["files"],
        },
    },
    {
        "name": "find_eager_allocations",
        "description": "Detect eager list comprehensions allocated inside reductions or join().",
        "inputSchema": {
            "type": "object",
            "properties": {"source": {"type": "string"}},
            "required": ["source"],
        },
    },
    {
        "name": "suggest_refactors",
        "description": "Emit comprehension/generator replacement snippets for CL001-CL007 findings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "max_generators": {"type": "integer", "default": 2},
            },
            "required": ["source"],
        },
    },
    {
        "name": "score_pythonic_loops",
        "description": "Compute loop hygiene score, total findings, and per-rule counts.",
        "inputSchema": {
            "type": "object",
            "properties": {"source": {"type": "string"}},
            "required": ["source"],
        },
    },
]


def _make_finding(
    rule: str,
    severity: str,
    lineno: int,
    message: str,
    suggestion: str,
) -> dict[str, Any]:
    return {
        "rule": rule,
        "severity": severity,
        "line": lineno,
        "message": message,
        "suggestion": suggestion,
    }


def _unwrap_optional_if(body: list[ast.stmt]) -> tuple[ast.stmt | None, str | None]:
    if len(body) != 1:
        return None, None
    sole = body[0]
    if isinstance(sole, ast.If) and not sole.orelse and len(sole.body) == 1:
        return sole.body[0], ast.unparse(sole.test)
    return sole, None


def _is_empty_list(node: ast.AST) -> bool:
    return (isinstance(node, ast.List) and len(node.elts) == 0) or (
        isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "list" and not node.args
    )


def _is_empty_set(node: ast.AST) -> bool:
    return isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "set" and not node.args


def _is_empty_dict(node: ast.AST) -> bool:
    return (isinstance(node, ast.Dict) and len(node.keys) == 0) or (
        isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "dict" and not node.args
    )


def _is_zero_const(node: ast.AST) -> bool:
    return isinstance(node, ast.Constant) and type(node.value) in {int, float} and node.value == 0


def _scan_block_pairs(stmts: list[ast.stmt], findings: list[dict[str, Any]]) -> None:
    for idx in range(len(stmts) - 1):
        first = stmts[idx]
        second = stmts[idx + 1]
        if isinstance(first, ast.Assign) and len(first.targets) == 1 and isinstance(first.targets[0], ast.Name):
            var = first.targets[0].id
            init_val = first.value
            if isinstance(second, ast.For) and not second.orelse:
                target_txt = ast.unparse(second.target)
                iter_txt = ast.unparse(second.iter)
                inner, guard_txt = _unwrap_optional_if(second.body)
                if inner is None:
                    continue
                if_clause = f" if {guard_txt}" if guard_txt else ""
                if (
                    isinstance(inner, ast.Expr)
                    and isinstance(inner.value, ast.Call)
                    and isinstance(inner.value.func, ast.Attribute)
                    and isinstance(inner.value.func.value, ast.Name)
                    and inner.value.func.value.id == var
                    and len(inner.value.args) == 1
                ):
                    arg_txt = ast.unparse(inner.value.args[0])
                    if inner.value.func.attr == "append" and _is_empty_list(init_val):
                        findings.append(_make_finding(
                            "CL001", "low", second.lineno,
                            f"Loop appends into '{var}' and can become a list comprehension.",
                            f"{var} = [{arg_txt} for {target_txt} in {iter_txt}{if_clause}]",
                        ))
                    elif inner.value.func.attr == "add" and _is_empty_set(init_val):
                        findings.append(_make_finding(
                            "CL002", "low", second.lineno,
                            f"Loop adds into set '{var}' and can become a set comprehension.",
                            f"{var} = {{{arg_txt} for {target_txt} in {iter_txt}{if_clause}}}",
                        ))
                elif (
                    isinstance(inner, ast.Assign)
                    and len(inner.targets) == 1
                    and isinstance(inner.targets[0], ast.Subscript)
                    and isinstance(inner.targets[0].value, ast.Name)
                    and inner.targets[0].value.id == var
                    and _is_empty_dict(init_val)
                ):
                    key_txt = ast.unparse(inner.targets[0].slice)
                    val_txt = ast.unparse(inner.value)
                    findings.append(_make_finding(
                        "CL003", "low", second.lineno,
                        f"Loop assigns into dict '{var}' and can become a dict comprehension.",
                        f"{var} = {{{key_txt}: {val_txt} for {target_txt} in {iter_txt}{if_clause}}}",
                    ))
                elif (
                    isinstance(inner, ast.AugAssign)
                    and isinstance(inner.target, ast.Name)
                    and inner.target.id == var
                    and isinstance(inner.op, ast.Add)
                    and _is_zero_const(init_val)
                ):
                    rhs_txt = ast.unparse(inner.value)
                    findings.append(_make_finding(
                        "CL006", "medium", second.lineno,
                        f"Loop accumulates numeric total into '{var}' and can use sum().",
                        f"{var} = sum({rhs_txt} for {target_txt} in {iter_txt}{if_clause})",
                    ))
        if (
            isinstance(first, ast.For)
            and not first.orelse
            and len(first.body) == 1
            and isinstance(first.body[0], ast.If)
            and not first.body[0].orelse
            and len(first.body[0].body) == 1
            and isinstance(first.body[0].body[0], ast.Return)
            and isinstance(first.body[0].body[0].value, ast.Constant)
            and isinstance(first.body[0].body[0].value.value, bool)
            and isinstance(second, ast.Return)
            and isinstance(second.value, ast.Constant)
            and isinstance(second.value.value, bool)
        ):
            inner_ret = first.body[0].body[0].value.value
            outer_ret = second.value.value
            if inner_ret != outer_ret:
                cond_txt = ast.unparse(first.body[0].test)
                t_txt = ast.unparse(first.target)
                i_txt = ast.unparse(first.iter)
                if inner_ret is True:
                    repl = f"return any({cond_txt} for {t_txt} in {i_txt})"
                else:
                    repl = f"return all(not ({cond_txt}) for {t_txt} in {i_txt})"
                findings.append(_make_finding(
                    "CL005", "medium", first.lineno,
                    "Early-exit boolean search loop can be expressed with any()/all().",
                    repl,
                ))
    for stmt in stmts:
        for attr in ("body", "orelse", "finalbody"):
            sub = getattr(stmt, attr, None)
            if isinstance(sub, list) and sub and isinstance(sub[0], ast.stmt):
                _scan_block_pairs(sub, findings)
        if isinstance(stmt, ast.Try):
            for handler in stmt.handlers:
                _scan_block_pairs(handler.body, findings)


def _scan_exprs(tree: ast.AST, max_generators: int, findings: list[dict[str, Any]]) -> None:
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and node.args and isinstance(node.args[0], ast.ListComp):
            is_reduction = isinstance(node.func, ast.Name) and node.func.id in _REDUCTION_FUNCS
            is_join = isinstance(node.func, ast.Attribute) and node.func.attr == "join"
            if is_reduction or is_join:
                comp_txt = ast.unparse(node.args[0])
                gen_txt = comp_txt[1:-1] if comp_txt.startswith("[") and comp_txt.endswith("]") else comp_txt
                callee = node.func.id if is_reduction else "join"
                findings.append(_make_finding(
                    "CL004", "medium", node.lineno,
                    f"Eager list comprehension passed to {callee}(); use a generator expression.",
                    f"{ast.unparse(node.func)}({gen_txt})",
                ))
        if isinstance(node, (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
            if len(node.generators) > max_generators:
                findings.append(_make_finding(
                    "CL007", "low", node.lineno,
                    f"Comprehension has {len(node.generators)} chained 'for' clauses (limit {max_generators}).",
                    "Expand into a named helper loop or intermediate generator for readability.",
                ))


def lint_loops(source: str, max_generators: int = 2) -> dict[str, Any]:
    if not isinstance(source, str):
        raise ValueError("source must be a string")
    if max_generators < 1:
        raise ValueError("max_generators must be >= 1")
    tree = ast.parse(source)
    findings: list[dict[str, Any]] = []
    if isinstance(tree, ast.Module):
        _scan_block_pairs(tree.body, findings)
    _scan_exprs(tree, max_generators, findings)
    findings.sort(key=lambda f: (f["line"], f["rule"]))
    penalty = sum(_SEVERITY_WEIGHTS.get(f["severity"], 5) for f in findings)
    score = max(0, 100 - penalty)
    by_rule: dict[str, int] = {}
    for f in findings:
        by_rule[f["rule"]] = by_rule.get(f["rule"], 0) + 1
    return {
        "score": score,
        "finding_count": len(findings),
        "by_rule": by_rule,
        "findings": findings,
    }


def lint_loops_batch(files: list[dict[str, Any]], max_generators: int = 2) -> dict[str, Any]:
    if not isinstance(files, list) or not files:
        raise ValueError("files must be a non-empty list")
    rows: list[dict[str, Any]] = []
    for entry in files:
        path = str(entry.get("path", "<unknown>"))
        rep = lint_loops(entry.get("source", ""), max_generators=max_generators)
        rows.append({
            "path": path,
            "score": rep["score"],
            "finding_count": rep["finding_count"],
            "by_rule": rep["by_rule"],
        })
    rows.sort(key=lambda r: (r["score"], -r["finding_count"], r["path"]))
    return {
        "file_count": len(rows),
        "average_score": round(sum(r["score"] for r in rows) / len(rows), 2),
        "ranked_files": rows,
    }


def find_eager_allocations(source: str) -> dict[str, Any]:
    report = lint_loops(source)
    hits = [f for f in report["findings"] if f["rule"] == "CL004"]
    return {"eager_count": len(hits), "findings": hits}


def suggest_refactors(source: str, max_generators: int = 2) -> dict[str, Any]:
    report = lint_loops(source, max_generators=max_generators)
    refactors = [
        {"line": f["line"], "rule": f["rule"], "replacement": f["suggestion"], "reason": f["message"]}
        for f in report["findings"]
    ]
    return {"score": report["score"], "refactor_count": len(refactors), "refactors": refactors}


def score_pythonic_loops(source: str) -> dict[str, Any]:
    report = lint_loops(source)
    tier = "clean" if report["score"] >= 90 else ("moderate" if report["score"] >= 70 else "needs_refactor")
    return {
        "score": report["score"],
        "tier": tier,
        "finding_count": report["finding_count"],
        "by_rule": report["by_rule"],
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    params = args or {}
    try:
        if name == "lint_loops":
            result = lint_loops(source=params["source"], max_generators=int(params.get("max_generators", 2)))
        elif name == "lint_loops_batch":
            result = lint_loops_batch(files=params["files"], max_generators=int(params.get("max_generators", 2)))
        elif name == "find_eager_allocations":
            result = find_eager_allocations(source=params["source"])
        elif name == "suggest_refactors":
            result = suggest_refactors(source=params["source"], max_generators=int(params.get("max_generators", 2)))
        elif name == "score_pythonic_loops":
            result = score_pythonic_loops(source=params["source"])
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, ValueError, TypeError, SyntaxError) as err:
        return {"ok": False, "error": str(err)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Python Comprehension Loop Linter CLI")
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
