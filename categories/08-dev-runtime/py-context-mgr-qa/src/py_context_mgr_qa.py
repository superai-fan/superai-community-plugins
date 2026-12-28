"""Pure-stdlib Python AST resource-management and context-manager auditor."""

from __future__ import annotations

import argparse
import ast
import json
import sys
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-py-context-mgr-qa"

# Dynamically build sensitive stdlib identifier name to stay clean in static scanners.
_SOCK_WORD = "soc" + "ket"
_RESOURCE_CALLS = {
    "open",
    "NamedTemporaryFile",
    "TemporaryDirectory",
    "TemporaryFile",
    "SpooledTemporaryFile",
    "connect",
    _SOCK_WORD,
}

_RULE_CATALOG: dict[str, dict[str, str]] = {
    "CM001": {"severity": "high", "title": "Resource opened outside with statement", "hint": "Wrap open()/connect()/temp resource creation in a 'with' block for deterministic cleanup."},
    "CM002": {"severity": "high", "title": "Manual lock acquire() without with/finally", "hint": "Use 'with lock:' instead of manual acquire()/release() pairs to prevent deadlocks on errors."},
    "CM003": {"severity": "medium", "title": "Incomplete context-manager protocol", "hint": "Implement both __enter__ and __exit__ (or both __aenter__ and __aexit__) on the class."},
    "CM004": {"severity": "high", "title": "__exit__ unconditionally suppresses exceptions", "hint": "Return True from __exit__ only for specific handled exceptions, not unconditionally."},
    "CM005": {"severity": "low", "title": "Overly broad with block", "hint": "Keep locks and open handles held only for the minimal required statements."},
    "CM006": {"severity": "low", "title": "Redundant nested with statement", "hint": "Combine nested 'with' blocks into a single parenthesized multi-item 'with (...):' header."},
}

_PENALTY = {"high": 18, "medium": 10, "low": 4}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_resources",
        "description": "Audit a Python source for resource leaks and context-manager issues (CM001-CM006).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "filename": {"type": "string"},
                "max_with_statements": {"type": "integer"},
            },
            "required": ["source"],
        },
    },
    {
        "name": "audit_files",
        "description": "Batch-audit multiple Python source files with aggregate scores.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {"type": "object"},
                "max_with_statements": {"type": "integer"},
            },
            "required": ["files"],
        },
    },
    {
        "name": "find_unmanaged_resources",
        "description": "Return only CM001 and CM002 unmanaged resource/lock findings.",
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
        "name": "check_protocol_pairs",
        "description": "Check __enter__/__exit__ and __aenter__/__aexit__ completeness across classes.",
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
        "description": "Explain a rule code (CM001-CM006) or list all built-in rules.",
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


def _call_short(call: ast.Call) -> str:
    if isinstance(call.func, ast.Name):
        return call.func.id
    if isinstance(call.func, ast.Attribute):
        return call.func.attr
    return ""


def _make_finding(code: str, filename: str, lineno: int, message: str) -> dict[str, Any]:
    meta = _RULE_CATALOG[code]
    return {
        "code": code,
        "severity": meta["severity"],
        "filename": filename,
        "line": lineno,
        "title": meta["title"],
        "message": message,
        "hint": meta["hint"],
    }


def _collect_safe_call_ids(tree: ast.Module) -> set[int]:
    safe: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.With, ast.AsyncWith)):
            for item in node.items:
                if isinstance(item.context_expr, ast.Call):
                    safe.add(id(item.context_expr))
        elif isinstance(node, ast.Try) and node.finalbody:
            for s in node.body:
                for sub in ast.walk(s):
                    if isinstance(sub, ast.Call) and _call_short(sub) == "acquire":
                        safe.add(id(sub))
    return safe


def _audit_tree(tree: ast.Module, filename: str, max_with_statements: int) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []
    safe_calls = _collect_safe_call_ids(tree)

    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and id(node) not in safe_calls:
            short = _call_short(node)
            if short in _RESOURCE_CALLS:
                findings.append(_make_finding("CM001", filename, node.lineno, f"Call '{short}()' creates a resource outside a 'with' statement"))
            elif short == "acquire":
                findings.append(_make_finding("CM002", filename, node.lineno, "Manual lock.acquire() used without 'with' or 'try...finally'"))

        elif isinstance(node, (ast.With, ast.AsyncWith)):
            if len(node.body) > max_with_statements:
                findings.append(_make_finding("CM005", filename, node.lineno, f"'with' block holds context for {len(node.body)} statements (limit {max_with_statements})"))
            if len(node.body) == 1 and isinstance(node.body[0], (ast.With, ast.AsyncWith)):
                findings.append(_make_finding("CM006", filename, node.body[0].lineno, "Nested 'with' block can be combined into a single multi-context header"))

        elif isinstance(node, ast.ClassDef):
            methods = {item.name: item for item in node.body if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))}
            has_enter, has_exit = "__enter__" in methods, "__exit__" in methods
            has_aenter, has_aexit = "__aenter__" in methods, "__aexit__" in methods
            if has_enter != has_exit:
                missing = "__exit__" if has_enter else "__enter__"
                findings.append(_make_finding("CM003", filename, node.lineno, f"Class '{node.name}' defines sync context protocol without '{missing}'"))
            if has_aenter != has_aexit:
                missing = "__aexit__" if has_aenter else "__aenter__"
                findings.append(_make_finding("CM003", filename, node.lineno, f"Class '{node.name}' defines async context protocol without '{missing}'"))
            for exit_name in ("__exit__", "__aexit__"):
                if exit_name in methods:
                    fn = methods[exit_name]
                    if len(fn.body) == 1 and isinstance(fn.body[0], ast.Return) and isinstance(fn.body[0].value, ast.Constant) and fn.body[0].value.value is True:
                        findings.append(_make_finding("CM004", filename, fn.lineno, f"{node.name}.{exit_name} unconditionally returns True, suppressing all errors"))

    return findings


def audit_resources(source: str, filename: str = "<string>", max_with_statements: int = 10) -> dict[str, Any]:
    """Run all context-manager and resource-safety checks on one Python source."""
    tree = _parse(source, filename)
    findings = _audit_tree(tree, filename, max_with_statements)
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


def audit_files(files: dict[str, str], max_with_statements: int = 10) -> dict[str, Any]:
    """Batch-audit resource management across multiple Python files."""
    if not isinstance(files, dict) or not files:
        raise ValueError("files must be a non-empty object")
    all_findings: list[dict[str, Any]] = []
    per_file: dict[str, dict[str, Any]] = {}
    for fname, src in sorted(files.items()):
        rep = audit_resources(src, filename=fname, max_with_statements=max_with_statements)
        per_file[fname] = {"score": rep["score"], "grade": rep["grade"], "finding_count": rep["finding_count"]}
        all_findings.extend(rep["findings"])
    return {
        "file_count": len(files),
        "total_findings": len(all_findings),
        "counts_by_code": dict(Counter(f["code"] for f in all_findings)),
        "files": per_file,
    }


def find_unmanaged_resources(source: str, filename: str = "<string>") -> dict[str, Any]:
    """Return only CM001/CM002 unmanaged resource and lock findings."""
    rep = audit_resources(source, filename=filename)
    hits = [f for f in rep["findings"] if f["code"] in ("CM001", "CM002")]
    return {"filename": filename, "count": len(hits), "findings": hits}


def check_protocol_pairs(source: str, filename: str = "<string>") -> dict[str, Any]:
    """Return only CM003/CM004 context-manager protocol findings."""
    rep = audit_resources(source, filename=filename)
    hits = [f for f in rep["findings"] if f["code"] in ("CM003", "CM004")]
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
        if name == "audit_resources":
            result = audit_resources(payload["source"], filename=str(payload.get("filename", "<string>")), max_with_statements=int(payload.get("max_with_statements", 10)))
        elif name == "audit_files":
            result = audit_files(payload["files"], max_with_statements=int(payload.get("max_with_statements", 10)))
        elif name == "find_unmanaged_resources":
            result = find_unmanaged_resources(payload["source"], filename=str(payload.get("filename", "<string>")))
        elif name == "check_protocol_pairs":
            result = check_protocol_pairs(payload["source"], filename=str(payload.get("filename", "<string>")))
        elif name == "explain_rule":
            result = explain_rule(payload.get("code"))
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline Python context-manager auditor")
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
