"""Python if/elif and match/case structural pattern AST auditor (pure stdlib)."""

from __future__ import annotations

import argparse
import ast
import json
import sys
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-py-match-audit"

SEVERITY_PENALTY: dict[str, float] = {
    "high": 14.0,
    "medium": 7.0,
    "low": 3.0,
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_branches",
        "description": "AST-audit Python if/elif chains and match/case blocks for duplicates, dead branches, and nesting.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "filename": {"type": "string"},
                "max_chain_len": {"type": "integer"},
                "max_nesting": {"type": "integer"},
            },
            "required": ["source"],
        },
    },
    {
        "name": "inspect_match_blocks",
        "description": "Extract structural summaries for all match/case blocks in a Python module.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "filename": {"type": "string"},
            },
            "required": ["source"],
        },
    },
    {
        "name": "score_branch_clarity",
        "description": "Compute a 0-100 branch clarity score and A-F grade from detected branch issues.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "filename": {"type": "string"},
            },
            "required": ["source"],
        },
    },
    {
        "name": "render_branch_report",
        "description": "Render a Markdown audit report covering match blocks, findings, and clarity grade.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "filename": {"type": "string"},
            },
            "required": ["source"],
        },
    },
]


def _parse(source: str, filename: str = "<string>") -> ast.Module:
    if not isinstance(source, str):
        raise ValueError("'source' must be a Python source string.")
    try:
        return ast.parse(source, filename=filename)
    except SyntaxError as exc:
        raise ValueError(f"Syntax error at line {exc.lineno}: {exc.msg}") from exc


def _is_irrefutable_pattern(pattern: ast.pattern) -> bool:
    if isinstance(pattern, ast.MatchAs):
        return pattern.pattern is None or _is_irrefutable_pattern(pattern.pattern)
    if isinstance(pattern, ast.MatchOr):
        return any(_is_irrefutable_pattern(sub) for sub in pattern.patterns)
    return False


def _canonical_expr(expr: ast.expr) -> str:
    return ast.dump(expr, include_attributes=False)


def _canonical_pattern(pat: ast.pattern) -> str:
    return ast.dump(pat, include_attributes=False)


def _audit_if_chain(if_node: ast.If, max_chain_len: int, findings: list[dict[str, Any]]) -> int:
    seen_tests: dict[str, int] = {}
    chain_len = 0
    cur: ast.stmt | None = if_node
    has_else = False

    while isinstance(cur, ast.If):
        chain_len += 1
        test_key = _canonical_expr(cur.test)
        if test_key in seen_tests:
            findings.append(
                {
                    "rule": "duplicate_condition",
                    "severity": "high",
                    "line": cur.lineno,
                    "message": f"Condition duplicates earlier branch at line {seen_tests[test_key]}.",
                }
            )
        else:
            seen_tests[test_key] = cur.lineno

        if isinstance(cur.test, ast.Constant):
            state = "always-true" if bool(cur.test.value) else "always-false"
            findings.append(
                {
                    "rule": "constant_condition",
                    "severity": "medium",
                    "line": cur.lineno,
                    "message": f"Branch condition is a literal constant ({state}).",
                }
            )

        if len(cur.orelse) == 1 and isinstance(cur.orelse[0], ast.If):
            cur = cur.orelse[0]
        else:
            has_else = bool(cur.orelse)
            cur = None

    if chain_len > max_chain_len:
        findings.append(
            {
                "rule": "long_elif_chain",
                "severity": "low",
                "line": if_node.lineno,
                "message": f"if/elif chain has {chain_len} branches (limit {max_chain_len}); consider dispatch map or match.",
            }
        )
    if chain_len >= 3 and not has_else:
        findings.append(
            {
                "rule": "missing_else_fallback",
                "severity": "low",
                "line": if_node.lineno,
                "message": f"Multi-branch if/elif chain ({chain_len} branches) omits an explicit else fallback.",
            }
        )
    return chain_len


def _audit_match_node(match_node: ast.Match, findings: list[dict[str, Any]]) -> dict[str, Any]:
    seen_patterns: dict[str, int] = {}
    wildcard_seen_line: int | None = None
    has_wildcard = False
    guarded_count = 0

    for case in match_node.cases:
        if case.guard is not None:
            guarded_count += 1
        pat_line = case.pattern.lineno
        is_wild = _is_irrefutable_pattern(case.pattern)

        if wildcard_seen_line is not None:
            findings.append(
                {
                    "rule": "unreachable_case_after_wildcard",
                    "severity": "high",
                    "line": pat_line,
                    "message": f"Case is unreachable because unguarded wildcard appeared at line {wildcard_seen_line}.",
                }
            )
            continue

        if case.guard is None:
            pat_key = _canonical_pattern(case.pattern)
            if pat_key in seen_patterns:
                findings.append(
                    {
                        "rule": "duplicate_match_case",
                        "severity": "high",
                        "line": pat_line,
                        "message": f"Duplicate match pattern shadows earlier case at line {seen_patterns[pat_key]}.",
                    }
                )
            else:
                seen_patterns[pat_key] = pat_line

        if is_wild and case.guard is None:
            has_wildcard = True
            wildcard_seen_line = pat_line

    if not has_wildcard:
        findings.append(
            {
                "rule": "missing_wildcard_case",
                "severity": "medium",
                "line": match_node.lineno,
                "message": "match block lacks an unguarded wildcard fallback ('case _:').",
            }
        )

    return {
        "line": match_node.lineno,
        "subject": ast.unparse(match_node.subject),
        "case_count": len(match_node.cases),
        "guarded_case_count": guarded_count,
        "has_wildcard": has_wildcard,
    }


def _check_branch_nesting(stmts: list[ast.stmt], depth: int, max_nesting: int, findings: list[dict[str, Any]]) -> None:
    for stmt in stmts:
        if isinstance(stmt, ast.If):
            nxt = depth + 1
            if nxt > max_nesting:
                findings.append(
                    {
                        "rule": "deep_branch_nesting",
                        "severity": "medium",
                        "line": stmt.lineno,
                        "message": f"Branch nesting depth {nxt} exceeds limit {max_nesting}.",
                    }
                )
            _check_branch_nesting(stmt.body, nxt, max_nesting, findings)
            if len(stmt.orelse) == 1 and isinstance(stmt.orelse[0], ast.If):
                _check_branch_nesting(stmt.orelse, depth, max_nesting, findings)
            else:
                _check_branch_nesting(stmt.orelse, nxt, max_nesting, findings)
        elif isinstance(stmt, ast.Match):
            nxt = depth + 1
            if nxt > max_nesting:
                findings.append(
                    {
                        "rule": "deep_branch_nesting",
                        "severity": "medium",
                        "line": stmt.lineno,
                        "message": f"Match nesting depth {nxt} exceeds limit {max_nesting}.",
                    }
                )
            for case in stmt.cases:
                _check_branch_nesting(case.body, nxt, max_nesting, findings)
        elif isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
            _check_branch_nesting(stmt.body, 0, max_nesting, findings)
        elif isinstance(stmt, ast.ClassDef):
            _check_branch_nesting(stmt.body, 0, max_nesting, findings)
        elif isinstance(stmt, (ast.For, ast.AsyncFor, ast.While)):
            _check_branch_nesting(stmt.body, depth, max_nesting, findings)
            _check_branch_nesting(stmt.orelse, depth, max_nesting, findings)


def inspect_match_blocks(source: str, filename: str = "<string>") -> dict[str, Any]:
    """Summarize all match/case blocks in a Python module."""
    tree = _parse(source, filename=filename)
    blocks: list[dict[str, Any]] = []
    dummy: list[dict[str, Any]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Match):
            blocks.append(_audit_match_node(node, dummy))
    blocks.sort(key=lambda b: b["line"])
    return {
        "filename": filename,
        "match_block_count": len(blocks),
        "blocks": blocks,
    }


def audit_branches(
    source: str,
    filename: str = "<string>",
    max_chain_len: int = 5,
    max_nesting: int = 3,
) -> dict[str, Any]:
    """Audit all top-level if/elif chains and match/case statements in source."""
    tree = _parse(source, filename=filename)
    findings: list[dict[str, Any]] = []
    nested_elif_ids: set[int] = set()
    if_chain_count = 0
    match_count = 0

    for node in ast.walk(tree):
        if isinstance(node, ast.If) and len(node.orelse) == 1 and isinstance(node.orelse[0], ast.If):
            nested_elif_ids.add(id(node.orelse[0]))

    for node in ast.walk(tree):
        if isinstance(node, ast.If) and id(node) not in nested_elif_ids:
            if_chain_count += 1
            _audit_if_chain(node, max(1, int(max_chain_len)), findings)
        elif isinstance(node, ast.Match):
            match_count += 1
            _audit_match_node(node, findings)

    _check_branch_nesting(tree.body, 0, max(1, int(max_nesting)), findings)
    findings.sort(key=lambda f: (f["line"], f["rule"]))
    sev_counts = Counter(f["severity"] for f in findings)
    return {
        "filename": filename,
        "if_chain_count": if_chain_count,
        "match_block_count": match_count,
        "finding_count": len(findings),
        "severity_counts": {
            "high": sev_counts["high"],
            "medium": sev_counts["medium"],
            "low": sev_counts["low"],
        },
        "passed": sev_counts["high"] == 0,
        "findings": findings,
    }


def score_branch_clarity(source: str, filename: str = "<string>") -> dict[str, Any]:
    """Compute a 0-100 branch clarity score and A-F grade."""
    audit = audit_branches(source, filename=filename)
    penalty = sum(SEVERITY_PENALTY[f["severity"]] for f in audit["findings"])
    total_blocks = max(1, audit["if_chain_count"] + audit["match_block_count"])
    scaled = penalty / (1.0 + (total_blocks - 1) * 0.25)
    score = round(max(0.0, 100.0 - scaled), 1)
    grade = "A" if score >= 90 else ("B" if score >= 80 else ("C" if score >= 70 else ("D" if score >= 60 else "F")))
    return {
        "filename": filename,
        "clarity_score": score,
        "grade": grade,
        "finding_count": audit["finding_count"],
        "passed": audit["passed"],
    }


def render_branch_report(source: str, filename: str = "<string>") -> dict[str, Any]:
    """Render a Markdown branch audit report."""
    audit = audit_branches(source, filename=filename)
    scored = score_branch_clarity(source, filename=filename)
    lines = [
        f"# Branch & Match Audit: {filename}",
        "",
        f"- Clarity score: **{scored['clarity_score']} / 100** (Grade **{scored['grade']}**)",
        f"- if/elif chains: **{audit['if_chain_count']}** | match blocks: **{audit['match_block_count']}**",
        f"- Findings: high=**{audit['severity_counts']['high']}**, medium=**{audit['severity_counts']['medium']}**, low=**{audit['severity_counts']['low']}**",
        "",
    ]
    if audit["findings"]:
        lines.append("## Findings / 分支问题")
        lines.append("")
        lines.append("| Line | Severity | Rule | Message |")
        lines.append("| ---: | --- | --- | --- |")
        for item in audit["findings"]:
            lines.append(f"| {item['line']} | {item['severity']} | {item['rule']} | {item['message']} |")
    else:
        lines.append("All branches and match blocks passed cleanly.")

    return {
        "filename": filename,
        "clarity_score": scored["clarity_score"],
        "grade": scored["grade"],
        "markdown": "\n".join(lines).rstrip() + "\n",
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations for py-match-audit."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "audit_branches":
        return audit_branches(
            source=args.get("source", ""),
            filename=str(args.get("filename", "<string>")),
            max_chain_len=int(args.get("max_chain_len", 5)),
            max_nesting=int(args.get("max_nesting", 3)),
        )
    if name == "inspect_match_blocks":
        return inspect_match_blocks(source=args.get("source", ""), filename=str(args.get("filename", "<string>")))
    if name == "score_branch_clarity":
        return score_branch_clarity(source=args.get("source", ""), filename=str(args.get("filename", "<string>")))
    if name == "render_branch_report":
        return render_branch_report(source=args.get("source", ""), filename=str(args.get("filename", "<string>")))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog="py_match_audit", description="Python branch & match AST auditor CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for --tool")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    try:
        parsed_args = json.loads(ns.args)
        result = handle_tool_call(ns.tool, parsed_args)
    except (ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
