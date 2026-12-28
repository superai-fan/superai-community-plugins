"""Pure-Python AST generator & async-generator lifecycle auditor (superai-py-coroutine-ast)."""

from __future__ import annotations

import argparse
import ast
import json
import sys
from typing import Any

PLUGIN_ID = "superai-py-coroutine-ast"

_SEVERITY_WEIGHTS = {"high": 18, "medium": 10, "low": 4}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_generators",
        "description": "Audit sync and async generators for CG001-CG006 lifecycle issues.",
        "inputSchema": {
            "type": "object",
            "properties": {"source": {"type": "string"}},
            "required": ["source"],
        },
    },
    {
        "name": "audit_generators_batch",
        "description": "Scan multiple {path, source} Python files and rank generator hygiene scores.",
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
                }
            },
            "required": ["files"],
        },
    },
    {
        "name": "extract_generator_inventory",
        "description": "List sync/async generators with yield, yield from, and try/finally counts.",
        "inputSchema": {
            "type": "object",
            "properties": {"source": {"type": "string"}},
            "required": ["source"],
        },
    },
    {
        "name": "check_async_gen_usage",
        "description": "Check async for vs sync for usage against module-local async generators.",
        "inputSchema": {
            "type": "object",
            "properties": {"source": {"type": "string"}},
            "required": ["source"],
        },
    },
    {
        "name": "summarize_lifecycle_risk",
        "description": "Return risk tier, generator counts, and rule breakdown for Python source.",
        "inputSchema": {
            "type": "object",
            "properties": {"source": {"type": "string"}},
            "required": ["source"],
        },
    },
]


def _is_generator(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    for node in ast.walk(fn):
        if node is not fn and isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        if isinstance(node, (ast.Yield, ast.YieldFrom)):
            return True
    return False


def _direct_nodes(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> list[ast.AST]:
    collected: list[ast.AST] = []

    def visit(node: ast.AST) -> None:
        if node is not fn and isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            return
        collected.append(node)
        for child in ast.iter_child_nodes(node):
            visit(child)

    visit(fn)
    return collected


def _make_finding(rule: str, severity: str, lineno: int, symbol: str, message: str, hint: str) -> dict[str, Any]:
    return {"rule": rule, "severity": severity, "line": lineno, "symbol": symbol, "message": message, "hint": hint}


def _iter_generators(tree: ast.AST) -> list[tuple[ast.FunctionDef | ast.AsyncFunctionDef, bool]]:
    out: list[tuple[ast.FunctionDef | ast.AsyncFunctionDef, bool]] = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and _is_generator(node):
            out.append((node, isinstance(node, ast.AsyncFunctionDef)))
    out.sort(key=lambda item: (item[0].lineno, item[0].name))
    return out


def extract_generator_inventory(source: str) -> dict[str, Any]:
    if not isinstance(source, str):
        raise ValueError("source must be a string")
    tree = ast.parse(source)
    rows: list[dict[str, Any]] = []
    for fn, is_async in _iter_generators(tree):
        nodes = _direct_nodes(fn)
        yield_count = sum(1 for n in nodes if isinstance(n, ast.Yield))
        yield_from_count = sum(1 for n in nodes if isinstance(n, ast.YieldFrom))
        try_finally_count = sum(1 for n in nodes if isinstance(n, ast.Try) and bool(n.finalbody))
        rows.append({
            "name": fn.name,
            "line": fn.lineno,
            "is_async": is_async,
            "yield_count": yield_count,
            "yield_from_count": yield_from_count,
            "try_finally_count": try_finally_count,
        })
    return {
        "generator_count": len(rows),
        "async_generator_count": sum(1 for r in rows if r["is_async"]),
        "generators": rows,
    }


def _check_async_gen_for_loops(tree: ast.AST, async_gen_names: set[str], findings: list[dict[str, Any]]) -> None:
    if not async_gen_names:
        return
    for node in ast.walk(tree):
        if isinstance(node, ast.For) and isinstance(node.iter, ast.Call):
            if isinstance(node.iter.func, ast.Name) and node.iter.func.id in async_gen_names:
                findings.append(_make_finding(
                    "CG005", "high", node.lineno, node.iter.func.id,
                    f"Sync 'for' iterates over async generator '{node.iter.func.id}()'.",
                    f"Use 'async for ... in {node.iter.func.id}(...):' inside an async def.",
                ))


def audit_generators(source: str) -> dict[str, Any]:
    if not isinstance(source, str):
        raise ValueError("source must be a string")
    tree = ast.parse(source)
    gens = _iter_generators(tree)
    async_names = {fn.name for fn, is_async in gens if is_async}
    findings: list[dict[str, Any]] = []

    for fn, is_async in gens:
        nodes = _direct_nodes(fn)
        for node in nodes:
            if isinstance(node, ast.Raise) and node.exc is not None:
                exc_name = node.exc.func.id if isinstance(node.exc, ast.Call) and isinstance(node.exc.func, ast.Name) else (
                    node.exc.id if isinstance(node.exc, ast.Name) else ""
                )
                if exc_name == "StopIteration":
                    findings.append(_make_finding(
                        "CG001", "high", node.lineno, fn.name,
                        f"Explicit 'raise StopIteration' inside generator '{fn.name}' violates PEP 479.",
                        "Use a plain 'return' statement to terminate the generator cleanly.",
                    ))
            elif isinstance(node, ast.Try) and node.finalbody:
                has_yield = any(isinstance(sub, (ast.Yield, ast.YieldFrom)) for stmt in node.body for sub in ast.walk(stmt))
                if has_yield:
                    findings.append(_make_finding(
                        "CG002", "medium", node.lineno, fn.name,
                        f"'yield' inside try/finally in '{fn.name}' delays cleanup until GC or close().",
                        "Document explicit closing or wrap consumer with contextlib.closing/aclosing.",
                    ))
            elif isinstance(node, ast.With):
                has_yield = any(isinstance(sub, (ast.Yield, ast.YieldFrom)) for stmt in node.body for sub in ast.walk(stmt))
                if has_yield:
                    findings.append(_make_finding(
                        "CG006", "low", node.lineno, fn.name,
                        f"Resource 'with' block spans across 'yield' in '{fn.name}'.",
                        "Ensure callers close the generator explicitly when aborting iteration early.",
                    ))
            elif isinstance(node, ast.For) and not node.orelse and len(node.body) == 1:
                sole = node.body[0]
                if (
                    not is_async
                    and isinstance(sole, ast.Expr)
                    and isinstance(sole.value, ast.Yield)
                    and sole.value.value is not None
                    and isinstance(node.target, ast.Name)
                    and isinstance(sole.value.value, ast.Name)
                    and node.target.id == sole.value.value.id
                ):
                    findings.append(_make_finding(
                        "CG003", "low", node.lineno, fn.name,
                        f"Forwarding loop in '{fn.name}' can use 'yield from {ast.unparse(node.iter)}'.",
                        f"yield from {ast.unparse(node.iter)}",
                    ))
            elif is_async and isinstance(node, ast.Return) and node.value is not None:
                findings.append(_make_finding(
                    "CG004", "high", node.lineno, fn.name,
                    f"Async generator '{fn.name}' uses 'return <value>', which is invalid in Python.",
                    "Use bare 'return' without a value in async generators.",
                ))
            elif is_async and isinstance(node, ast.YieldFrom):
                findings.append(_make_finding(
                    "CG004", "high", node.lineno, fn.name,
                    f"Async generator '{fn.name}' uses 'yield from', which is unsupported in async def.",
                    "Replace with 'async for item in source: yield item'.",
                ))

    _check_async_gen_for_loops(tree, async_names, findings)
    findings.sort(key=lambda f: (f["line"], f["rule"], f["symbol"]))
    penalty = sum(_SEVERITY_WEIGHTS.get(f["severity"], 4) for f in findings)
    score = max(0, 100 - penalty)
    by_rule: dict[str, int] = {}
    for f in findings:
        by_rule[f["rule"]] = by_rule.get(f["rule"], 0) + 1
    return {
        "score": score,
        "generator_count": len(gens),
        "finding_count": len(findings),
        "by_rule": by_rule,
        "findings": findings,
    }


def check_async_gen_usage(source: str) -> dict[str, Any]:
    rep = audit_generators(source)
    hits = [f for f in rep["findings"] if f["rule"] in {"CG004", "CG005"}]
    return {"issue_count": len(hits), "findings": hits}


def summarize_lifecycle_risk(source: str) -> dict[str, Any]:
    rep = audit_generators(source)
    inv = extract_generator_inventory(source)
    tier = "clean" if rep["score"] >= 90 else ("moderate" if rep["score"] >= 70 else "high_risk")
    return {
        "score": rep["score"],
        "risk_tier": tier,
        "generator_count": inv["generator_count"],
        "async_generator_count": inv["async_generator_count"],
        "by_rule": rep["by_rule"],
    }


def audit_generators_batch(files: list[dict[str, Any]]) -> dict[str, Any]:
    if not isinstance(files, list) or not files:
        raise ValueError("files must be a non-empty list")
    rows: list[dict[str, Any]] = []
    for entry in files:
        path = str(entry.get("path", "<unknown>"))
        rep = audit_generators(entry.get("source", ""))
        rows.append({"path": path, "score": rep["score"], "finding_count": rep["finding_count"], "by_rule": rep["by_rule"]})
    rows.sort(key=lambda r: (r["score"], -r["finding_count"], r["path"]))
    return {
        "file_count": len(rows),
        "average_score": round(sum(r["score"] for r in rows) / len(rows), 2),
        "ranked_files": rows,
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    params = args or {}
    try:
        if name == "audit_generators":
            result = audit_generators(source=params["source"])
        elif name == "audit_generators_batch":
            result = audit_generators_batch(files=params["files"])
        elif name == "extract_generator_inventory":
            result = extract_generator_inventory(source=params["source"])
        elif name == "check_async_gen_usage":
            result = check_async_gen_usage(source=params["source"])
        elif name == "summarize_lifecycle_risk":
            result = summarize_lifecycle_risk(source=params["source"])
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, ValueError, TypeError, SyntaxError) as err:
        return {"ok": False, "error": str(err)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Python Generator & Async-Gen AST CLI")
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
