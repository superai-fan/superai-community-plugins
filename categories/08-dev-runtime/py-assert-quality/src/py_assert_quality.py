"""Pure-Python AST test-assertion quality linter (superai-py-assert-quality)."""

from __future__ import annotations

import argparse
import ast
import json
import sys
from typing import Any

PLUGIN_ID = "superai-py-assert-quality"

_SEVERITY_WEIGHTS = {"high": 16, "medium": 10, "low": 4}
_ASSERT_PREFIXES = ("assert_", "assert")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_assertions",
        "description": "Audit Python test source for AQ001-AQ007 assertion quality issues.",
        "inputSchema": {
            "type": "object",
            "properties": {"source": {"type": "string"}},
            "required": ["source"],
        },
    },
    {
        "name": "audit_assertions_batch",
        "description": "Audit multiple {path, source} test files and rank assertion quality scores.",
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
        "name": "score_test_density",
        "description": "Compute per-test assertion counts, weak-assert ratios, and strength tiers.",
        "inputSchema": {
            "type": "object",
            "properties": {"source": {"type": "string"}},
            "required": ["source"],
        },
    },
    {
        "name": "find_zero_assert_tests",
        "description": "List test_* functions with zero assert statements or raises checks.",
        "inputSchema": {
            "type": "object",
            "properties": {"source": {"type": "string"}},
            "required": ["source"],
        },
    },
    {
        "name": "suggest_assert_fixes",
        "description": "Generate concrete replacement snippets for flagged test assertions.",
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
    symbol: str,
    message: str,
    suggestion: str,
) -> dict[str, Any]:
    return {
        "rule": rule,
        "severity": severity,
        "line": lineno,
        "symbol": symbol,
        "message": message,
        "suggestion": suggestion,
    }


def _contains_float_literal(node: ast.AST) -> bool:
    for sub in ast.walk(node):
        if isinstance(sub, ast.Constant) and isinstance(sub.value, float):
            return True
    return False


def _is_len_call(node: ast.AST) -> bool:
    return isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "len"


def _is_pytest_raises(call: ast.Call) -> bool:
    if isinstance(call.func, ast.Attribute) and call.func.attr == "raises":
        if isinstance(call.func.value, ast.Name) and call.func.value.id == "pytest":
            return True
    return isinstance(call.func, ast.Name) and call.func.id == "raises"


def _inspect_assert_stmt(
    stmt: ast.Assert,
    fn_name: str,
    findings: list[dict[str, Any]],
) -> bool:
    test = stmt.test
    weak = False
    if isinstance(test, ast.Constant) and bool(test.value):
        weak = True
        findings.append(_make_finding(
            "AQ001", "high", stmt.lineno, fn_name,
            f"Constant truthy assertion 'assert {ast.unparse(test)}' always passes.",
            "Replace with a real check against the computed result.",
        ))
    elif isinstance(test, ast.Compare) and len(test.ops) == 1 and len(test.comparators) == 1:
        op = test.ops[0]
        left = test.left
        right = test.comparators[0]
        lhs_txt = ast.unparse(left)
        rhs_txt = ast.unparse(right)
        if lhs_txt == rhs_txt and isinstance(op, (ast.Eq, ast.Is, ast.LtE, ast.GtE)):
            weak = True
            findings.append(_make_finding(
                "AQ002", "high", stmt.lineno, fn_name,
                f"Self-comparison tautology 'assert {lhs_txt} {ast.unparse(test)[len(lhs_txt)+1:]}' always passes.",
                "Compare against an independent expected literal or oracle value.",
            ))
        elif isinstance(op, ast.Eq) and (_contains_float_literal(left) or _contains_float_literal(right)):
            weak = True
            findings.append(_make_finding(
                "AQ003", "medium", stmt.lineno, fn_name,
                f"Direct float equality 'assert {lhs_txt} == {rhs_txt}' is sensitive to rounding.",
                f"assert {lhs_txt} == pytest.approx({rhs_txt})",
            ))
        elif (
            _is_len_call(left)
            and isinstance(op, ast.GtE)
            and isinstance(right, ast.Constant)
            and right.value == 0
        ):
            weak = True
            findings.append(_make_finding(
                "AQ006", "medium", stmt.lineno, fn_name,
                f"Always-true length assertion 'assert {lhs_txt} >= 0'.",
                f"Assert an exact count or 'assert {lhs_txt} > 0'.",
            ))
    elif _is_len_call(test):
        weak = True
        arg_txt = ast.unparse(test.args[0]) if test.args else "items"
        findings.append(_make_finding(
            "AQ006", "low", stmt.lineno, fn_name,
            f"Bare truthiness length check 'assert len({arg_txt})' obscures expected size.",
            f"assert len({arg_txt}) >= 1  # or exact expected length",
        ))
    elif (
        isinstance(test, ast.UnaryOp)
        and isinstance(test.op, ast.Not)
        and isinstance(test.operand, ast.Compare)
        and len(test.operand.ops) == 1
        and isinstance(test.operand.ops[0], ast.Eq)
    ):
        lhs_txt = ast.unparse(test.operand.left)
        rhs_txt = ast.unparse(test.operand.comparators[0])
        findings.append(_make_finding(
            "AQ007", "low", stmt.lineno, fn_name,
            f"Negated equality 'assert not ({lhs_txt} == {rhs_txt})' is harder to read.",
            f"assert {lhs_txt} != {rhs_txt}",
        ))
    return weak


def _collect_test_functions(tree: ast.AST) -> list[ast.FunctionDef | ast.AsyncFunctionDef]:
    tests = [
        node for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test")
    ]
    tests.sort(key=lambda fn: fn.lineno)
    return tests


def _analyze_tree(source: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    if not isinstance(source, str):
        raise ValueError("source must be a string")
    tree = ast.parse(source)
    findings: list[dict[str, Any]] = []
    density_rows: list[dict[str, Any]] = []
    for fn in _collect_test_functions(tree):
        assert_count = 0
        weak_count = 0
        raises_count = 0
        helper_asserts = 0
        for node in ast.walk(fn):
            if isinstance(node, ast.Assert):
                assert_count += 1
                if _inspect_assert_stmt(node, fn.name, findings):
                    weak_count += 1
            elif isinstance(node, ast.Call):
                if _is_pytest_raises(node):
                    raises_count += 1
                    has_match = any(kw.arg == "match" for kw in node.keywords)
                    if not has_match:
                        exc_txt = ast.unparse(node.args[0]) if node.args else "Exception"
                        findings.append(_make_finding(
                            "AQ004", "medium", node.lineno, fn.name,
                            f"pytest.raises({exc_txt}) omits match= regex validation.",
                            f'pytest.raises({exc_txt}, match="expected error text")',
                        ))
                        weak_count += 1
                elif isinstance(node.func, ast.Attribute) and node.func.attr.startswith(_ASSERT_PREFIXES):
                    helper_asserts += 1
        total_checks = assert_count + raises_count + helper_asserts
        if total_checks == 0:
            findings.append(_make_finding(
                "AQ005", "high", fn.lineno, fn.name,
                f"Test function '{fn.name}' contains zero assertions.",
                "Add at least one assert or pytest.raises(...) verification.",
            ))
        weak_ratio = round(weak_count / total_checks, 2) if total_checks else 1.0
        tier = "weak" if total_checks == 0 or weak_ratio >= 0.5 else ("moderate" if weak_count > 0 else "strong")
        density_rows.append({
            "test": fn.name,
            "line": fn.lineno,
            "assert_count": total_checks,
            "weak_count": weak_count,
            "weak_ratio": weak_ratio,
            "strength_tier": tier,
        })
    findings.sort(key=lambda f: (f["line"], f["rule"]))
    return findings, density_rows


def audit_assertions(source: str) -> dict[str, Any]:
    findings, rows = _analyze_tree(source)
    penalty = sum(_SEVERITY_WEIGHTS.get(f["severity"], 4) for f in findings)
    score = max(0, 100 - penalty)
    by_rule: dict[str, int] = {}
    for f in findings:
        by_rule[f["rule"]] = by_rule.get(f["rule"], 0) + 1
    return {
        "score": score,
        "test_count": len(rows),
        "finding_count": len(findings),
        "by_rule": by_rule,
        "findings": findings,
    }


def audit_assertions_batch(files: list[dict[str, Any]]) -> dict[str, Any]:
    if not isinstance(files, list) or not files:
        raise ValueError("files must be a non-empty list")
    ranked: list[dict[str, Any]] = []
    for entry in files:
        path = str(entry.get("path", "<unknown>"))
        rep = audit_assertions(entry.get("source", ""))
        ranked.append({
            "path": path,
            "score": rep["score"],
            "test_count": rep["test_count"],
            "finding_count": rep["finding_count"],
        })
    ranked.sort(key=lambda r: (r["score"], -r["finding_count"], r["path"]))
    return {
        "file_count": len(ranked),
        "average_score": round(sum(r["score"] for r in ranked) / len(ranked), 2),
        "ranked_files": ranked,
    }


def score_test_density(source: str) -> dict[str, Any]:
    _, rows = _analyze_tree(source)
    return {
        "test_count": len(rows),
        "strong_tests": sum(1 for r in rows if r["strength_tier"] == "strong"),
        "weak_tests": sum(1 for r in rows if r["strength_tier"] == "weak"),
        "tests": rows,
    }


def find_zero_assert_tests(source: str) -> dict[str, Any]:
    findings, _ = _analyze_tree(source)
    zeros = [f for f in findings if f["rule"] == "AQ005"]
    return {"zero_assert_count": len(zeros), "tests": [z["symbol"] for z in zeros], "findings": zeros}


def suggest_assert_fixes(source: str) -> dict[str, Any]:
    findings, _ = _analyze_tree(source)
    fixes = [
        {"line": f["line"], "rule": f["rule"], "test": f["symbol"], "suggested_fix": f["suggestion"]}
        for f in findings
    ]
    return {"fix_count": len(fixes), "fixes": fixes}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    params = args or {}
    try:
        if name == "audit_assertions":
            result = audit_assertions(source=params["source"])
        elif name == "audit_assertions_batch":
            result = audit_assertions_batch(files=params["files"])
        elif name == "score_test_density":
            result = score_test_density(source=params["source"])
        elif name == "find_zero_assert_tests":
            result = find_zero_assert_tests(source=params["source"])
        elif name == "suggest_assert_fixes":
            result = suggest_assert_fixes(source=params["source"])
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, ValueError, TypeError, SyntaxError) as err:
        return {"ok": False, "error": str(err)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Python Test Assertion Quality Linter CLI")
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
