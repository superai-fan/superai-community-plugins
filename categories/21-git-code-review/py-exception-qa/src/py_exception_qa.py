"""Python exception hierarchy and catch-handler AST auditor (pure stdlib)."""

from __future__ import annotations

import argparse
import ast
import json
import sys
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-py-exception-qa"

STDLIB_EXCEPTION_BASES = {
    "BaseException",
    "Exception",
    "ArithmeticError",
    "LookupError",
    "OSError",
    "RuntimeError",
    "ValueError",
    "TypeError",
    "KeyError",
    "IndexError",
    "AttributeError",
    "TimeoutError",
    "PermissionError",
    "FileNotFoundError",
    "ConnectionError",
}

SEVERITY_WEIGHT: dict[str, float] = {
    "high": 15.0,
    "medium": 8.0,
    "low": 3.0,
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_exception_handlers",
        "description": "Audit try/except blocks for bare/broad catches, swallowed errors, missing raise-from, and unused vars.",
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
        "name": "inspect_exception_hierarchy",
        "description": "Extract custom exception classes and validate inheritance and naming conventions.",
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
        "name": "score_error_hygiene",
        "description": "Compute a 0-100 error-handling hygiene score and A-F grade for Python source code.",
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
        "name": "render_exception_report",
        "description": "Render a Markdown audit report of exception hierarchy, handler findings, and hygiene grade.",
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


def _base_name(expr: ast.expr) -> str:
    if isinstance(expr, ast.Name):
        return expr.id
    if isinstance(expr, ast.Attribute):
        return expr.attr
    return ""


def _is_silent_body(stmts: list[ast.stmt]) -> bool:
    return all(
        isinstance(stmt, ast.Pass)
        or (isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant) and stmt.value.value is Ellipsis)
        for stmt in stmts
    )


def _var_loaded_in(stmts: list[ast.stmt], var_name: str) -> bool:
    for stmt in stmts:
        for node in ast.walk(stmt):
            if isinstance(node, ast.Name) and node.id == var_name and isinstance(node.ctx, ast.Load):
                return True
    return False


def _has_bare_reraise(stmts: list[ast.stmt]) -> bool:
    for stmt in stmts:
        for node in ast.walk(stmt):
            if isinstance(node, ast.Raise) and node.exc is None:
                return True
    return False


def _find_unchained_raises(handler: ast.ExceptHandler) -> list[int]:
    lines: list[int] = []
    for stmt in handler.body:
        for node in ast.walk(stmt):
            if isinstance(node, ast.Raise) and node.exc is not None and node.cause is None:
                lines.append(node.lineno)
    return lines


def _except_type_names(node: ast.expr | None) -> list[str]:
    if node is None:
        return []
    if isinstance(node, ast.Tuple):
        return [_base_name(elt) for elt in node.elts if _base_name(elt)]
    name = _base_name(node)
    return [name] if name else []


def inspect_exception_hierarchy(source: str, filename: str = "<string>") -> dict[str, Any]:
    """Extract custom exception classes and check inheritance and *Error naming."""
    tree = _parse(source, filename=filename)
    class_defs: list[ast.ClassDef] = [n for n in ast.walk(tree) if isinstance(n, ast.ClassDef)]
    known_exc: set[str] = set(STDLIB_EXCEPTION_BASES)
    bases_map: dict[str, list[str]] = {}
    line_map: dict[str, int] = {}

    for cls in class_defs:
        bases_map[cls.name] = [_base_name(b) for b in cls.bases if _base_name(b)]
        line_map[cls.name] = cls.lineno

    # Propagate exception subclass status transitively.
    changed = True
    while changed:
        changed = False
        for cname, bases in bases_map.items():
            if cname not in known_exc and any(b in known_exc for b in bases):
                known_exc.add(cname)
                changed = True

    custom_classes: list[dict[str, Any]] = []
    findings: list[dict[str, Any]] = []

    for cls in class_defs:
        if cls.name not in known_exc or cls.name in STDLIB_EXCEPTION_BASES:
            continue
        bases = bases_map[cls.name]
        custom_classes.append({"name": cls.name, "bases": bases, "line": cls.lineno})
        if "BaseException" in bases:
            findings.append(
                {
                    "rule": "inherits_base_exception",
                    "severity": "high",
                    "line": cls.lineno,
                    "symbol": cls.name,
                    "message": f"Custom exception '{cls.name}' inherits BaseException instead of Exception.",
                }
            )
        if not cls.name.endswith(("Error", "Exception", "Warning")):
            findings.append(
                {
                    "rule": "nonstandard_exception_name",
                    "severity": "low",
                    "line": cls.lineno,
                    "symbol": cls.name,
                    "message": f"Exception class '{cls.name}' should normally end with 'Error' or 'Exception'.",
                }
            )

    return {
        "filename": filename,
        "custom_exception_count": len(custom_classes),
        "exceptions": sorted(custom_classes, key=lambda c: c["line"]),
        "findings": sorted(findings, key=lambda f: f["line"]),
    }


def audit_exception_handlers(source: str, filename: str = "<string>") -> dict[str, Any]:
    """Audit all except handlers and raise statements inside a Python module."""
    tree = _parse(source, filename=filename)
    hierarchy = inspect_exception_hierarchy(source, filename=filename)
    findings: list[dict[str, Any]] = list(hierarchy["findings"])
    handler_count = 0

    for node in ast.walk(tree):
        if not isinstance(node, ast.ExceptHandler):
            continue
        handler_count += 1
        type_names = _except_type_names(node.type)
        has_reraise = _has_bare_reraise(node.body)
        is_silent = _is_silent_body(node.body)

        if node.type is None:
            findings.append(
                {
                    "rule": "bare_except",
                    "severity": "high",
                    "line": node.lineno,
                    "symbol": "except:",
                    "message": "Bare 'except:' catches SystemExit and KeyboardInterrupt; narrow the exception type.",
                }
            )
        elif any(t in {"BaseException", "Exception"} for t in type_names) and not has_reraise:
            label = "BaseException" if "BaseException" in type_names else "Exception"
            findings.append(
                {
                    "rule": "broad_exception_catch",
                    "severity": "high" if label == "BaseException" else "medium",
                    "line": node.lineno,
                    "symbol": label,
                    "message": f"Broad catch of '{label}' without re-raising hides unexpected failures.",
                }
            )

        if is_silent:
            findings.append(
                {
                    "rule": "swallowed_exception",
                    "severity": "high",
                    "line": node.lineno,
                    "symbol": ",".join(type_names) if type_names else "bare",
                    "message": "Exception handler silently ignores errors with no logging, return, or re-raise.",
                }
            )

        if node.name and not _var_loaded_in(node.body, node.name):
            findings.append(
                {
                    "rule": "unused_except_var",
                    "severity": "low",
                    "line": node.lineno,
                    "symbol": node.name,
                    "message": f"Bound exception variable '{node.name}' is never used inside the handler body.",
                }
            )

        unchained = _find_unchained_raises(node)
        for rline in unchained:
            findings.append(
                {
                    "rule": "missing_raise_from",
                    "severity": "medium",
                    "line": rline,
                    "symbol": node.name or "raise",
                    "message": "Raising a new exception inside an except block without 'from err' loses traceback context.",
                }
            )

    findings.sort(key=lambda item: (item["line"], item["rule"]))
    sev_counts = Counter(item["severity"] for item in findings)
    return {
        "filename": filename,
        "handler_count": handler_count,
        "finding_count": len(findings),
        "severity_counts": {
            "high": sev_counts["high"],
            "medium": sev_counts["medium"],
            "low": sev_counts["low"],
        },
        "passed": sev_counts["high"] == 0,
        "findings": findings,
    }


def score_error_hygiene(source: str, filename: str = "<string>") -> dict[str, Any]:
    """Compute a 0-100 error-handling hygiene score and A-F grade."""
    audit = audit_exception_handlers(source, filename=filename)
    penalty = sum(SEVERITY_WEIGHT[item["severity"]] for item in audit["findings"])
    denom = max(1, audit["handler_count"])
    scaled = penalty / (1.0 + (denom - 1) * 0.2)
    score = round(max(0.0, 100.0 - scaled), 1)
    grade = "A" if score >= 90 else ("B" if score >= 80 else ("C" if score >= 70 else ("D" if score >= 60 else "F")))
    return {
        "filename": filename,
        "handler_count": audit["handler_count"],
        "finding_count": audit["finding_count"],
        "hygiene_score": score,
        "grade": grade,
        "passed": audit["passed"],
    }


def render_exception_report(source: str, filename: str = "<string>") -> dict[str, Any]:
    """Render a Markdown exception hygiene audit report."""
    hierarchy = inspect_exception_hierarchy(source, filename=filename)
    audit = audit_exception_handlers(source, filename=filename)
    scored = score_error_hygiene(source, filename=filename)

    lines = [
        f"# Exception Hygiene Report: {filename}",
        "",
        f"- Hygiene score: **{scored['hygiene_score']} / 100** (Grade **{scored['grade']}**)",
        f"- Handlers inspected: **{audit['handler_count']}** | Custom exceptions: **{hierarchy['custom_exception_count']}**",
        f"- Findings: **{audit['finding_count']}** (high={audit['severity_counts']['high']}, medium={audit['severity_counts']['medium']}, low={audit['severity_counts']['low']})",
        "",
    ]
    if hierarchy["exceptions"]:
        lines.append("## Custom Exception Hierarchy / 自定义异常层级")
        lines.append("")
        for exc in hierarchy["exceptions"]:
            lines.append(f"- `{exc['name']}` ({', '.join(exc['bases'])}) at line {exc['line']}")
        lines.append("")
    if audit["findings"]:
        lines.append("## Findings / 异常审计问题")
        lines.append("")
        lines.append("| Line | Severity | Rule | Symbol | Message |")
        lines.append("| ---: | --- | --- | --- | --- |")
        for item in audit["findings"]:
            lines.append(f"| {item['line']} | {item['severity']} | {item['rule']} | `{item['symbol']}` | {item['message']} |")
    else:
        lines.append("No exception-handling issues found.")

    return {
        "filename": filename,
        "hygiene_score": scored["hygiene_score"],
        "grade": scored["grade"],
        "markdown": "\n".join(lines).rstrip() + "\n",
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations for py-exception-qa."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "audit_exception_handlers":
        return audit_exception_handlers(source=args.get("source", ""), filename=str(args.get("filename", "<string>")))
    if name == "inspect_exception_hierarchy":
        return inspect_exception_hierarchy(source=args.get("source", ""), filename=str(args.get("filename", "<string>")))
    if name == "score_error_hygiene":
        return score_error_hygiene(source=args.get("source", ""), filename=str(args.get("filename", "<string>")))
    if name == "render_exception_report":
        return render_exception_report(source=args.get("source", ""), filename=str(args.get("filename", "<string>")))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog="py_exception_qa", description="Python exception hygiene auditor CLI")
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
