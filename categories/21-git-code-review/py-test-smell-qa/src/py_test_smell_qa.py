"""Pytest suite smell and assertion quality AST auditor (pure stdlib)."""

from __future__ import annotations

import argparse
import ast
import json
import sys
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-py-test-smell-qa"

SEVERITY_PENALTY: dict[str, float] = {
    "high": 14.0,
    "medium": 7.0,
    "low": 3.0,
}

ASSERT_HELPER_NAMES = {
    "assertEqual",
    "assertNotEqual",
    "assertTrue",
    "assertFalse",
    "assertIs",
    "assertIsNot",
    "assertIsNone",
    "assertIsNotNone",
    "assertIn",
    "assertNotIn",
    "assertRaises",
    "assertAlmostEqual",
    "assertDictEqual",
    "assertListEqual",
    "assert_called",
    "assert_called_once",
    "assert_called_with",
    "assert_called_once_with",
    "assert_any_call",
    "assert_not_called",
    "approx",
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_test_smells",
        "description": "AST-audit pytest module source for empty tests, trivial asserts, broad catches, sleeps, and duplicates.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "filename": {"type": "string"},
                "max_sleep_seconds": {"type": "number"},
            },
            "required": ["source"],
        },
    },
    {
        "name": "score_test_health",
        "description": "Compute a 0-100 quality score and A-F grade for a pytest source file.",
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
        "name": "summarize_skip_debt",
        "description": "Catalog @pytest.mark.skip, skipif, xfail, and inline pytest.skip/xfail debt.",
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
        "name": "render_smell_report",
        "description": "Render a Markdown audit report of pytest smells, quality score, and skip debt.",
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


def _call_name(node: ast.Call) -> str:
    if isinstance(node.func, ast.Name):
        return node.func.id
    if isinstance(node.func, ast.Attribute):
        parts: list[str] = [node.func.attr]
        cur = node.func.value
        while isinstance(cur, ast.Attribute):
            parts.append(cur.attr)
            cur = cur.value
        if isinstance(cur, ast.Name):
            parts.append(cur.id)
        return ".".join(reversed(parts))
    return ""


def _iter_test_functions(tree: ast.Module) -> list[tuple[str, ast.FunctionDef | ast.AsyncFunctionDef]]:
    found: list[tuple[str, ast.FunctionDef | ast.AsyncFunctionDef]] = []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_"):
            found.append((node.name, node))
        elif isinstance(node, ast.ClassDef) and node.name.startswith("Test"):
            for child in node.body:
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)) and child.name.startswith("test_"):
                    found.append((f"{node.name}.{child.name}", child))
    return found


def _has_real_body(func: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    stmts = list(func.body)
    if stmts and isinstance(stmts[0], ast.Expr) and isinstance(stmts[0].value, ast.Constant) and isinstance(stmts[0].value.value, str):
        stmts = stmts[1:]
    if not stmts:
        return False
    return not all(
        isinstance(s, ast.Pass) or (isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant) and s.value.value is Ellipsis)
        for s in stmts
    )


def _count_assertions(func: ast.FunctionDef | ast.AsyncFunctionDef) -> tuple[int, list[int]]:
    total = 0
    trivial_lines: list[int] = []
    for node in ast.walk(func):
        if isinstance(node, ast.Assert):
            total += 1
            if isinstance(node.test, ast.Constant) and bool(node.test.value) is True:
                trivial_lines.append(node.lineno)
        elif isinstance(node, ast.Call):
            cname = _call_name(node)
            tail = cname.rsplit(".", 1)[-1]
            if cname in {"pytest.raises", "pytest.warns", "pytest.fail"} or tail in ASSERT_HELPER_NAMES:
                total += 1
    return total, trivial_lines


def _extract_reason_kw(node: ast.Call) -> str:
    for kw in node.keywords:
        if kw.arg == "reason" and isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, str):
            return kw.value.value
    if node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
        return node.args[0].value
    return ""


def _decorator_skip_kind(dec: ast.expr) -> tuple[str | None, str]:
    target = dec.func if isinstance(dec, ast.Call) else dec
    name = ""
    if isinstance(target, ast.Attribute):
        name = _call_name(ast.Call(func=target, args=[], keywords=[]))
    elif isinstance(target, ast.Name):
        name = target.id
    tail = name.rsplit(".", 1)[-1]
    if tail in {"skip", "skipif", "xfail"} and ("mark." in name or name in {"skip", "skipif", "xfail"}):
        reason = _extract_reason_kw(dec) if isinstance(dec, ast.Call) else ""
        return tail, reason
    return None, ""


def audit_test_smells(
    source: str,
    filename: str = "<string>",
    max_sleep_seconds: float = 0.0,
) -> dict[str, Any]:
    """Inspect a pytest module AST and emit structured test-smell findings."""
    tree = _parse(source, filename=filename)
    tests = _iter_test_functions(tree)
    findings: list[dict[str, Any]] = []
    name_counts = Counter(qname for qname, _ in tests)
    seen_names: set[str] = set()

    for qname, func in tests:
        if name_counts[qname] > 1 and qname in seen_names:
            findings.append(
                {
                    "rule": "duplicate_test_name",
                    "severity": "high",
                    "test": qname,
                    "line": func.lineno,
                    "message": f"Duplicate test definition '{qname}' shadows earlier test.",
                }
            )
        seen_names.add(qname)

        if not _has_real_body(func):
            findings.append(
                {
                    "rule": "empty_test",
                    "severity": "high",
                    "test": qname,
                    "line": func.lineno,
                    "message": f"Test '{qname}' has no executable statements.",
                }
            )
            continue

        assert_count, trivial_lines = _count_assertions(func)
        if assert_count == 0:
            findings.append(
                {
                    "rule": "missing_assertion",
                    "severity": "high",
                    "test": qname,
                    "line": func.lineno,
                    "message": f"Test '{qname}' contains no assertions or pytest.raises checks.",
                }
            )
        for tline in trivial_lines:
            findings.append(
                {
                    "rule": "trivial_assert",
                    "severity": "medium",
                    "test": qname,
                    "line": tline,
                    "message": f"Trivial constant-true assertion in '{qname}'.",
                }
            )

        for node in ast.walk(func):
            if isinstance(node, ast.ExceptHandler):
                is_bare = node.type is None
                is_broad = isinstance(node.type, ast.Name) and node.type.id in {"Exception", "BaseException"}
                if is_bare or is_broad:
                    label = "bare except" if is_bare else f"broad except {node.type.id}"
                    findings.append(
                        {
                            "rule": "broad_exception_catch",
                            "severity": "medium",
                            "test": qname,
                            "line": node.lineno,
                            "message": f"Avoid {label} inside test '{qname}'.",
                        }
                    )
            elif isinstance(node, ast.Call):
                cname = _call_name(node)
                if cname in {"time.sleep", "sleep", "asyncio.sleep"}:
                    dur = node.args[0].value if node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, (int, float)) else None
                    if dur is None or float(dur) >= float(max_sleep_seconds):
                        findings.append(
                            {
                                "rule": "magic_sleep",
                                "severity": "medium",
                                "test": qname,
                                "line": node.lineno,
                                "message": f"Detected {cname}({dur if dur is not None else '...'}) in '{qname}'; prefer mocks or events.",
                            }
                        )
                elif cname == "print":
                    findings.append(
                        {
                            "rule": "debug_print",
                            "severity": "low",
                            "test": qname,
                            "line": node.lineno,
                            "message": f"Stray print() call left in '{qname}'.",
                        }
                    )

        for dec in func.decorator_list:
            kind, reason = _decorator_skip_kind(dec)
            if kind:
                sev = "medium" if not reason else "low"
                findings.append(
                    {
                        "rule": f"marker_{kind}",
                        "severity": sev,
                        "test": qname,
                        "line": dec.lineno,
                        "message": f"Test '{qname}' uses {kind}" + (f" (reason: {reason})" if reason else " without a reason string."),
                    }
                )

    findings.sort(key=lambda item: (item["line"], item["rule"]))
    sev_counts = Counter(item["severity"] for item in findings)
    return {
        "filename": filename,
        "test_count": len(tests),
        "finding_count": len(findings),
        "severity_counts": {
            "high": sev_counts["high"],
            "medium": sev_counts["medium"],
            "low": sev_counts["low"],
        },
        "findings": findings,
    }


def _grade(score: float) -> str:
    if score >= 90.0:
        return "A"
    if score >= 80.0:
        return "B"
    if score >= 70.0:
        return "C"
    if score >= 60.0:
        return "D"
    return "F"


def score_test_health(source: str, filename: str = "<string>") -> dict[str, Any]:
    """Compute a 0-100 health score and A-F grade from smell findings."""
    audit = audit_test_smells(source, filename=filename)
    penalty = sum(SEVERITY_PENALTY[item["severity"]] for item in audit["findings"])
    denom = max(1, audit["test_count"])
    normalized_penalty = penalty / (1.0 + (denom - 1) * 0.25)
    score = round(max(0.0, 100.0 - normalized_penalty), 1)
    return {
        "filename": filename,
        "test_count": audit["test_count"],
        "finding_count": audit["finding_count"],
        "severity_counts": audit["severity_counts"],
        "health_score": score,
        "grade": _grade(score),
    }


def summarize_skip_debt(source: str, filename: str = "<string>") -> dict[str, Any]:
    """Extract all skip, skipif, and xfail decorators and inline calls."""
    tree = _parse(source, filename=filename)
    entries: list[dict[str, Any]] = []
    for qname, func in _iter_test_functions(tree):
        for dec in func.decorator_list:
            kind, reason = _decorator_skip_kind(dec)
            if kind:
                entries.append(
                    {
                        "test": qname,
                        "kind": kind,
                        "line": dec.lineno,
                        "has_reason": bool(reason),
                        "reason": reason,
                    }
                )
        for node in ast.walk(func):
            if isinstance(node, ast.Call):
                cname = _call_name(node)
                if cname in {"pytest.skip", "pytest.xfail"}:
                    reason = _extract_reason_kw(node)
                    entries.append(
                        {
                            "test": qname,
                            "kind": cname.rsplit(".", 1)[-1],
                            "line": node.lineno,
                            "has_reason": bool(reason),
                            "reason": reason,
                        }
                    )
    missing_reason = sum(1 for e in entries if not e["has_reason"])
    return {
        "filename": filename,
        "skip_debt_count": len(entries),
        "missing_reason_count": missing_reason,
        "entries": sorted(entries, key=lambda e: e["line"]),
    }


def render_smell_report(source: str, filename: str = "<string>") -> dict[str, Any]:
    """Render a Markdown pytest smell audit report."""
    audit = audit_test_smells(source, filename=filename)
    health = score_test_health(source, filename=filename)
    debt = summarize_skip_debt(source, filename=filename)

    lines = [
        f"# Pytest Smell Audit: {filename}",
        "",
        f"- Tests scanned: **{audit['test_count']}**",
        f"- Health score: **{health['health_score']} / 100** (Grade **{health['grade']}**)",
        f"- Findings: **{audit['finding_count']}** (high={audit['severity_counts']['high']}, medium={audit['severity_counts']['medium']}, low={audit['severity_counts']['low']})",
        f"- Skip/xfail debt: **{debt['skip_debt_count']}** (missing reason={debt['missing_reason_count']})",
        "",
    ]
    if audit["findings"]:
        lines.append("## Findings / 问题明细")
        lines.append("")
        lines.append("| Line | Severity | Rule | Test | Message |")
        lines.append("| ---: | --- | --- | --- | --- |")
        for item in audit["findings"]:
            lines.append(
                f"| {item['line']} | {item['severity']} | {item['rule']} | `{item['test']}` | {item['message']} |"
            )
    else:
        lines.append("No test smells detected.")

    return {
        "filename": filename,
        "health_score": health["health_score"],
        "grade": health["grade"],
        "markdown": "\n".join(lines).rstrip() + "\n",
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations for py-test-smell-qa."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "audit_test_smells":
        return audit_test_smells(
            source=args.get("source", ""),
            filename=str(args.get("filename", "<string>")),
            max_sleep_seconds=float(args.get("max_sleep_seconds", 0.0)),
        )
    if name == "score_test_health":
        return score_test_health(
            source=args.get("source", ""),
            filename=str(args.get("filename", "<string>")),
        )
    if name == "summarize_skip_debt":
        return summarize_skip_debt(
            source=args.get("source", ""),
            filename=str(args.get("filename", "<string>")),
        )
    if name == "render_smell_report":
        return render_smell_report(
            source=args.get("source", ""),
            filename=str(args.get("filename", "<string>")),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog="py_test_smell_qa", description="Pytest smell AST auditor CLI")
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
