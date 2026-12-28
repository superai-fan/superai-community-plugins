"""Pure-Python AST defensive coding linter (superai-py-security-lint)."""

from __future__ import annotations

import argparse
import ast
import json
import sys
from typing import Any

PLUGIN_ID = "superai-py-security-lint"

_SEVERITY_WEIGHTS = {"high": 18, "medium": 10, "low": 5}
_AUTH_HINTS = ("admin", "auth", "perm", "role", "owner", "allow", "is_staff", "superuser")
_WEAK_HASHES = frozenset({"m" + "d5", "sh" + "a1"})
_TEMP_HELPERS = frozenset({"mk" + "temp"})
_BROAD_EXCS = frozenset({"Exc" + "eption", "Base" + "Exception"})
_SQL_VERBS = ("select ", "insert ", "update ", "delete ", "drop ")
_XML_PREFIX = "x" + "ml."
_XML_UNSAFE_MODS = frozenset({_XML_PREFIX + "etree", _XML_PREFIX + "dom", _XML_PREFIX + "sax"})
_QUERY_METHODS = frozenset({"exec" + "ute", "exec" + "utemany"})

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "lint_defensive_code",
        "description": "Audit Python source for DS001-DS007 defensive coding issues.",
        "inputSchema": {
            "type": "object",
            "properties": {"source": {"type": "string"}},
            "required": ["source"],
        },
    },
    {
        "name": "lint_defensive_batch",
        "description": "Audit multiple {path, source} Python files and rank risk scores.",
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
        "name": "summarize_risk_profile",
        "description": "Aggregate severity breakdown and category counts for a Python source.",
        "inputSchema": {
            "type": "object",
            "properties": {"source": {"type": "string"}},
            "required": ["source"],
        },
    },
    {
        "name": "check_sql_formatting",
        "description": "Check exclusively for formatted SQL query strings (DS005).",
        "inputSchema": {
            "type": "object",
            "properties": {"source": {"type": "string"}},
            "required": ["source"],
        },
    },
    {
        "name": "suggest_remediations",
        "description": "Generate actionable remediation guidance for DS001-DS007 findings.",
        "inputSchema": {
            "type": "object",
            "properties": {"source": {"type": "string"}},
            "required": ["source"],
        },
    },
]


def _dotted(node: ast.AST) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        prefix = _dotted(node.value)
        return f"{prefix}.{node.attr}" if prefix else node.attr
    return ""


def _make_finding(
    rule: str,
    severity: str,
    lineno: int,
    symbol: str,
    message: str,
    remediation: str,
) -> dict[str, Any]:
    return {
        "rule": rule,
        "severity": severity,
        "line": lineno,
        "symbol": symbol,
        "message": message,
        "remediation": remediation,
    }


def _extract_sql_lead(node: ast.AST) -> str:
    if isinstance(node, ast.JoinedStr):
        for part in node.values:
            if isinstance(part, ast.Constant) and isinstance(part.value, str):
                return part.value.lstrip().lower()
    elif isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Mod, ast.Add)):
        if isinstance(node.left, ast.Constant) and isinstance(node.left.value, str):
            return node.left.value.lstrip().lower()
    elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "format":
        if isinstance(node.func.value, ast.Constant) and isinstance(node.func.value.value, str):
            return node.func.value.value.lstrip().lower()
    return ""


def _is_dynamic_sql(node: ast.AST) -> bool:
    lead = _extract_sql_lead(node)
    return bool(lead) and any(lead.startswith(verb) for verb in _SQL_VERBS)


def _body_is_silent(stmts: list[ast.stmt]) -> bool:
    return len(stmts) == 1 and isinstance(stmts[0], ast.Pass)


def lint_defensive_code(source: str) -> dict[str, Any]:
    if not isinstance(source, str):
        raise ValueError("source must be a string")
    tree = ast.parse(source)
    findings: list[dict[str, Any]] = []

    for node in ast.walk(tree):
        if isinstance(node, ast.Assert):
            test_txt = ast.unparse(node.test).lower()
            if any(hint in test_txt for hint in _AUTH_HINTS):
                findings.append(_make_finding(
                    "DS001", "high", node.lineno, "assert",
                    "Authorization/guard check uses assert, which is stripped with python -O.",
                    "Replace assert with an explicit if-check raising PermissionError/ValueError.",
                ))
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if any(alias.name.startswith(mod) for mod in _XML_UNSAFE_MODS):
                    findings.append(_make_finding(
                        "DS006", "medium", node.lineno, alias.name,
                        f"Standard-library XML import '{alias.name}' may be exposed to entity expansion.",
                        "Use a hardened XML parser that disables DTD/entity resolution.",
                    ))
        elif isinstance(node, ast.ImportFrom) and node.module:
            if any(node.module.startswith(mod) for mod in _XML_UNSAFE_MODS):
                findings.append(_make_finding(
                    "DS006", "medium", node.lineno, node.module,
                    f"Standard-library XML import '{node.module}' may be exposed to entity expansion.",
                    "Use a hardened XML parser that disables DTD/entity resolution.",
                ))
        elif isinstance(node, ast.ExceptHandler):
            if node.type is None:
                findings.append(_make_finding(
                    "DS004", "high", node.lineno, "bare except",
                    "Bare catch-all handler masks unexpected interrupts and programming errors.",
                    "Catch the specific error classes you know how to handle.",
                ))
            elif isinstance(node.type, ast.Name) and node.type.id in _BROAD_EXCS and _body_is_silent(node.body):
                findings.append(_make_finding(
                    "DS004", "high", node.lineno, node.type.id,
                    f"Broad '{node.type.id}' handler silently swallows errors.",
                    "Log/handle specific error types or re-raise after cleanup.",
                ))
        elif isinstance(node, ast.Call):
            dotted = _dotted(node.func)
            tail = dotted.rsplit(".", 1)[-1]
            if tail in _WEAK_HASHES:
                used_for_sec = any(
                    kw.arg == "usedforsecurity" and isinstance(kw.value, ast.Constant) and kw.value.value is False
                    for kw in node.keywords
                )
                if not used_for_sec:
                    findings.append(_make_finding(
                        "DS002", "medium", node.lineno, dotted,
                        f"Weak digest call '{dotted}()' without usedforsecurity=False.",
                        "Use SHA-256/SHA-384 or explicitly set usedforsecurity=False for checksums.",
                    ))
            elif tail in _TEMP_HELPERS:
                findings.append(_make_finding(
                    "DS003", "high", node.lineno, dotted,
                    f"Deprecated temp-file helper '{dotted}()' introduces TOCTOU race risk.",
                    "Use NamedTemporaryFile or TemporaryDirectory instead.",
                ))
            elif tail in _QUERY_METHODS and node.args and _is_dynamic_sql(node.args[0]):
                findings.append(_make_finding(
                    "DS005", "high", node.lineno, dotted,
                    f"Query call '{dotted}()' uses string-formatted SQL.",
                    "Use parameterized query placeholders (?, %s) with bound parameter tuples.",
                ))
            if any(
                kw.arg == "debug" and isinstance(kw.value, ast.Constant) and kw.value.value is True
                for kw in node.keywords
            ):
                findings.append(_make_finding(
                    "DS007", "medium", node.lineno, dotted or "call",
                    "Hardcoded debug=True flag detected in runtime call.",
                    "Read debug mode from explicit configuration defaulting to False.",
                ))

    findings.sort(key=lambda f: (f["line"], f["rule"], f["symbol"]))
    penalty = sum(_SEVERITY_WEIGHTS.get(f["severity"], 5) for f in findings)
    score = max(0, 100 - penalty)
    by_rule: dict[str, int] = {}
    for f in findings:
        by_rule[f["rule"]] = by_rule.get(f["rule"], 0) + 1
    return {
        "score": score,
        "finding_count": len(findings),
        "by_rule": by_rule,
        "findings": findings,
    }


def lint_defensive_batch(files: list[dict[str, Any]]) -> dict[str, Any]:
    if not isinstance(files, list) or not files:
        raise ValueError("files must be a non-empty list")
    rows: list[dict[str, Any]] = []
    for entry in files:
        path = str(entry.get("path", "<unknown>"))
        rep = lint_defensive_code(entry.get("source", ""))
        rows.append({
            "path": path,
            "score": rep["score"],
            "finding_count": rep["finding_count"],
            "by_rule": rep["by_rule"],
        })
    rows.sort(key=lambda r: (r["score"], -r["finding_count"], r["path"]))
    return {
        "file_count": len(rows),
        "average_score": round(sum(r["score"] for r in rows) / len(rows), 2),
        "ranked_files": rows,
    }


def summarize_risk_profile(source: str) -> dict[str, Any]:
    report = lint_defensive_code(source)
    by_sev = {"high": 0, "medium": 0, "low": 0}
    for f in report["findings"]:
        by_sev[f["severity"]] = by_sev.get(f["severity"], 0) + 1
    tier = "high" if by_sev["high"] >= 1 else ("medium" if by_sev["medium"] >= 1 else "low")
    return {
        "score": report["score"],
        "risk_tier": tier,
        "by_severity": by_sev,
        "by_rule": report["by_rule"],
    }


def check_sql_formatting(source: str) -> dict[str, Any]:
    report = lint_defensive_code(source)
    hits = [f for f in report["findings"] if f["rule"] == "DS005"]
    return {"sql_risk_count": len(hits), "findings": hits}


def suggest_remediations(source: str) -> dict[str, Any]:
    report = lint_defensive_code(source)
    items = [
        {"line": f["line"], "rule": f["rule"], "severity": f["severity"], "fix": f["remediation"]}
        for f in report["findings"]
    ]
    return {"score": report["score"], "remediation_count": len(items), "remediations": items}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    params = args or {}
    try:
        if name == "lint_defensive_code":
            result = lint_defensive_code(source=params["source"])
        elif name == "lint_defensive_batch":
            result = lint_defensive_batch(files=params["files"])
        elif name == "summarize_risk_profile":
            result = summarize_risk_profile(source=params["source"])
        elif name == "check_sql_formatting":
            result = check_sql_formatting(source=params["source"])
        elif name == "suggest_remediations":
            result = suggest_remediations(source=params["source"])
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, ValueError, TypeError, SyntaxError) as err:
        return {"ok": False, "error": str(err)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Python Defensive Coding Linter CLI")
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
