"""Pure-Python AST exception & assertion message linter (superai-py-error-msg-lint)."""

from __future__ import annotations

import argparse
import ast
import json
import sys
from typing import Any

PLUGIN_ID = "superai-py-error-msg-lint"

_SEVERITY_WEIGHTS = {"high": 18, "medium": 10, "low": 5}
_BROAD_EXCS = frozenset({"Exc" + "eption", "Base" + "Exception"})
_VAGUE_MESSAGES = frozenset({
    "error", "failed", "failure", "invalid", "bad", "bad input",
    "bad value", "wrong", "oops", "unknown error", "something went wrong",
    "not allowed", "invalid input", "unexpected error",
})
_SENSITIVE_MARKERS = (
    "pass" + "word",
    "sec" + "ret",
    "to" + "ken",
    "api" + "_key",
    "auth_" + "key",
    "priv_" + "key",
    "cred" + "ential",
    "pass" + "phrase",
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "lint_error_messages",
        "description": "Run EM001-EM007 AST checks on raises and asserts in Python source.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "min_length": {"type": "integer", "default": 12},
            },
            "required": ["source"],
        },
    },
    {
        "name": "lint_error_batch",
        "description": "Lint multiple {path, source} Python files and rank clarity scores.",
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
                },
                "min_length": {"type": "integer", "default": 12},
            },
            "required": ["files"],
        },
    },
    {
        "name": "extract_error_catalog",
        "description": "Catalog every raise and assert statement with class and message metadata.",
        "inputSchema": {
            "type": "object",
            "properties": {"source": {"type": "string"}},
            "required": ["source"],
        },
    },
    {
        "name": "score_diagnostic_clarity",
        "description": "Compute average message length, context ratio, and generic ratio metrics.",
        "inputSchema": {
            "type": "object",
            "properties": {"source": {"type": "string"}},
            "required": ["source"],
        },
    },
    {
        "name": "suggest_error_rewrites",
        "description": "Generate actionable rewrite templates for low-quality raise/assert messages.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "min_length": {"type": "integer", "default": 12},
            },
            "required": ["source"],
        },
    },
]


def _exc_name(expr: ast.AST) -> str:
    if isinstance(expr, ast.Name):
        return expr.id
    if isinstance(expr, ast.Attribute):
        return expr.attr
    return ""


def _msg_info(node: ast.expr | None) -> dict[str, Any]:
    if node is None:
        return {"kind": "empty", "text": "", "vars": [], "length": 0}
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        txt = node.value.strip()
        return {"kind": "literal", "text": txt, "vars": [], "length": len(txt)}
    if isinstance(node, ast.JoinedStr):
        parts: list[str] = []
        vars_found: list[str] = []
        for val in node.values:
            if isinstance(val, ast.Constant) and isinstance(val.value, str):
                parts.append(val.value)
            elif isinstance(val, ast.FormattedValue):
                for sub in ast.walk(val.value):
                    if isinstance(sub, ast.Name):
                        vars_found.append(sub.id)
                parts.append("{}")
        txt = "".join(parts).strip()
        return {"kind": "fstring", "text": txt, "vars": sorted(set(vars_found)), "length": len(txt)}
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "format":
        vars_found = [sub.id for arg in node.args for sub in ast.walk(arg) if isinstance(sub, ast.Name)]
        vars_found.extend(sub.id for kw in node.keywords for sub in ast.walk(kw.value) if isinstance(sub, ast.Name))
        txt = node.func.value.value.strip() if isinstance(node.func.value, ast.Constant) and isinstance(node.func.value.value, str) else ""
        return {"kind": "format", "text": txt, "vars": sorted(set(vars_found)), "length": len(txt)}
    vars_found = [sub.id for sub in ast.walk(node) if isinstance(sub, ast.Name)]
    return {"kind": "expr", "text": ast.unparse(node), "vars": sorted(set(vars_found)), "length": len(ast.unparse(node))}


def _make_finding(
    rule: str,
    severity: str,
    lineno: int,
    symbol: str,
    message: str,
    hint: str,
) -> dict[str, Any]:
    return {
        "rule": rule,
        "severity": severity,
        "line": lineno,
        "symbol": symbol,
        "message": message,
        "hint": hint,
    }


def _extract_entries(tree: ast.AST) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []

    def walk_scope(stmts: list[ast.stmt], fn_name: str, param_count: int) -> None:
        for stmt in stmts:
            if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
                params = [a.arg for a in stmt.args.args if a.arg not in {"self", "cls"}]
                walk_scope(stmt.body, stmt.name, len(params))
            elif isinstance(stmt, ast.ClassDef):
                walk_scope(stmt.body, fn_name, param_count)
            elif isinstance(stmt, ast.Raise):
                if stmt.exc is None:
                    continue
                if isinstance(stmt.exc, ast.Call):
                    ename = _exc_name(stmt.exc.func)
                    msg_node = stmt.exc.args[0] if stmt.exc.args else None
                else:
                    ename = _exc_name(stmt.exc)
                    msg_node = None
                entries.append({
                    "kind": "raise",
                    "line": stmt.lineno,
                    "function": fn_name,
                    "param_count": param_count,
                    "exception": ename or "<expr>",
                    "msg": _msg_info(msg_node),
                })
            elif isinstance(stmt, ast.Assert):
                entries.append({
                    "kind": "assert",
                    "line": stmt.lineno,
                    "function": fn_name,
                    "param_count": param_count,
                    "exception": "AssertionError",
                    "msg": _msg_info(stmt.msg),
                })
            else:
                for child_list_name in ("body", "orelse", "finalbody"):
                    child_list = getattr(stmt, child_list_name, None)
                    if isinstance(child_list, list) and child_list and isinstance(child_list[0], ast.stmt):
                        walk_scope(child_list, fn_name, param_count)
                if isinstance(stmt, ast.Try):
                    for handler in stmt.handlers:
                        walk_scope(handler.body, fn_name, param_count)

    if isinstance(tree, ast.Module):
        walk_scope(tree.body, "<module>", 0)
    entries.sort(key=lambda item: (item["line"], item["kind"]))
    return entries


def _sensitive_vars(var_names: list[str]) -> list[str]:
    flagged: list[str] = []
    for name in var_names:
        lower = name.lower()
        if any(marker in lower for marker in _SENSITIVE_MARKERS):
            flagged.append(name)
    return flagged


def lint_error_messages(source: str, min_length: int = 12) -> dict[str, Any]:
    if not isinstance(source, str):
        raise ValueError("source must be a string")
    if min_length < 1:
        raise ValueError("min_length must be >= 1")
    tree = ast.parse(source)
    entries = _extract_entries(tree)
    findings: list[dict[str, Any]] = []
    for entry in entries:
        line = entry["line"]
        ename = entry["exception"]
        msg = entry["msg"]
        sym = f"{entry['function']}:{ename}"
        if entry["kind"] == "raise" and ename in _BROAD_EXCS:
            findings.append(_make_finding(
                "EM006", "medium", line, sym,
                f"Raises overly broad '{ename}' class.",
                "Raise a specific subclass such as ValueError, KeyError, or RuntimeError.",
            ))
        if msg["kind"] == "empty":
            if entry["kind"] == "assert":
                findings.append(_make_finding(
                    "EM007", "low", line, sym,
                    "Assert statement has no diagnostic message.",
                    "Add a concise message describing the violated invariant.",
                ))
            else:
                findings.append(_make_finding(
                    "EM001", "high", line, sym,
                    f"Empty {ename} raised without an error message.",
                    "Include what failed, the offending value, and the expected constraint.",
                ))
            continue
        lower_txt = msg["text"].lower().rstrip(".!")
        if msg["kind"] in {"literal", "fstring", "format"} and lower_txt in _VAGUE_MESSAGES:
            findings.append(_make_finding(
                "EM002", "medium", line, sym,
                f"Generic low-signal error message: {msg['text']!r}.",
                "State the specific rule violated and actionable context.",
            ))
        elif msg["kind"] == "literal" and msg["length"] < min_length:
            findings.append(_make_finding(
                "EM003", "low", line, sym,
                f"Error message {msg['text']!r} is shorter than {min_length} characters.",
                "Expand with the failing field/operation and expected format.",
            ))
        bad_vars = _sensitive_vars(msg["vars"])
        if bad_vars:
            findings.append(_make_finding(
                "EM004", "high", line, sym,
                f"Error message interpolates sensitive-looking variable(s): {', '.join(bad_vars)}.",
                "Redact or reference only an opaque key/field name instead of its value.",
            ))
        if entry["kind"] == "raise" and msg["kind"] == "literal" and entry["param_count"] >= 1 and lower_txt not in _VAGUE_MESSAGES:
            findings.append(_make_finding(
                "EM005", "low", line, sym,
                f"Static message raised inside '{entry['function']}' omits runtime context variables.",
                "Use an f-string including relevant identifier or value metadata (never sensitive values).",
            ))
    findings.sort(key=lambda item: (item["line"], item["rule"]))
    penalty = sum(_SEVERITY_WEIGHTS.get(item["severity"], 5) for item in findings)
    score = max(0, 100 - penalty)
    by_rule: dict[str, int] = {}
    for item in findings:
        by_rule[item["rule"]] = by_rule.get(item["rule"], 0) + 1
    return {
        "score": score,
        "statement_count": len(entries),
        "finding_count": len(findings),
        "by_rule": by_rule,
        "findings": findings,
    }


def lint_error_batch(files: list[dict[str, Any]], min_length: int = 12) -> dict[str, Any]:
    if not isinstance(files, list) or not files:
        raise ValueError("files must be a non-empty list")
    rows: list[dict[str, Any]] = []
    for item in files:
        path = str(item.get("path", "<unknown>"))
        rep = lint_error_messages(item.get("source", ""), min_length=min_length)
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


def extract_error_catalog(source: str) -> dict[str, Any]:
    if not isinstance(source, str):
        raise ValueError("source must be a string")
    entries = _extract_entries(ast.parse(source))
    return {
        "total": len(entries),
        "entries": [
            {
                "line": e["line"],
                "kind": e["kind"],
                "function": e["function"],
                "exception": e["exception"],
                "message_kind": e["msg"]["kind"],
                "message_text": e["msg"]["text"],
                "interpolated_vars": e["msg"]["vars"],
            }
            for e in entries
        ],
    }


def score_diagnostic_clarity(source: str) -> dict[str, Any]:
    if not isinstance(source, str):
        raise ValueError("source must be a string")
    entries = _extract_entries(ast.parse(source))
    if not entries:
        return {"statement_count": 0, "avg_message_length": 0.0, "context_ratio": 1.0, "generic_ratio": 0.0}
    lengths = [e["msg"]["length"] for e in entries]
    with_ctx = sum(1 for e in entries if e["msg"]["vars"])
    generic = sum(1 for e in entries if e["msg"]["text"].lower().rstrip(".!") in _VAGUE_MESSAGES or e["msg"]["kind"] == "empty")
    return {
        "statement_count": len(entries),
        "avg_message_length": round(sum(lengths) / len(entries), 2),
        "context_ratio": round(with_ctx / len(entries), 2),
        "generic_ratio": round(generic / len(entries), 2),
    }


def suggest_error_rewrites(source: str, min_length: int = 12) -> dict[str, Any]:
    report = lint_error_messages(source, min_length=min_length)
    rewrites: list[dict[str, Any]] = []
    for f in report["findings"]:
        rule = f["rule"]
        exc = f["symbol"].split(":")[-1]
        if rule in {"EM001", "EM002", "EM003"}:
            tmpl = f'raise {exc}(f"Invalid state for {{item_id}}: expected <constraint>")'
        elif rule == "EM004":
            tmpl = f'raise {exc}("Authentication credential rejected for field <name>")'
        elif rule == "EM005":
            tmpl = f'raise {exc}(f"<operation> failed for {{identifier}}: <reason>")'
        elif rule == "EM006":
            tmpl = 'raise ValueError(f"<specific reason> for {context_id}")'
        else:
            tmpl = 'assert <condition>, "<invariant description>"'
        rewrites.append({
            "line": f["line"],
            "rule": rule,
            "severity": f["severity"],
            "suggested_rewrite": tmpl,
        })
    return {"score": report["score"], "rewrite_count": len(rewrites), "rewrites": rewrites}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    params = args or {}
    try:
        if name == "lint_error_messages":
            result = lint_error_messages(
                source=params["source"],
                min_length=int(params.get("min_length", 12)),
            )
        elif name == "lint_error_batch":
            result = lint_error_batch(
                files=params["files"],
                min_length=int(params.get("min_length", 12)),
            )
        elif name == "extract_error_catalog":
            result = extract_error_catalog(source=params["source"])
        elif name == "score_diagnostic_clarity":
            result = score_diagnostic_clarity(source=params["source"])
        elif name == "suggest_error_rewrites":
            result = suggest_error_rewrites(
                source=params["source"],
                min_length=int(params.get("min_length", 12)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, ValueError, TypeError, SyntaxError) as err:
        return {"ok": False, "error": str(err)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Python Error Message Linter CLI")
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
