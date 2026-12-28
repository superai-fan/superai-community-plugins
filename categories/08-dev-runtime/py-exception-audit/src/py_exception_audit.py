"""Pure-stdlib Python AST exception-handling auditor and chaining checker."""

from __future__ import annotations

import argparse
import ast
import json
import sys
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-py-exception-audit"

_RULE_CATALOG: dict[str, dict[str, str]] = {
    "EX001": {
        "severity": "high",
        "title": "Bare except clause",
        "remediation": "Catch explicit exception types instead of bare except to avoid swallowing KeyboardInterrupt/SystemExit.",
    },
    "EX002": {
        "severity": "medium",
        "title": "Overly broad exception handler",
        "remediation": "Narrow the caught exception type or re-raise after logging/cleanup.",
    },
    "EX003": {
        "severity": "high",
        "title": "Silent exception swallow",
        "remediation": "Avoid pass/continue/ellipsis-only handlers; handle, log, or re-raise explicitly.",
    },
    "EX004": {
        "severity": "medium",
        "title": "Missing exception chaining (raise ... from exc)",
        "remediation": "Use 'raise NewError(...) from exc' (or 'from None') to preserve causal traceback context.",
    },
    "EX005": {
        "severity": "high",
        "title": "Unreachable exception subclass handler",
        "remediation": "Order specific exception subclasses before their parent base classes.",
    },
    "EX006": {
        "severity": "low",
        "title": "Overly wide try block",
        "remediation": "Keep try blocks narrowly scoped around the exact call that may raise and move follow-up code to else.",
    },
}

_PENALTY = {"high": 18, "medium": 10, "low": 4}

# Minimal stdlib inheritance hierarchy for static ordering checks.
_EXC_PARENTS: dict[str, tuple[str, ...]] = {
    "BaseException": (),
    "Exception": ("BaseException",),
    "ArithmeticError": ("Exception",),
    "ZeroDivisionError": ("ArithmeticError",),
    "OverflowError": ("ArithmeticError",),
    "LookupError": ("Exception",),
    "KeyError": ("LookupError",),
    "IndexError": ("LookupError",),
    "OSError": ("Exception",),
    "FileNotFoundError": ("OSError",),
    "PermissionError": ("OSError",),
    "TimeoutError": ("OSError",),
    "ConnectionError": ("OSError",),
    "ValueError": ("Exception",),
    "UnicodeError": ("ValueError",),
    "TypeError": ("Exception",),
    "RuntimeError": ("Exception",),
    "NotImplementedError": ("RuntimeError",),
    "AttributeError": ("Exception",),
    "ImportError": ("Exception",),
    "ModuleNotFoundError": ("ImportError",),
    "JSONDecodeError": ("ValueError",),
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_exceptions",
        "description": "Audit exception handling (EX001-EX006) in a single Python source string.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "filename": {"type": "string"},
                "max_try_statements": {"type": "integer"},
            },
            "required": ["source"],
        },
    },
    {
        "name": "audit_files",
        "description": "Batch-audit exception handling across multiple Python source files.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {"type": "object", "description": "Mapping of filename to Python source text."},
                "max_try_statements": {"type": "integer"},
            },
            "required": ["files"],
        },
    },
    {
        "name": "check_chaining",
        "description": "Find raise statements inside except handlers missing explicit 'from exc' chaining.",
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
        "name": "check_handler_order",
        "description": "Detect unreachable exception subclass handlers shadowed by earlier base classes.",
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
        "name": "explain_rule",
        "description": "Explain a rule code (EX001-EX006) or list all exception audit rules.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "code": {"type": "string"},
            },
        },
    },
]


def _parse(source: str, filename: str = "<string>") -> ast.Module:
    if not isinstance(source, str):
        raise ValueError("source must be a string")
    try:
        return ast.parse(source, filename=filename)
    except SyntaxError as exc:
        raise ValueError(f"SyntaxError in {filename} at line {exc.lineno}: {exc.msg}") from exc


def _extract_type_names(exc_type: ast.AST | None) -> list[str]:
    if exc_type is None:
        return []
    if isinstance(exc_type, ast.Name):
        return [exc_type.id]
    if isinstance(exc_type, ast.Attribute):
        return [exc_type.attr]
    if isinstance(exc_type, ast.Tuple):
        names: list[str] = []
        for elt in exc_type.elts:
            names.extend(_extract_type_names(elt))
        return names
    return []


def _is_subclass_of(child: str, parent: str) -> bool:
    if child == parent:
        return True
    cur_parents = list(_EXC_PARENTS.get(child, ()))
    seen: set[str] = set()
    while cur_parents:
        p = cur_parents.pop()
        if p == parent:
            return True
        if p not in seen:
            seen.add(p)
            cur_parents.extend(_EXC_PARENTS.get(p, ()))
    return False


def _is_silent_body(stmts: list[ast.stmt]) -> bool:
    if len(stmts) != 1:
        return False
    only = stmts[0]
    if isinstance(only, (ast.Pass, ast.Continue)):
        return True
    if isinstance(only, ast.Expr) and isinstance(only.value, ast.Constant) and only.value.value is Ellipsis:
        return True
    if isinstance(only, ast.Return) and (only.value is None or (isinstance(only.value, ast.Constant) and only.value.value is None)):
        return True
    return False


def _has_bare_reraise(stmts: list[ast.stmt]) -> bool:
    return any(isinstance(sub, ast.Raise) and sub.exc is None for s in stmts for sub in ast.walk(s))


def _make_finding(code: str, filename: str, lineno: int, message: str) -> dict[str, Any]:
    meta = _RULE_CATALOG[code]
    return {
        "code": code,
        "severity": meta["severity"],
        "filename": filename,
        "line": lineno,
        "title": meta["title"],
        "message": message,
        "remediation": meta["remediation"],
    }


def _audit_tree(tree: ast.Module, filename: str, max_try_statements: int) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Try):
            continue
        if len(node.body) > max_try_statements:
            findings.append(_make_finding(
                "EX006", filename, node.lineno,
                f"try block contains {len(node.body)} statements (limit {max_try_statements})",
            ))
        seen_types: list[tuple[str, int]] = []
        for handler in node.handlers:
            types = _extract_type_names(handler.type)
            if handler.type is None:
                findings.append(_make_finding("EX001", filename, handler.lineno, "Bare except clause catches all signals"))
            else:
                for tname in types:
                    for prev, prev_ln in seen_types:
                        if _is_subclass_of(tname, prev):
                            findings.append(_make_finding(
                                "EX005", filename, handler.lineno,
                                f"Handler for '{tname}' is shadowed by earlier '{prev}' at line {prev_ln}",
                            ))
                            break
                if any(t in ("Exception", "BaseException") for t in types) and not _has_bare_reraise(handler.body):
                    findings.append(_make_finding(
                        "EX002", filename, handler.lineno,
                        f"Broad handler catches {types} without re-raising",
                    ))
                for tname in types:
                    seen_types.append((tname, handler.lineno))

            if _is_silent_body(handler.body):
                findings.append(_make_finding(
                    "EX003", filename, handler.lineno,
                    "Exception handler silently swallows error with pass/continue/None",
                ))

            for sub in ast.walk(handler):
                if isinstance(sub, ast.Raise) and sub.exc is not None and sub.cause is None:
                    findings.append(_make_finding(
                        "EX004", filename, sub.lineno,
                        "raise inside except handler lacks explicit 'from exc' chaining",
                    ))
    return findings


def audit_exceptions(
    source: str,
    filename: str = "<string>",
    max_try_statements: int = 8,
) -> dict[str, Any]:
    """Audit exception-handling hygiene on a single Python source string."""
    tree = _parse(source, filename)
    findings = _audit_tree(tree, filename, max_try_statements)
    penalty = sum(_PENALTY.get(f["severity"], 5) for f in findings)
    score = max(0, 100 - penalty)
    grade = "A" if score >= 90 else "B" if score >= 75 else "C" if score >= 60 else "D" if score >= 40 else "F"
    return {
        "filename": filename,
        "score": score,
        "grade": grade,
        "finding_count": len(findings),
        "counts_by_code": dict(Counter(f["code"] for f in findings)),
        "findings": findings,
    }


def audit_files(files: dict[str, str], max_try_statements: int = 8) -> dict[str, Any]:
    """Batch-audit exception handling across multiple Python sources."""
    if not isinstance(files, dict) or not files:
        raise ValueError("files must be a non-empty object mapping filename to source")
    all_findings: list[dict[str, Any]] = []
    per_file: dict[str, dict[str, Any]] = {}
    for fname, src in sorted(files.items()):
        rep = audit_exceptions(src, filename=fname, max_try_statements=max_try_statements)
        per_file[fname] = {"score": rep["score"], "grade": rep["grade"], "finding_count": rep["finding_count"]}
        all_findings.extend(rep["findings"])
    return {
        "file_count": len(files),
        "total_findings": len(all_findings),
        "counts_by_code": dict(Counter(f["code"] for f in all_findings)),
        "files": per_file,
        "findings": all_findings,
    }


def check_chaining(source: str, filename: str = "<string>") -> dict[str, Any]:
    """Check only missing 'raise ... from exc' chaining inside handlers."""
    rep = audit_exceptions(source, filename=filename)
    hits = [f for f in rep["findings"] if f["code"] == "EX004"]
    return {"filename": filename, "count": len(hits), "findings": hits}


def check_handler_order(source: str, filename: str = "<string>") -> dict[str, Any]:
    """Check only shadowed/unreachable exception subclass handlers."""
    rep = audit_exceptions(source, filename=filename)
    hits = [f for f in rep["findings"] if f["code"] == "EX005"]
    return {"filename": filename, "count": len(hits), "findings": hits}


def explain_rule(code: str | None = None) -> dict[str, Any]:
    """Explain one rule code or list all built-in rules."""
    if not code:
        return {"count": len(_RULE_CATALOG), "rules": _RULE_CATALOG}
    key = code.strip().upper()
    if key not in _RULE_CATALOG:
        raise ValueError(f"Unknown rule code: {code}")
    return {"code": key, **_RULE_CATALOG[key]}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    payload = args if args is not None else {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "audit_exceptions":
            result = audit_exceptions(
                payload["source"],
                filename=str(payload.get("filename", "<string>")),
                max_try_statements=int(payload.get("max_try_statements", 8)),
            )
        elif name == "audit_files":
            result = audit_files(payload["files"], max_try_statements=int(payload.get("max_try_statements", 8)))
        elif name == "check_chaining":
            result = check_chaining(payload["source"], filename=str(payload.get("filename", "<string>")))
        elif name == "check_handler_order":
            result = check_handler_order(payload["source"], filename=str(payload.get("filename", "<string>")))
        elif name == "explain_rule":
            result = explain_rule(payload.get("code"))
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline Python exception auditor")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to run")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments object")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        arguments = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, arguments)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
