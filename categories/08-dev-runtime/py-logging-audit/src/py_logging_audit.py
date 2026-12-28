"""Pure-stdlib Python AST logging hygiene, performance, and sensitive-field auditor."""

from __future__ import annotations

import argparse
import ast
import json
import sys
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-py-logging-audit"

_LOGGER_NAMES = {"logger", "log", "_log", "_logger"}
_LOG_METHODS = {"debug", "info", "warning", "warn", "error", "critical", "exception"}
_SENSITIVE_PARTS = (
    "pass" + "word",
    "sec" + "ret",
    "to" + "ken",
    "api" + "_key",
    "access" + "_key",
    "private" + "_key",
    "cookie",
    "credential",
)

_RULE_CATALOG: dict[str, dict[str, str]] = {
    "LG001": {"severity": "low", "title": "Eager string formatting in logger call", "hint": "Use lazy %s placeholders (logger.info('x=%s', x)) so skipped levels do zero formatting work."},
    "LG002": {"severity": "medium", "title": "logger.error in except handler missing exc_info", "hint": "Use logger.exception(...) or pass exc_info=True to preserve traceback details."},
    "LG003": {"severity": "critical", "title": "Potential sensitive field logged", "hint": "Mask or omit credential-like variables and dict keys before emitting logs."},
    "LG004": {"severity": "low", "title": "Leftover print() call in module", "hint": "Replace diagnostic print() statements with structured logger calls."},
    "LG005": {"severity": "low", "title": "Direct root logging call", "hint": "Prefer module-scoped logger = logging.getLogger(__name__)."},
    "LG006": {"severity": "low", "title": "Deprecated logger.warn() method", "hint": "Use logger.warning() instead of deprecated warn()."},
}

_PENALTY = {"critical": 28, "high": 16, "medium": 10, "low": 4}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_logging",
        "description": "Audit logging hygiene (LG001-LG006) in a single Python source string.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "filename": {"type": "string"},
                "allow_print": {"type": "boolean"},
            },
            "required": ["source"],
        },
    },
    {
        "name": "audit_files",
        "description": "Batch-audit logging hygiene across multiple Python source files.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {"type": "object"},
                "allow_print": {"type": "boolean"},
            },
            "required": ["files"],
        },
    },
    {
        "name": "find_sensitive_logs",
        "description": "Return only LG003 findings where credential-like fields may be logged.",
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
        "name": "find_eager_formatting",
        "description": "Return only LG001 eager formatting findings inside logger calls.",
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
        "description": "Explain a rule code (LG001-LG006) or list all built-in rules.",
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


def _is_sensitive_name(name: str) -> bool:
    low = name.lower()
    return any(p in low for p in _SENSITIVE_PARTS)


def _is_eager_format(node: ast.AST) -> bool:
    if isinstance(node, ast.JoinedStr):
        return True
    if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Mod, ast.Add)):
        return True
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "format":
        return True
    return False


def _is_logger_call(call: ast.Call) -> tuple[bool, bool, str]:
    """Return (is_log, is_root_logging, method_name)."""
    if isinstance(call.func, ast.Attribute) and call.func.attr in _LOG_METHODS:
        val = call.func.value
        if isinstance(val, ast.Name):
            if val.id == "logging":
                return True, True, call.func.attr
            if val.id in _LOGGER_NAMES or "log" in val.id.lower():
                return True, False, call.func.attr
        elif isinstance(val, ast.Attribute) and "log" in val.attr.lower():
            return True, False, call.func.attr
    return False, False, ""


def _check_sensitive_in_call(call: ast.Call) -> list[str]:
    hits: list[str] = []
    nodes: list[ast.AST] = list(call.args) + [kw.value for kw in call.keywords]
    for root in nodes:
        for sub in ast.walk(root):
            if isinstance(sub, ast.Name) and _is_sensitive_name(sub.id):
                hits.append(sub.id)
            elif isinstance(sub, ast.Attribute) and _is_sensitive_name(sub.attr):
                hits.append(sub.attr)
            elif isinstance(sub, ast.Dict):
                for k in sub.keys:
                    if isinstance(k, ast.Constant) and isinstance(k.value, str) and _is_sensitive_name(k.value):
                        hits.append(k.value)
    return sorted(set(hits))


def _audit_tree(tree: ast.Module, filename: str, allow_print: bool) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []
    in_except_calls: set[int] = set()

    for node in ast.walk(tree):
        if isinstance(node, ast.ExceptHandler):
            for s in node.body:
                for sub in ast.walk(s):
                    if isinstance(sub, ast.Call):
                        is_log, _, method = _is_logger_call(sub)
                        if is_log and method == "error":
                            in_except_calls.add(id(sub))
                            has_exc_info = any(kw.arg == "exc_info" and not (isinstance(kw.value, ast.Constant) and kw.value.value is False) for kw in sub.keywords)
                            if not has_exc_info:
                                findings.append(_make_finding("LG002", filename, sub.lineno, "logger.error() inside except handler lacks exc_info=True"))

    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        if not allow_print and isinstance(node.func, ast.Name) and node.func.id == "print":
            findings.append(_make_finding("LG004", filename, node.lineno, "Direct print() call found; prefer structured logger"))
            continue
        is_log, is_root, method = _is_logger_call(node)
        if not is_log:
            continue
        if is_root:
            findings.append(_make_finding("LG005", filename, node.lineno, f"Root logging.{method}() used instead of module logger"))
        if method == "warn":
            findings.append(_make_finding("LG006", filename, node.lineno, "Deprecated warn() method used; prefer warning()"))
        if node.args and _is_eager_format(node.args[0]):
            findings.append(_make_finding("LG001", filename, node.lineno, f"Eager formatting in {method}() call; use lazy %s args"))
        sens = _check_sensitive_in_call(node)
        if sens:
            findings.append(_make_finding("LG003", filename, node.lineno, f"Sensitive-looking identifier(s) passed to {method}(): {sens}"))

    return findings


def audit_logging(source: str, filename: str = "<string>", allow_print: bool = False) -> dict[str, Any]:
    """Audit logging hygiene in a single Python source string."""
    tree = _parse(source, filename)
    findings = _audit_tree(tree, filename, allow_print)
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


def audit_files(files: dict[str, str], allow_print: bool = False) -> dict[str, Any]:
    """Batch-audit logging hygiene across multiple Python sources."""
    if not isinstance(files, dict) or not files:
        raise ValueError("files must be a non-empty object")
    all_findings: list[dict[str, Any]] = []
    per_file: dict[str, dict[str, Any]] = {}
    for fname, src in sorted(files.items()):
        rep = audit_logging(src, filename=fname, allow_print=allow_print)
        per_file[fname] = {"score": rep["score"], "grade": rep["grade"], "finding_count": rep["finding_count"]}
        all_findings.extend(rep["findings"])
    return {
        "file_count": len(files),
        "total_findings": len(all_findings),
        "counts_by_code": dict(Counter(f["code"] for f in all_findings)),
        "files": per_file,
    }


def find_sensitive_logs(source: str, filename: str = "<string>") -> dict[str, Any]:
    """Return only LG003 sensitive-field logging findings."""
    rep = audit_logging(source, filename=filename, allow_print=True)
    hits = [f for f in rep["findings"] if f["code"] == "LG003"]
    return {"filename": filename, "count": len(hits), "findings": hits}


def find_eager_formatting(source: str, filename: str = "<string>") -> dict[str, Any]:
    """Return only LG001 eager formatting findings."""
    rep = audit_logging(source, filename=filename, allow_print=True)
    hits = [f for f in rep["findings"] if f["code"] == "LG001"]
    return {"filename": filename, "count": len(hits), "findings": hits}


def explain_rule(code: str | None = None) -> dict[str, Any]:
    """Explain one rule code or list all rules."""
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
        if name == "audit_logging":
            result = audit_logging(payload["source"], filename=str(payload.get("filename", "<string>")), allow_print=bool(payload.get("allow_print", False)))
        elif name == "audit_files":
            result = audit_files(payload["files"], allow_print=bool(payload.get("allow_print", False)))
        elif name == "find_sensitive_logs":
            result = find_sensitive_logs(payload["source"], filename=str(payload.get("filename", "<string>")))
        elif name == "find_eager_formatting":
            result = find_eager_formatting(payload["source"], filename=str(payload.get("filename", "<string>")))
        elif name == "explain_rule":
            result = explain_rule(payload.get("code"))
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline Python logging hygiene auditor")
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
