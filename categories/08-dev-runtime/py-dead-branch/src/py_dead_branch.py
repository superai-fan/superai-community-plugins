"""Pure-Python AST constant-folding & dead-branch detector (superai-py-dead-branch)."""

from __future__ import annotations

import argparse
import ast
import json
import operator
import sys
from typing import Any

PLUGIN_ID = "superai-py-dead-branch"

_TERMINATORS = (ast.Return, ast.Raise, ast.Break, ast.Continue)
_SEVERITY_WEIGHTS = {"high": 16, "medium": 10, "low": 4}
_BIN_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
}
_CMP_OPS = {
    ast.Eq: operator.eq,
    ast.NotEq: operator.ne,
    ast.Lt: operator.lt,
    ast.LtE: operator.le,
    ast.Gt: operator.gt,
    ast.GtE: operator.ge,
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "detect_dead_branches",
        "description": "Audit Python source for DB001-DB005 dead and constant branches.",
        "inputSchema": {
            "type": "object",
            "properties": {"source": {"type": "string"}},
            "required": ["source"],
        },
    },
    {
        "name": "detect_dead_batch",
        "description": "Scan multiple {path, source} Python files and rank dead-branch scores.",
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
        "name": "find_unreachable_stmts",
        "description": "List statements unreachable after return/raise/break/continue.",
        "inputSchema": {
            "type": "object",
            "properties": {"source": {"type": "string"}},
            "required": ["source"],
        },
    },
    {
        "name": "fold_constants",
        "description": "Safely fold constant arithmetic, comparison, and boolean expressions.",
        "inputSchema": {
            "type": "object",
            "properties": {"source": {"type": "string"}},
            "required": ["source"],
        },
    },
    {
        "name": "summarize_branch_health",
        "description": "Return rule counts, unreachable line count, and cleanup priority tier.",
        "inputSchema": {
            "type": "object",
            "properties": {"source": {"type": "string"}},
            "required": ["source"],
        },
    },
]


_SENTINEL = object()


def _safe_fold(node: ast.AST) -> Any:
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.UnaryOp):
        val = _safe_fold(node.operand)
        if val is _SENTINEL:
            return _SENTINEL
        if isinstance(node.op, ast.Not):
            return not val
        if isinstance(node.op, ast.USub) and isinstance(val, (int, float)) and not isinstance(val, bool):
            return -val
        if isinstance(node.op, ast.UAdd) and isinstance(val, (int, float)) and not isinstance(val, bool):
            return +val
        return _SENTINEL
    if isinstance(node, ast.BinOp) and type(node.op) in _BIN_OPS:
        left = _safe_fold(node.left)
        right = _safe_fold(node.right)
        if left is _SENTINEL or right is _SENTINEL:
            return _SENTINEL
        if isinstance(left, (int, float)) and isinstance(right, (int, float)):
            if isinstance(node.op, (ast.FloorDiv, ast.Mod)) and right == 0:
                return _SENTINEL
            return _BIN_OPS[type(node.op)](left, right)
        return _SENTINEL
    if isinstance(node, ast.Compare) and len(node.ops) == 1 and len(node.comparators) == 1:
        op_fn = _CMP_OPS.get(type(node.ops[0]))
        if op_fn is None:
            return _SENTINEL
        left = _safe_fold(node.left)
        right = _safe_fold(node.comparators[0])
        if left is _SENTINEL or right is _SENTINEL:
            return _SENTINEL
        try:
            return bool(op_fn(left, right))
        except TypeError:
            return _SENTINEL
    if isinstance(node, ast.BoolOp):
        vals = [_safe_fold(v) for v in node.values]
        if isinstance(node.op, ast.And):
            if any(v is not _SENTINEL and not v for v in vals):
                return False
            if all(v is not _SENTINEL for v in vals):
                return bool(all(vals))
        elif isinstance(node.op, ast.Or):
            if any(v is not _SENTINEL and v for v in vals):
                return True
            if all(v is not _SENTINEL for v in vals):
                return bool(any(vals))
    return _SENTINEL


def _tautology_reason(node: ast.expr) -> str | None:
    if isinstance(node, ast.Compare) and len(node.ops) == 1 and len(node.comparators) == 1:
        if ast.unparse(node.left) == ast.unparse(node.comparators[0]):
            if isinstance(node.ops[0], (ast.Eq, ast.Is, ast.LtE, ast.GtE)):
                return "always_true"
            if isinstance(node.ops[0], (ast.NotEq, ast.IsNot, ast.Lt, ast.Gt)):
                return "always_false"
    if isinstance(node, ast.BoolOp):
        texts = [ast.unparse(v) for v in node.values]
        for txt in texts:
            if f"not {txt}" in texts or (txt.startswith("not ") and txt[4:] in texts):
                return "always_false" if isinstance(node.op, ast.And) else "always_true"
    return None


def _make_finding(rule: str, severity: str, lineno: int, message: str, expr: str = "") -> dict[str, Any]:
    return {"rule": rule, "severity": severity, "line": lineno, "expression": expr, "message": message}


def _scan_stmts(stmts: list[ast.stmt], findings: list[dict[str, Any]]) -> None:
    terminated_at: int | None = None
    for stmt in stmts:
        if terminated_at is not None:
            findings.append(_make_finding(
                "DB001", "high", stmt.lineno,
                f"Unreachable statement after terminator at line {terminated_at}.",
                ast.unparse(stmt).splitlines()[0][:80],
            ))
            continue
        if isinstance(stmt, _TERMINATORS):
            terminated_at = stmt.lineno
            continue
        if isinstance(stmt, ast.If):
            seen_tests: set[str] = set()
            cur: ast.If | None = stmt
            while cur is not None:
                test_txt = ast.unparse(cur.test)
                folded = _safe_fold(cur.test)
                if folded is not _SENTINEL:
                    verdict = "always_true" if bool(folded) else "always_false"
                    findings.append(_make_finding(
                        "DB002", "medium", cur.lineno,
                        f"Constant branch condition '{test_txt}' evaluates to {verdict}.",
                        test_txt,
                    ))
                else:
                    taut = _tautology_reason(cur.test)
                    if taut is not None:
                        findings.append(_make_finding(
                            "DB004", "medium", cur.lineno,
                            f"Boolean condition '{test_txt}' is {taut}.",
                            test_txt,
                        ))
                if test_txt in seen_tests:
                    findings.append(_make_finding(
                        "DB003", "high", cur.lineno,
                        f"Duplicate condition '{test_txt}' in if/elif chain is unreachable.",
                        test_txt,
                    ))
                seen_tests.add(test_txt)
                if len(cur.body) == 1 and isinstance(cur.body[0], ast.Pass) and not cur.orelse:
                    findings.append(_make_finding(
                        "DB005", "low", cur.lineno,
                        f"Empty pass-only branch 'if {test_txt}: pass' has no effect.",
                        test_txt,
                    ))
                _scan_stmts(cur.body, findings)
                if len(cur.orelse) == 1 and isinstance(cur.orelse[0], ast.If):
                    cur = cur.orelse[0]
                else:
                    _scan_stmts(cur.orelse, findings)
                    cur = None
        elif isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            _scan_stmts(stmt.body, findings)
        elif isinstance(stmt, (ast.For, ast.AsyncFor, ast.While, ast.With, ast.AsyncWith)):
            if isinstance(stmt, ast.While):
                folded = _safe_fold(stmt.test)
                if folded is not _SENTINEL and not bool(folded):
                    findings.append(_make_finding(
                        "DB002", "medium", stmt.lineno,
                        f"Loop 'while {ast.unparse(stmt.test)}:' never executes.",
                        ast.unparse(stmt.test),
                    ))
            _scan_stmts(stmt.body, findings)
            if hasattr(stmt, "orelse"):
                _scan_stmts(stmt.orelse, findings)
        elif isinstance(stmt, ast.Try):
            _scan_stmts(stmt.body, findings)
            for handler in stmt.handlers:
                _scan_stmts(handler.body, findings)
            _scan_stmts(stmt.orelse, findings)
            _scan_stmts(stmt.finalbody, findings)


def detect_dead_branches(source: str) -> dict[str, Any]:
    if not isinstance(source, str):
        raise ValueError("source must be a string")
    tree = ast.parse(source)
    findings: list[dict[str, Any]] = []
    if isinstance(tree, ast.Module):
        _scan_stmts(tree.body, findings)
    findings.sort(key=lambda f: (f["line"], f["rule"]))
    penalty = sum(_SEVERITY_WEIGHTS.get(f["severity"], 4) for f in findings)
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


def detect_dead_batch(files: list[dict[str, Any]]) -> dict[str, Any]:
    if not isinstance(files, list) or not files:
        raise ValueError("files must be a non-empty list")
    rows: list[dict[str, Any]] = []
    for entry in files:
        path = str(entry.get("path", "<unknown>"))
        rep = detect_dead_branches(entry.get("source", ""))
        rows.append({"path": path, "score": rep["score"], "finding_count": rep["finding_count"], "by_rule": rep["by_rule"]})
    rows.sort(key=lambda r: (r["score"], -r["finding_count"], r["path"]))
    return {
        "file_count": len(rows),
        "average_score": round(sum(r["score"] for r in rows) / len(rows), 2),
        "ranked_files": rows,
    }


def find_unreachable_stmts(source: str) -> dict[str, Any]:
    rep = detect_dead_branches(source)
    hits = [f for f in rep["findings"] if f["rule"] == "DB001"]
    return {"unreachable_count": len(hits), "findings": hits}


def fold_constants(source: str) -> dict[str, Any]:
    if not isinstance(source, str):
        raise ValueError("source must be a string")
    tree = ast.parse(source)
    folded_items: list[dict[str, Any]] = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.BinOp, ast.Compare, ast.BoolOp)):
            val = _safe_fold(node)
            if val is not _SENTINEL:
                folded_items.append({
                    "line": getattr(node, "lineno", 0),
                    "expression": ast.unparse(node),
                    "folded_value": val,
                })
    folded_items.sort(key=lambda item: (item["line"], item["expression"]))
    return {"folded_count": len(folded_items), "items": folded_items}


def summarize_branch_health(source: str) -> dict[str, Any]:
    rep = detect_dead_branches(source)
    tier = "clean" if rep["score"] >= 90 else ("moderate" if rep["score"] >= 70 else "needs_cleanup")
    return {
        "score": rep["score"],
        "tier": tier,
        "finding_count": rep["finding_count"],
        "unreachable_lines": rep["by_rule"].get("DB001", 0),
        "by_rule": rep["by_rule"],
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    params = args or {}
    try:
        if name == "detect_dead_branches":
            result = detect_dead_branches(source=params["source"])
        elif name == "detect_dead_batch":
            result = detect_dead_batch(files=params["files"])
        elif name == "find_unreachable_stmts":
            result = find_unreachable_stmts(source=params["source"])
        elif name == "fold_constants":
            result = fold_constants(source=params["source"])
        elif name == "summarize_branch_health":
            result = summarize_branch_health(source=params["source"])
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, ValueError, TypeError, SyntaxError) as err:
        return {"ok": False, "error": str(err)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Python Dead Branch & Folding QA CLI")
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
