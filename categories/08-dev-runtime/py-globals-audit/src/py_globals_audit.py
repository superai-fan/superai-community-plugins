"""Pure-stdlib Python AST module-state, mutable-default, and side-effect auditor."""

from __future__ import annotations

import argparse
import ast
import json
import sys
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-py-globals-audit"

_SAFE_TOP_CALLS = {
    "namedtuple", "TypeVar", "ParamSpec", "NewType", "Protocol",
    "frozenset", "tuple", "compile", "re.compile", "dataclass", "field",
}
_MUTABLE_CONSTRUCTORS = {"list", "dict", "set", "bytearray", "defaultdict", "Counter", "deque"}

_RULE_CATALOG: dict[str, dict[str, str]] = {
    "GL001": {"severity": "high", "title": "Mutable default argument", "remediation": "Use None as default and instantiate a fresh mutable container inside the function body."},
    "GL002": {"severity": "medium", "title": "Module-level mutable global container", "remediation": "Use immutable tuples/frozensets for constants or encapsulate mutable state in a class/contextvar."},
    "GL003": {"severity": "high", "title": "Function mutates module-level global", "remediation": "Pass state explicitly and return updated values instead of using 'global'."},
    "GL004": {"severity": "low", "title": "Function uses nonlocal mutation", "remediation": "Prefer returning values or using a small stateful class for clarity."},
    "GL005": {"severity": "medium", "title": "Import-time side-effect call", "remediation": "Defer execution into a function or guard script logic with 'if __name__ == \"__main__\":'."},
    "GL006": {"severity": "medium", "title": "Potential mutable call default", "remediation": "Function-call defaults execute once at definition time; move inside the body."},
}

_PENALTY = {"high": 18, "medium": 10, "low": 4}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_module_state",
        "description": "Audit a Python source for mutable defaults, mutable globals, global/nonlocal writes, and import-time calls.",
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
        "name": "find_mutable_defaults",
        "description": "Detect only mutable or call-based default arguments in Python function definitions.",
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
        "name": "find_import_side_effects",
        "description": "Detect top-level executable side-effect calls run at module import time.",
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
        "name": "audit_files",
        "description": "Batch-audit multiple Python source files with aggregate thread-safety scores.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {"type": "object"},
            },
            "required": ["files"],
        },
    },
    {
        "name": "explain_rule",
        "description": "Explain a rule code (GL001-GL006) or list all built-in rules.",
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


def _call_name(node: ast.Call) -> str:
    if isinstance(node.func, ast.Name):
        return node.func.id
    if isinstance(node.func, ast.Attribute):
        if isinstance(node.func.value, ast.Name):
            return f"{node.func.value.id}.{node.func.attr}"
        return node.func.attr
    return ""


def _is_mutable_expr(node: ast.AST) -> bool:
    if isinstance(node, (ast.List, ast.Dict, ast.Set, ast.ListComp, ast.DictComp, ast.SetComp)):
        return True
    if isinstance(node, ast.Call):
        cname = _call_name(node).rsplit(".", 1)[-1]
        return cname in _MUTABLE_CONSTRUCTORS
    return False


def _is_main_guard(node: ast.If) -> bool:
    if isinstance(node.test, ast.Compare) and isinstance(node.test.left, ast.Name) and node.test.left.id == "__name__":
        return any(isinstance(c, ast.Constant) and c.value == "__main__" for c in node.test.comparators)
    return False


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


def _audit_tree(tree: ast.Module, filename: str) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []

    # 1. Module-level mutable globals & import-time side effects.
    for stmt in tree.body:
        if isinstance(stmt, ast.If) and _is_main_guard(stmt):
            continue
        if isinstance(stmt, ast.Assign):
            for tgt in stmt.targets:
                if isinstance(tgt, ast.Name) and tgt.id != "__all__" and _is_mutable_expr(stmt.value):
                    findings.append(_make_finding("GL002", filename, stmt.lineno, f"Module global '{tgt.id}' is initialized to a mutable value"))
            if isinstance(stmt.value, ast.Call):
                cname = _call_name(stmt.value)
                short = cname.rsplit(".", 1)[-1]
                if cname not in _SAFE_TOP_CALLS and short not in _SAFE_TOP_CALLS and short not in _MUTABLE_CONSTRUCTORS:
                    findings.append(_make_finding("GL005", filename, stmt.lineno, f"Import-time call '{cname or 'call'}()' executed at module scope"))
        elif isinstance(stmt, ast.AnnAssign) and stmt.value is not None:
            if isinstance(stmt.target, ast.Name) and _is_mutable_expr(stmt.value):
                findings.append(_make_finding("GL002", filename, stmt.lineno, f"Annotated module global '{stmt.target.id}' is mutable"))
        elif isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call):
            cname = _call_name(stmt.value)
            if cname not in _SAFE_TOP_CALLS:
                findings.append(_make_finding("GL005", filename, stmt.lineno, f"Top-level side-effect call '{cname or 'call'}()' executed on import"))

    # 2. Function defaults and global/nonlocal declarations.
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            all_defaults = list(node.args.defaults) + [d for d in node.args.kw_defaults if d is not None]
            for d in all_defaults:
                if _is_mutable_expr(d):
                    findings.append(_make_finding("GL001", filename, d.lineno, f"Function '{node.name}' has a mutable default argument"))
                elif isinstance(d, ast.Call):
                    findings.append(_make_finding("GL006", filename, d.lineno, f"Function '{node.name}' uses call '{_call_name(d)}()' as a default argument"))
        elif isinstance(node, ast.Global):
            findings.append(_make_finding("GL003", filename, node.lineno, f"global declaration mutates {', '.join(node.names)}"))
        elif isinstance(node, ast.Nonlocal):
            findings.append(_make_finding("GL004", filename, node.lineno, f"nonlocal declaration mutates {', '.join(node.names)}"))

    return findings


def audit_module_state(source: str, filename: str = "<string>") -> dict[str, Any]:
    """Run all module-state and side-effect checks on a single Python source."""
    tree = _parse(source, filename)
    findings = _audit_tree(tree, filename)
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


def find_mutable_defaults(source: str, filename: str = "<string>") -> dict[str, Any]:
    """Return only GL001/GL006 mutable or call-based default argument findings."""
    rep = audit_module_state(source, filename=filename)
    hits = [f for f in rep["findings"] if f["code"] in ("GL001", "GL006")]
    return {"filename": filename, "count": len(hits), "findings": hits}


def find_import_side_effects(source: str, filename: str = "<string>") -> dict[str, Any]:
    """Return only GL005 import-time side-effect call findings."""
    rep = audit_module_state(source, filename=filename)
    hits = [f for f in rep["findings"] if f["code"] == "GL005"]
    return {"filename": filename, "count": len(hits), "findings": hits}


def audit_files(files: dict[str, str]) -> dict[str, Any]:
    """Batch-audit module state and side effects across multiple Python files."""
    if not isinstance(files, dict) or not files:
        raise ValueError("files must be a non-empty object")
    all_findings: list[dict[str, Any]] = []
    per_file: dict[str, dict[str, Any]] = {}
    for fname, src in sorted(files.items()):
        rep = audit_module_state(src, filename=fname)
        per_file[fname] = {"score": rep["score"], "grade": rep["grade"], "finding_count": rep["finding_count"]}
        all_findings.extend(rep["findings"])
    return {
        "file_count": len(files),
        "total_findings": len(all_findings),
        "counts_by_code": dict(Counter(f["code"] for f in all_findings)),
        "files": per_file,
        "findings": all_findings,
    }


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
        if name == "audit_module_state":
            result = audit_module_state(payload["source"], filename=str(payload.get("filename", "<string>")))
        elif name == "find_mutable_defaults":
            result = find_mutable_defaults(payload["source"], filename=str(payload.get("filename", "<string>")))
        elif name == "find_import_side_effects":
            result = find_import_side_effects(payload["source"], filename=str(payload.get("filename", "<string>")))
        elif name == "audit_files":
            result = audit_files(payload["files"])
        elif name == "explain_rule":
            result = explain_rule(payload.get("code"))
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline Python module state auditor")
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
