"""Structured reasoning-trace auditor with safe AST arithmetic (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import ast
import json
import operator
import re
import sys
from typing import Any

PLUGIN_ID = "superai-cot-trace-verifier"
MAX_ABS_EXPONENT = 12
BIN_OPS: dict[type[ast.operator], Any] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}
UNARY_OPS: dict[type[ast.unaryop], Any] = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}
EQUATION_RE = re.compile(r"([0-9][0-9\s\+\-\*/%\(\)\.\^]*[0-9\)])\s*=\s*([+\-]?\d+(?:\.\d+)?)")
NEGATION_RE = re.compile(r"\b(not|never|cannot|can't|false|no|impossible|invalid|unsafe)\b", re.IGNORECASE)
AFFIRM_RE = re.compile(r"\b(is|always|can|true|possible|valid|safe|guaranteed|definitely)\b", re.IGNORECASE)
CONCLUSION_RE = re.compile(r"\b(therefore|thus|hence|consequently|so we conclude|final answer|in conclusion)\b", re.IGNORECASE)
UNSUPPORTED_RE = re.compile(r"\b(obviously|clearly|everyone knows|undeniably|without a doubt|simply put)\b", re.IGNORECASE)
STOPWORDS = frozenset({
    "the", "and", "for", "with", "that", "this", "from", "into", "will", "have",
    "been", "are", "was", "were", "not", "can", "cannot", "never", "always",
    "true", "false", "step", "therefore", "thus", "hence", "then", "also",
    "because", "since", "very", "more", "most", "some", "any", "all",
})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "verify_trace",
        "description": "Audit a reasoning trace for step numbering, citation integrity, contradictions, unsupported claims, and arithmetic consistency.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "steps": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "step": {"type": "integer"},
                            "text": {"type": "string"},
                            "kind": {"type": "string", "enum": ["premise", "inference", "calculation", "conclusion"]},
                            "cites": {"type": "array", "items": {"type": "integer"}},
                        },
                        "required": ["step", "text"],
                    },
                },
                "tolerance": {"type": "number", "minimum": 0.0, "maximum": 1.0},
            },
            "required": ["steps"],
        },
    },
    {
        "name": "check_arithmetic_claims",
        "description": "Extract and verify arithmetic equations (lhs = rhs) using a safe AST math parser.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "equations": {"type": "array", "items": {"type": "string"}},
                "text": {"type": "string"},
                "tolerance": {"type": "number", "minimum": 0.0, "maximum": 1.0},
            },
        },
    },
    {
        "name": "audit_citation_links",
        "description": "Audit premise-to-conclusion citation references for dangling links, forward citations, and uncited conclusions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "steps": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["steps"],
        },
    },
]


def _walk_math_node(node: ast.AST) -> float:
    if isinstance(node, ast.Expression):
        return _walk_math_node(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
        return float(node.value)
    if isinstance(node, ast.UnaryOp) and type(node.op) in UNARY_OPS:
        return float(UNARY_OPS[type(node.op)](_walk_math_node(node.operand)))
    if isinstance(node, ast.BinOp) and type(node.op) in BIN_OPS:
        left = _walk_math_node(node.left)
        right = _walk_math_node(node.right)
        if isinstance(node.op, ast.Pow) and abs(right) > MAX_ABS_EXPONENT:
            raise ValueError(f"exponent {right} exceeds safety limit {MAX_ABS_EXPONENT}")
        if isinstance(node.op, (ast.Div, ast.FloorDiv, ast.Mod)) and right == 0:
            raise ValueError("division by zero")
        return float(BIN_OPS[type(node.op)](left, right))
    raise ValueError(f"unsupported expression syntax: {type(node).__name__}")


def _safe_compute_math(expr: str) -> float:
    normalized = expr.replace("^", "**").strip()
    if not normalized or len(normalized) > 120:
        raise ValueError("arithmetic expression empty or too long")
    try:
        tree = ast.parse(normalized, mode="eval")
    except SyntaxError as exc:
        raise ValueError(f"invalid arithmetic syntax: {exc.msg}") from exc
    return _walk_math_node(tree)


def _check_equations_in_text(text: str, tolerance: float = 1e-4) -> list[dict[str, Any]]:
    checks: list[dict[str, Any]] = []
    for match in EQUATION_RE.finditer(text):
        lhs = match.group(1).strip()
        rhs_str = match.group(2).strip()
        if not any(op in lhs for op in ("+", "-", "*", "/", "%", "^")):
            continue
        try:
            computed = _safe_compute_math(lhs)
            claimed = float(rhs_str)
        except ValueError as exc:
            checks.append({
                "equation": match.group(0).strip(),
                "ok": False,
                "error": str(exc),
            })
            continue
        diff = abs(computed - claimed)
        checks.append({
            "equation": match.group(0).strip(),
            "lhs": lhs,
            "computed": round(computed, 6),
            "claimed": claimed,
            "diff": round(diff, 6),
            "ok": diff <= tolerance,
        })
    return checks


def _content_tokens(text: str) -> set[str]:
    words = re.findall(r"[a-zA-Z]{3,}", text.lower())
    return {w for w in words if w not in STOPWORDS}


def _polarity(text: str) -> int:
    has_neg = bool(NEGATION_RE.search(text))
    has_aff = bool(AFFIRM_RE.search(text))
    if has_neg and not has_aff:
        return -1
    if has_aff and not has_neg:
        return 1
    if has_neg and has_aff:
        # Sentences like "X is not valid" lean negative
        return -1
    return 0


def _audit_citations_impl(steps: list[dict[str, Any]]) -> dict[str, Any]:
    if not isinstance(steps, list) or not steps:
        raise ValueError("steps must be a non-empty list")
    step_ids = [int(s["step"]) for s in steps]
    known = set(step_ids)
    dangling: list[dict[str, Any]] = []
    forward_refs: list[dict[str, Any]] = []
    self_refs: list[dict[str, Any]] = []
    uncited_conclusions: list[int] = []
    edge_count = 0

    for item in steps:
        sid = int(item["step"])
        text = str(item.get("text", ""))
        kind = str(item.get("kind", "")).lower()
        cites = [int(c) for c in (item.get("cites") or [])]
        for ref in cites:
            edge_count += 1
            if ref not in known:
                dangling.append({"step": sid, "missing_ref": ref})
            elif ref == sid:
                self_refs.append({"step": sid, "ref": ref})
            elif ref > sid:
                forward_refs.append({"step": sid, "forward_ref": ref})
        is_conclusion = kind == "conclusion" or bool(CONCLUSION_RE.search(text))
        if is_conclusion and not cites:
            uncited_conclusions.append(sid)

    return {
        "edge_count": edge_count,
        "dangling_refs": dangling,
        "forward_refs": forward_refs,
        "self_refs": self_refs,
        "uncited_conclusions": uncited_conclusions,
        "ok": not dangling and not forward_refs and not self_refs and not uncited_conclusions,
    }


def _verify_trace_impl(args: dict[str, Any]) -> dict[str, Any]:
    steps = args.get("steps")
    if not isinstance(steps, list) or not steps:
        raise ValueError("steps must be a non-empty list")
    tolerance = float(args.get("tolerance", 1e-4))
    issues: list[dict[str, Any]] = []

    seen_nums: set[int] = set()
    numbering_issues: list[str] = []
    expected_num = 1
    for item in steps:
        sid = int(item["step"])
        if sid in seen_nums:
            numbering_issues.append(f"duplicate step {sid}")
        seen_nums.add(sid)
        if sid != expected_num:
            numbering_issues.append(f"expected step {expected_num}, got {sid}")
        expected_num = sid + 1
    for msg in numbering_issues:
        issues.append({"severity": "warning", "category": "numbering", "detail": msg})

    citation_report = _audit_citations_impl(steps)
    for d in citation_report["dangling_refs"]:
        issues.append({"severity": "error", "category": "dangling_citation", "step": d["step"], "detail": f"missing ref {d['missing_ref']}"})
    for f in citation_report["forward_refs"]:
        issues.append({"severity": "error", "category": "forward_citation", "step": f["step"], "detail": f"cites future step {f['forward_ref']}"})
    for s in citation_report["self_refs"]:
        issues.append({"severity": "error", "category": "self_citation", "step": s["step"], "detail": "step cites itself"})
    for u in citation_report["uncited_conclusions"]:
        issues.append({"severity": "warning", "category": "uncited_conclusion", "step": u, "detail": "conclusion cites no prior steps"})

    arithmetic_results: list[dict[str, Any]] = []
    unsupported_steps: list[int] = []
    meta_records: list[tuple[int, set[str], int]] = []
    for item in steps:
        sid = int(item["step"])
        text = str(item.get("text", "")).strip()
        cites = item.get("cites") or []
        if UNSUPPORTED_RE.search(text) and not cites:
            unsupported_steps.append(sid)
            issues.append({"severity": "warning", "category": "unsupported_claim", "step": sid, "detail": "assertive phrasing without citation"})
        eqs = _check_equations_in_text(text, tolerance=tolerance)
        for eq in eqs:
            eq_entry = {"step": sid, **eq}
            arithmetic_results.append(eq_entry)
            if not eq["ok"]:
                issues.append({"severity": "error", "category": "arithmetic_mismatch", "step": sid, "detail": f"{eq.get('equation')} ({eq.get('error', 'mismatch')})"})
        meta_records.append((sid, _content_tokens(text), _polarity(text)))

    contradictions: list[dict[str, Any]] = []
    for i in range(len(meta_records)):
        id_a, toks_a, pol_a = meta_records[i]
        if pol_a == 0 or len(toks_a) < 2:
            continue
        for j in range(i + 1, len(meta_records)):
            id_b, toks_b, pol_b = meta_records[j]
            if pol_b == 0 or pol_a == pol_b:
                continue
            overlap = toks_a & toks_b
            union = toks_a | toks_b
            jaccard = len(overlap) / max(len(union), 1)
            if len(overlap) >= 2 and jaccard >= 0.4:
                entry = {"step_a": id_a, "step_b": id_b, "shared_terms": sorted(overlap), "similarity": round(jaccard, 3)}
                contradictions.append(entry)
                issues.append({"severity": "error", "category": "possible_contradiction", "detail": f"steps {id_a} and {id_b} conflict on {sorted(overlap)}"})

    error_count = sum(1 for i in issues if i["severity"] == "error")
    warning_count = sum(1 for i in issues if i["severity"] == "warning")
    score = max(0.0, round(1.0 - error_count * 0.25 - warning_count * 0.08, 3))
    return {
        "valid": error_count == 0,
        "confidence_score": score,
        "step_count": len(steps),
        "error_count": error_count,
        "warning_count": warning_count,
        "numbering_issues": numbering_issues,
        "citation_audit": citation_report,
        "unsupported_steps": unsupported_steps,
        "contradictions": contradictions,
        "arithmetic_checks": arithmetic_results,
        "issues": issues,
    }


def _check_arithmetic_tool_impl(args: dict[str, Any]) -> dict[str, Any]:
    tolerance = float(args.get("tolerance", 1e-4))
    lines: list[str] = []
    if args.get("equations"):
        lines.extend(str(e) for e in args["equations"])
    if args.get("text"):
        lines.append(str(args["text"]))
    if not lines:
        raise ValueError("provide 'equations' list or 'text'")
    checks: list[dict[str, Any]] = []
    for ln in lines:
        checks.extend(_check_equations_in_text(ln, tolerance=tolerance))
    return {
        "total_equations": len(checks),
        "passed": sum(1 for c in checks if c["ok"]),
        "failed": sum(1 for c in checks if not c["ok"]),
        "all_valid": all(c["ok"] for c in checks) if checks else True,
        "checks": checks,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call for cot-trace-verifier."""
    args = arguments if isinstance(arguments, dict) else {}
    try:
        if tool_name == "verify_trace":
            return {"ok": True, "result": _verify_trace_impl(args)}
        if tool_name == "check_arithmetic_claims":
            return {"ok": True, "result": _check_arithmetic_tool_impl(args)}
        if tool_name == "audit_citation_links":
            return {"ok": True, "result": _audit_citations_impl(args.get("steps", []))}
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (ValueError, TypeError, KeyError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="CoT Trace Verifier MCP plugin")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for --tool")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Specify --list-tools or --tool")
    try:
        call_args = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON for --args: {exc}"}))
        return 1
    response = handle_tool(parsed.tool, call_args)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
