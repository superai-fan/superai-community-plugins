"""Pure-Python AST conditional and boolean simplifier (superai-py-bool-simplifier)."""

from __future__ import annotations

import argparse
import ast
import json
import sys
from typing import Any

PLUGIN_ID = "superai-py-bool-simplifier"

_SEVERITY_WEIGHTS = {"high": 16, "medium": 10, "low": 4}
_NEGATED_CMP_MAP: dict[type[ast.cmpop], str] = {
    ast.Eq: "!=",
    ast.NotEq: "==",
    ast.Is: "is not",
    ast.IsNot: "is",
    ast.In: "not in",
    ast.NotIn: "in",
    ast.Lt: ">=",
    ast.LtE: ">",
    ast.Gt: "<=",
    ast.GtE: "<",
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "analyze_conditionals",
        "description": "Analyze Python source for BL001-BL008 conditional and boolean issues.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "max_depth": {"type": "integer", "default": 3},
                "max_terms": {"type": "integer", "default": 4},
            },
            "required": ["source"],
        },
    },
    {
        "name": "find_de_morgan_candidates",
        "description": "Find negated boolean expressions and generate De Morgan rewrites.",
        "inputSchema": {
            "type": "object",
            "properties": {"source": {"type": "string"}},
            "required": ["source"],
        },
    },
    {
        "name": "suggest_guard_clauses",
        "description": "Identify arrow-shaped functions and nested ifs suited for early returns.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "min_depth": {"type": "integer", "default": 2},
            },
            "required": ["source"],
        },
    },
    {
        "name": "score_branch_complexity",
        "description": "Score per-function nesting depth, branch count, and boolean operand budget.",
        "inputSchema": {
            "type": "object",
            "properties": {"source": {"type": "string"}},
            "required": ["source"],
        },
    },
    {
        "name": "simplify_expression",
        "description": "Simplify a standalone Python boolean expression via AST rewrites.",
        "inputSchema": {
            "type": "object",
            "properties": {"expression": {"type": "string"}},
            "required": ["expression"],
        },
    },
]


def _unparse(node: ast.AST) -> str:
    return ast.unparse(node)


def _negate_expr(node: ast.expr) -> str:
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
        return _unparse(node.operand)
    if isinstance(node, ast.Compare) and len(node.ops) == 1 and len(node.comparators) == 1:
        inv = _NEGATED_CMP_MAP.get(type(node.ops[0]))
        if inv:
            return f"{_unparse(node.left)} {inv} {_unparse(node.comparators[0])}"
    if isinstance(node, ast.BoolOp):
        return f"not ({_unparse(node)})"
    return f"not {_unparse(node)}"


def _de_morgan_rewrite(node: ast.UnaryOp) -> str | None:
    if not isinstance(node.op, ast.Not) or not isinstance(node.operand, ast.BoolOp):
        return None
    inner = node.operand
    new_op = " or " if isinstance(inner.op, ast.And) else " and "
    parts = [_negate_expr(val) for val in inner.values]
    return new_op.join(parts)


def _count_bool_terms(node: ast.AST) -> int:
    if isinstance(node, ast.BoolOp):
        return sum(_count_bool_terms(v) for v in node.values)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
        return _count_bool_terms(node.operand)
    return 1


def _flatten_bool_terms(node: ast.BoolOp) -> list[str]:
    terms: list[str] = []
    for val in node.values:
        if isinstance(val, ast.BoolOp) and type(val.op) is type(node.op):
            terms.extend(_flatten_bool_terms(val))
        else:
            terms.append(_unparse(val))
    return terms


def _make_finding(
    rule: str,
    severity: str,
    lineno: int,
    message: str,
    original: str = "",
    suggestion: str = "",
) -> dict[str, Any]:
    return {
        "rule": rule,
        "severity": severity,
        "line": lineno,
        "original": original,
        "suggestion": suggestion,
        "message": message,
    }


def _scan_expr_rules(expr: ast.expr, max_terms: int, findings: list[dict[str, Any]]) -> None:
    for node in ast.walk(expr):
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            orig = _unparse(node)
            if isinstance(node.operand, ast.UnaryOp) and isinstance(node.operand.op, ast.Not):
                inner_txt = _unparse(node.operand.operand)
                findings.append(_make_finding(
                    "BL003", "low", node.lineno,
                    "Double negation obscures intent.",
                    original=orig,
                    suggestion=f"bool({inner_txt}) or {inner_txt}",
                ))
            elif isinstance(node.operand, ast.BoolOp):
                rewritten = _de_morgan_rewrite(node)
                findings.append(_make_finding(
                    "BL002", "medium", node.lineno,
                    "De Morgan transformation simplifies negated compound condition.",
                    original=orig,
                    suggestion=rewritten or orig,
                ))
            elif isinstance(node.operand, ast.Compare) and len(node.operand.ops) == 1:
                inv = _NEGATED_CMP_MAP.get(type(node.operand.ops[0]))
                if inv:
                    lhs = _unparse(node.operand.left)
                    rhs = _unparse(node.operand.comparators[0])
                    findings.append(_make_finding(
                        "BL005", "low", node.lineno,
                        "Negated comparison can use the inverse operator.",
                        original=orig,
                        suggestion=f"{lhs} {inv} {rhs}",
                    ))
        elif isinstance(node, ast.Compare) and len(node.ops) == 1 and len(node.comparators) == 1:
            op = node.ops[0]
            rhs = node.comparators[0]
            if isinstance(rhs, ast.Constant) and isinstance(rhs.value, bool):
                if isinstance(op, (ast.Eq, ast.NotEq, ast.Is, ast.IsNot)):
                    lhs = _unparse(node.left)
                    want_pos = (isinstance(op, (ast.Eq, ast.Is)) and rhs.value) or (
                        isinstance(op, (ast.NotEq, ast.IsNot)) and not rhs.value
                    )
                    hint = lhs if want_pos else f"not {lhs}"
                    findings.append(_make_finding(
                        "BL004", "low", node.lineno,
                        "Redundant comparison to boolean literal.",
                        original=_unparse(node),
                        suggestion=hint,
                    ))
        elif isinstance(node, ast.BoolOp):
            flat = _flatten_bool_terms(node)
            seen: set[str] = set()
            dupes: list[str] = []
            for term in flat:
                if term in seen and term not in dupes:
                    dupes.append(term)
                seen.add(term)
            if dupes:
                findings.append(_make_finding(
                    "BL007", "medium", node.lineno,
                    f"Duplicate boolean operand(s): {', '.join(dupes)}.",
                    original=_unparse(node),
                    suggestion="Remove duplicate operands from the boolean chain.",
                ))
    if _count_bool_terms(expr) > max_terms:
        findings.append(_make_finding(
            "BL008", "medium", expr.lineno,
            f"Condition has {_count_bool_terms(expr)} boolean terms (limit {max_terms}).",
            original=_unparse(expr),
            suggestion="Extract named helper booleans or split into guard clauses.",
        ))


def _walk_if_depths(
    stmts: list[ast.stmt],
    depth: int,
    max_depth: int,
    findings: list[dict[str, Any]],
    stats: dict[str, int],
) -> None:
    for stmt in stmts:
        if isinstance(stmt, ast.If):
            cur = depth + 1
            stats["branches"] += 1
            stats["max_depth"] = max(stats["max_depth"], cur)
            if cur > max_depth:
                findings.append(_make_finding(
                    "BL001", "high", stmt.lineno,
                    f"Conditional nesting depth {cur} exceeds limit {max_depth}.",
                    original=f"if {_unparse(stmt.test)}:",
                    suggestion="Invert condition and return/continue early as a guard clause.",
                ))
            _walk_if_depths(stmt.body, cur, max_depth, findings, stats)
            if len(stmt.orelse) == 1 and isinstance(stmt.orelse[0], ast.If):
                elif_node = stmt.orelse[0]
                stats["branches"] += 1
                _walk_if_depths(elif_node.body, cur, max_depth, findings, stats)
                _walk_if_depths(elif_node.orelse, cur, max_depth, findings, stats)
            else:
                _walk_if_depths(stmt.orelse, depth, max_depth, findings, stats)
        elif isinstance(stmt, (ast.For, ast.AsyncFor, ast.While, ast.With, ast.AsyncWith)):
            _walk_if_depths(stmt.body, depth, max_depth, findings, stats)
            if hasattr(stmt, "orelse"):
                _walk_if_depths(stmt.orelse, depth, max_depth, findings, stats)
        elif isinstance(stmt, ast.Try):
            _walk_if_depths(stmt.body, depth, max_depth, findings, stats)
            for handler in stmt.handlers:
                _walk_if_depths(handler.body, depth, max_depth, findings, stats)
            _walk_if_depths(stmt.orelse, depth, max_depth, findings, stats)
            _walk_if_depths(stmt.finalbody, depth, max_depth, findings, stats)
        elif isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            _walk_if_depths(stmt.body, 0, max_depth, findings, stats)


def _strip_leading_docstring(body: list[ast.stmt]) -> list[ast.stmt]:
    if (
        body
        and isinstance(body[0], ast.Expr)
        and isinstance(body[0].value, ast.Constant)
        and isinstance(body[0].value.value, str)
    ):
        return body[1:]
    return body


def analyze_conditionals(source: str, max_depth: int = 3, max_terms: int = 4) -> dict[str, Any]:
    if not isinstance(source, str):
        raise ValueError("source must be a string")
    if max_depth < 1 or max_terms < 1:
        raise ValueError("max_depth and max_terms must be >= 1")
    tree = ast.parse(source)
    findings: list[dict[str, Any]] = []
    stats = {"branches": 0, "max_depth": 0}
    _walk_if_depths(tree.body, 0, max_depth, findings, stats)
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            effective = _strip_leading_docstring(node.body)
            if len(effective) == 1 and isinstance(effective[0], ast.If) and not effective[0].orelse:
                guard = effective[0]
                if any(isinstance(sub, ast.If) for sub in guard.body):
                    findings.append(_make_finding(
                        "BL006", "medium", guard.lineno,
                        f"Function '{node.name}' wraps its entire body in a single if block.",
                        original=f"if {_unparse(guard.test)}:",
                        suggestion=f"if {_negate_expr(guard.test)}: return",
                    ))
        if isinstance(node, (ast.If, ast.While)):
            _scan_expr_rules(node.test, max_terms, findings)
    # Deduplicate findings with identical rule/line/original
    unique: list[dict[str, Any]] = []
    seen_keys: set[tuple[str, int, str]] = set()
    for item in findings:
        key = (item["rule"], item["line"], item["original"])
        if key not in seen_keys:
            seen_keys.add(key)
            unique.append(item)
    unique.sort(key=lambda item: (item["line"], item["rule"]))
    penalty = sum(_SEVERITY_WEIGHTS.get(item["severity"], 4) for item in unique)
    score = max(0, 100 - penalty)
    by_rule: dict[str, int] = {}
    for item in unique:
        by_rule[item["rule"]] = by_rule.get(item["rule"], 0) + 1
    return {
        "score": score,
        "summary": {
            "finding_count": len(unique),
            "branch_count": stats["branches"],
            "max_nesting_depth": stats["max_depth"],
            "by_rule": by_rule,
        },
        "findings": unique,
    }


def find_de_morgan_candidates(source: str) -> dict[str, Any]:
    if not isinstance(source, str):
        raise ValueError("source must be a string")
    tree = ast.parse(source)
    candidates: list[dict[str, Any]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not) and isinstance(node.operand, ast.BoolOp):
            rewritten = _de_morgan_rewrite(node)
            candidates.append({
                "line": node.lineno,
                "operator": "and" if isinstance(node.operand.op, ast.And) else "or",
                "original": _unparse(node),
                "simplified": rewritten,
            })
    candidates.sort(key=lambda item: item["line"])
    return {"candidate_count": len(candidates), "candidates": candidates}


def suggest_guard_clauses(source: str, min_depth: int = 2) -> dict[str, Any]:
    if not isinstance(source, str):
        raise ValueError("source must be a string")
    tree = ast.parse(source)
    suggestions: list[dict[str, Any]] = []
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        effective = _strip_leading_docstring(node.body)
        if not effective:
            continue
        lead = effective[0]
        if isinstance(lead, ast.If):
            local_stats = {"branches": 0, "max_depth": 0}
            _walk_if_depths([lead], 0, 99, [], local_stats)
            if local_stats["max_depth"] >= min_depth or (len(effective) == 1 and not lead.orelse):
                suggestions.append({
                    "function": node.name,
                    "line": lead.lineno,
                    "nesting_depth": local_stats["max_depth"],
                    "guard_condition": f"if {_negate_expr(lead.test)}: return",
                    "original_condition": _unparse(lead.test),
                })
    suggestions.sort(key=lambda item: (-item["nesting_depth"], item["line"]))
    return {"suggestion_count": len(suggestions), "suggestions": suggestions}


def score_branch_complexity(source: str) -> dict[str, Any]:
    if not isinstance(source, str):
        raise ValueError("source must be a string")
    tree = ast.parse(source)
    rows: list[dict[str, Any]] = []
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        stats = {"branches": 0, "max_depth": 0}
        _walk_if_depths(node.body, 0, 99, [], stats)
        bool_terms = sum(
            _count_bool_terms(sub.test)
            for sub in ast.walk(node)
            if isinstance(sub, (ast.If, ast.While))
        )
        risk = "high" if stats["max_depth"] >= 4 or bool_terms >= 10 else (
            "medium" if stats["max_depth"] >= 2 or bool_terms >= 5 else "low"
        )
        rows.append({
            "function": node.name,
            "line": node.lineno,
            "branch_count": stats["branches"],
            "max_depth": stats["max_depth"],
            "total_bool_terms": bool_terms,
            "risk_tier": risk,
        })
    rows.sort(key=lambda item: (-item["max_depth"], -item["total_bool_terms"], item["line"]))
    return {"function_count": len(rows), "functions": rows}


def simplify_expression(expression: str) -> dict[str, Any]:
    if not isinstance(expression, str) or not expression.strip():
        raise ValueError("expression must be a non-empty string")
    node = ast.parse(expression.strip(), mode="eval").body
    steps: list[str] = []
    current = node
    # Apply deterministic single-pass AST simplifications.
    for _ in range(4):
        changed = False
        if isinstance(current, ast.UnaryOp) and isinstance(current.op, ast.Not):
            inner = current.operand
            if isinstance(inner, ast.UnaryOp) and isinstance(inner.op, ast.Not):
                current = inner.operand
                steps.append("double_negation")
                changed = True
            elif isinstance(inner, ast.Compare) and len(inner.ops) == 1:
                inv = _NEGATED_CMP_MAP.get(type(inner.ops[0]))
                if inv:
                    rebuilt = f"{_unparse(inner.left)} {inv} {_unparse(inner.comparators[0])}"
                    current = ast.parse(rebuilt, mode="eval").body
                    steps.append("negated_comparison")
                    changed = True
            elif isinstance(inner, ast.BoolOp):
                rewritten = _de_morgan_rewrite(current)
                if rewritten:
                    current = ast.parse(rewritten, mode="eval").body
                    steps.append("de_morgan")
                    changed = True
        elif isinstance(current, ast.Compare) and len(current.ops) == 1 and len(current.comparators) == 1:
            op = current.ops[0]
            rhs = current.comparators[0]
            if isinstance(rhs, ast.Constant) and isinstance(rhs.value, bool):
                if isinstance(op, (ast.Eq, ast.NotEq, ast.Is, ast.IsNot)):
                    want_pos = (isinstance(op, (ast.Eq, ast.Is)) and rhs.value) or (
                        isinstance(op, (ast.NotEq, ast.IsNot)) and not rhs.value
                    )
                    current = current.left if want_pos else ast.UnaryOp(op=ast.Not(), operand=current.left)
                    steps.append("redundant_bool_literal")
                    changed = True
        elif isinstance(current, ast.BoolOp):
            flat = _flatten_bool_terms(current)
            deduped = list(dict.fromkeys(flat))
            if len(deduped) < len(flat):
                op_str = " and " if isinstance(current.op, ast.And) else " or "
                current = ast.parse(op_str.join(deduped), mode="eval").body
                steps.append("deduplicate_operand")
                changed = True
        if not changed:
            break
    return {
        "original": expression.strip(),
        "simplified": _unparse(current),
        "applied_rules": steps,
        "term_count_before": _count_bool_terms(node),
        "term_count_after": _count_bool_terms(current),
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    params = args or {}
    try:
        if name == "analyze_conditionals":
            result = analyze_conditionals(
                source=params["source"],
                max_depth=int(params.get("max_depth", 3)),
                max_terms=int(params.get("max_terms", 4)),
            )
        elif name == "find_de_morgan_candidates":
            result = find_de_morgan_candidates(source=params["source"])
        elif name == "suggest_guard_clauses":
            result = suggest_guard_clauses(
                source=params["source"],
                min_depth=int(params.get("min_depth", 2)),
            )
        elif name == "score_branch_complexity":
            result = score_branch_complexity(source=params["source"])
        elif name == "simplify_expression":
            result = simplify_expression(expression=params["expression"])
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, ValueError, TypeError, SyntaxError) as err:
        return {"ok": False, "error": str(err)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Python Boolean Simplifier CLI")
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
