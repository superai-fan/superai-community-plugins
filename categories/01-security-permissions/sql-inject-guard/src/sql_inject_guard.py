"""Pure-stdlib defensive Python AST and SQL parameterization risk scanner."""

from __future__ import annotations

import argparse
import ast
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-sql-inject-guard"

_SQL_CALL_NAMES = frozenset({"execute", "executemany", "executescript", "raw", "query", "text"})
_SQL_KEYWORD_RE = re.compile(r"\b(?:SELECT|INSERT|UPDATE|DELETE|DROP|ALTER|MERGE|REPLACE)\b", re.IGNORECASE)
_DYN_CLAUSE_RE = re.compile(r"\b(?:ORDER\s+BY|GROUP\s+BY|LIMIT|OFFSET)\s+(?:\{|%s|\?)", re.IGNORECASE)
_TEMPLATE_SLOT_RE = re.compile(r"\{([A-Za-z0-9_.]*)\}")
_PCT_SLOT_RE = re.compile(r"%(?:\([A-Za-z0-9_]+\))?[sd]")
_SEV_WEIGHT = {"critical": 35, "high": 22, "medium": 12, "low": 5}

_RULES_META: tuple[dict[str, str], ...] = (
    {"id": "SQL-FSTRING", "severity": "critical", "title": "f-string interpolation in SQL query"},
    {"id": "SQL-FORMAT", "severity": "critical", "title": ".format() interpolation in SQL query"},
    {"id": "SQL-PERCENT", "severity": "critical", "title": "% string formatting in SQL query"},
    {"id": "SQL-CONCAT", "severity": "critical", "title": "String concatenation (+) in SQL query"},
    {"id": "SQL-EXECUTESCRIPT", "severity": "high", "title": "Dynamic multi-statement executescript() call"},
    {"id": "SQL-RAW-VARIABLE", "severity": "medium", "title": "Non-literal SQL variable passed without traceable literal source"},
    {"id": "SQL-DYNAMIC-CLAUSE", "severity": "high", "title": "Dynamic identifier/bound token in ORDER BY/GROUP BY/LIMIT"},
    {"id": "SQL-SELECT-STAR", "severity": "low", "title": "Unbounded SELECT * query detected"},
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "scan_python_sql",
        "description": "Scan Python source via AST for unsafe dynamic SQL query construction.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "code": {"type": "string"},
                "filename": {"type": "string"},
            },
            "required": ["code"],
        },
    },
    {
        "name": "scan_sql_snippets",
        "description": "Audit raw SQL snippet strings for interpolation and risky clause patterns.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "snippets": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["snippets"],
        },
    },
    {
        "name": "suggest_parameterized",
        "description": "Suggest bound-parameter SQL rewrites for interpolated query templates.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "style": {"type": "string", "enum": ["qmark", "pyformat", "named"]},
            },
            "required": ["query"],
        },
    },
    {
        "name": "audit_query_builders",
        "description": "Audit multiple Python source files mapped by filename for SQL safety.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {"type": "object"},
            },
            "required": ["files"],
        },
    },
    {
        "name": "explain_rules",
        "description": "Return active SQL parameterization audit rules and remediation principles.",
        "inputSchema": {
            "type": "object",
            "properties": {},
        },
    },
]


def _classify_expr(node: ast.AST, env: dict[str, tuple[str, str]]) -> tuple[str, str]:
    """Return (kind, sample_text) for an AST expression representing a SQL string."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return "literal", node.value
    if isinstance(node, ast.JoinedStr):
        joined = "".join(
            p.value if isinstance(p, ast.Constant) and isinstance(p.value, str) else "{expr}"
            for p in node.values
        )
        return "fstring", joined
    if isinstance(node, ast.BinOp):
        if isinstance(node.op, ast.Mod):
            left_kind, left_txt = _classify_expr(node.left, env)
            if left_kind != "unknown":
                return "percent", left_txt
            return "percent", ""
        if isinstance(node.op, ast.Add):
            lk, lt = _classify_expr(node.left, env)
            rk, rt = _classify_expr(node.right, env)
            if lk == "literal" and rk == "literal":
                return "literal", lt + rt
            return "concat", (lt + rt).strip()
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "format":
        bk, bt = _classify_expr(node.func.value, env)
        return "format", bt if bk != "unknown" else ""
    if isinstance(node, ast.Name) and node.id in env:
        return env[node.id]
    return "unknown", ""


def _call_name(call: ast.Call) -> str:
    if isinstance(call.func, ast.Attribute):
        return call.func.attr
    if isinstance(call.func, ast.Name):
        return call.func.id
    return ""


def scan_python_sql(code: str, filename: str = "module.py") -> dict[str, Any]:
    """Scan Python source code via AST for unsafe SQL construction patterns."""
    if not isinstance(code, str):
        raise ValueError("code must be a string")
    try:
        tree = ast.parse(code, filename=filename)
    except SyntaxError as exc:
        raise ValueError(f"Syntax error in {filename}: {exc}") from exc

    findings: list[dict[str, Any]] = []
    safe_calls = 0

    def _walk_scope(stmts: list[ast.stmt], env: dict[str, tuple[str, str]]) -> None:
        nonlocal safe_calls
        local_env = dict(env)
        for stmt in stmts:
            if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name):
                local_env[stmt.targets[0].id] = _classify_expr(stmt.value, local_env)
            elif isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name) and stmt.value is not None:
                local_env[stmt.target.id] = _classify_expr(stmt.value, local_env)
            elif isinstance(stmt, ast.AugAssign) and isinstance(stmt.target, ast.Name) and isinstance(stmt.op, ast.Add):
                prev_k, prev_t = local_env.get(stmt.target.id, ("unknown", ""))
                rk, rt = _classify_expr(stmt.value, local_env)
                if prev_k == "literal" and rk == "literal":
                    local_env[stmt.target.id] = ("literal", prev_t + rt)
                else:
                    local_env[stmt.target.id] = ("concat", prev_t + rt)

            if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
                _walk_scope(stmt.body, local_env)
                continue
            if isinstance(stmt, ast.ClassDef):
                _walk_scope(stmt.body, local_env)
                continue
            for child_attr in ("body", "orelse", "finalbody"):
                child = getattr(stmt, child_attr, None)
                if isinstance(child, list) and child and isinstance(child[0], ast.stmt):
                    _walk_scope(child, local_env)
            if isinstance(stmt, ast.Try):
                for h in stmt.handlers:
                    _walk_scope(h.body, local_env)

            for node in ast.walk(stmt):
                if not isinstance(node, ast.Call):
                    continue
                if isinstance(stmt, (ast.If, ast.For, ast.While, ast.With, ast.Try)):
                    if node.lineno != stmt.lineno:
                        continue
                cname = _call_name(node)
                if cname not in _SQL_CALL_NAMES or not node.args:
                    continue
                arg0 = node.args[0]
                kind, sample = _classify_expr(arg0, local_env)
                looks_sql = bool(_SQL_KEYWORD_RE.search(sample)) or cname in ("execute", "executemany", "executescript")

                if cname == "executescript" and kind != "literal":
                    findings.append({
                        "rule_id": "SQL-EXECUTESCRIPT", "severity": "high", "file": filename,
                        "line": node.lineno, "call": cname,
                        "message": "Dynamic executescript() permits stacked SQL statements.",
                        "remediation": "Use single parameterized execute() calls instead.",
                    })
                    continue

                if kind == "literal" and looks_sql:
                    safe_calls += 1
                    continue
                if kind == "fstring" and looks_sql:
                    findings.append({
                        "rule_id": "SQL-FSTRING", "severity": "critical", "file": filename,
                        "line": node.lineno, "call": cname,
                        "message": "f-string interpolated directly into SQL query call.",
                        "remediation": "Use a constant SQL string with bound parameters (e.g. '?' or '%s').",
                    })
                elif kind == "format" and looks_sql:
                    findings.append({
                        "rule_id": "SQL-FORMAT", "severity": "critical", "file": filename,
                        "line": node.lineno, "call": cname,
                        "message": ".format() used to construct SQL query string.",
                        "remediation": "Replace .format() with bound parameter tuples/dicts.",
                    })
                elif kind == "percent" and looks_sql:
                    findings.append({
                        "rule_id": "SQL-PERCENT", "severity": "critical", "file": filename,
                        "line": node.lineno, "call": cname,
                        "message": "'%' formatting used to build SQL query string.",
                        "remediation": "Pass values as the second argument to execute(sql, params).",
                    })
                elif kind == "concat" and looks_sql:
                    findings.append({
                        "rule_id": "SQL-CONCAT", "severity": "critical", "file": filename,
                        "line": node.lineno, "call": cname,
                        "message": "String concatenation (+) used to assemble SQL query.",
                        "remediation": "Separate static SQL template from user-supplied parameters.",
                    })
                elif kind == "unknown" and cname in ("execute", "executemany"):
                    findings.append({
                        "rule_id": "SQL-RAW-VARIABLE", "severity": "medium", "file": filename,
                        "line": node.lineno, "call": cname,
                        "message": "Untraced dynamic variable passed to SQL execute call.",
                        "remediation": "Confirm the query originates from a constant template with bound params.",
                    })

    _walk_scope(tree.body, {})
    # Deduplicate same (file, line, rule_id)
    dedup: list[dict[str, Any]] = []
    seen: set[tuple[str, int, str]] = set()
    for f in findings:
        key = (f["file"], int(f["line"]), f["rule_id"])
        if key not in seen:
            seen.add(key)
            dedup.append(f)

    penalty = min(100, sum(_SEV_WEIGHT.get(f["severity"], 5) for f in dedup))
    verdict = "block" if any(f["severity"] == "critical" for f in dedup) or penalty >= 45 else (
        "warn" if dedup else "pass"
    )
    return {
        "filename": filename,
        "safe_parameterized_calls": safe_calls,
        "findings_count": len(dedup),
        "risk_score": penalty,
        "verdict": verdict,
        "findings": dedup,
    }


def scan_sql_snippets(snippets: list[str]) -> dict[str, Any]:
    """Audit raw SQL snippet strings for unsafe interpolation and risky clauses."""
    if not isinstance(snippets, list):
        raise ValueError("snippets must be a list of strings")
    findings: list[dict[str, Any]] = []
    for idx, raw in enumerate(snippets):
        sql = str(raw)
        if _TEMPLATE_SLOT_RE.search(sql):
            findings.append({"index": idx, "rule_id": "SQL-FORMAT", "severity": "critical", "message": "Curly-brace interpolation slot detected in SQL snippet."})
        if _PCT_SLOT_RE.search(sql):
            findings.append({"index": idx, "rule_id": "SQL-PERCENT", "severity": "medium", "message": "Verify '%s/%d' is a DBAPI placeholder and not Python '%' string formatting."})
        if _DYN_CLAUSE_RE.search(sql):
            findings.append({"index": idx, "rule_id": "SQL-DYNAMIC-CLAUSE", "severity": "high", "message": "Dynamic token inside ORDER BY/GROUP BY/LIMIT clause; validate against an allowlist."})
        if re.search(r"\bSELECT\s+\*(?:\s|,|$)", sql, re.IGNORECASE):
            findings.append({"index": idx, "rule_id": "SQL-SELECT-STAR", "severity": "low", "message": "SELECT * couples schema changes and may over-fetch sensitive columns."})
        if ";" in sql.strip().rstrip(";"):
            findings.append({"index": idx, "rule_id": "SQL-MULTI-STATEMENT", "severity": "high", "message": "Multiple SQL statements separated by ';' detected."})

    penalty = min(100, sum(_SEV_WEIGHT.get(f["severity"], 5) for f in findings))
    verdict = "block" if any(f["severity"] == "critical" for f in findings) else ("warn" if findings else "pass")
    return {"checked": len(snippets), "findings_count": len(findings), "verdict": verdict, "findings": findings}


def suggest_parameterized(query: str, style: str = "qmark") -> dict[str, Any]:
    """Convert interpolated SQL template placeholders into bound-parameter syntax."""
    if not isinstance(query, str) or not query.strip():
        raise ValueError("query must be a non-empty string")
    norm_style = style.strip().lower()
    if norm_style not in ("qmark", "pyformat", "named"):
        raise ValueError("style must be 'qmark', 'pyformat', or 'named'")

    params: list[str] = []

    def _replace_brace(m: re.Match[str]) -> str:
        raw_name = (m.group(1) or f"param_{len(params) + 1}").replace(".", "_")
        params.append(raw_name)
        if norm_style == "qmark":
            return "?"
        if norm_style == "pyformat":
            return "%s"
        return f":{raw_name}"

    # Remove quotes tightly wrapping a single placeholder like '{name}'.
    rewritten = re.sub(r"'\s*(\{[A-Za-z0-9_.]*\})\s*'", r"\1", query)
    rewritten = _TEMPLATE_SLOT_RE.sub(_replace_brace, rewritten)
    if norm_style == "named":
        example_params: Any = {name: f"<{name}>" for name in params}
        example_call = f'cursor.execute("{rewritten}", {example_params})'
    else:
        example_params = [f"<{name}>" for name in params]
        example_call = f'cursor.execute("{rewritten}", ({", ".join(example_params)}{"," if len(example_params) == 1 else ""}))'
    return {
        "style": norm_style,
        "original": query,
        "rewritten_sql": rewritten,
        "parameters": params,
        "example_call": example_call,
    }


def audit_query_builders(files: dict[str, str]) -> dict[str, Any]:
    """Audit a mapping of filename->Python source files for SQL parameterization safety."""
    if not isinstance(files, dict) or not files:
        raise ValueError("files must be a non-empty object mapping filenames to Python source")
    all_findings: list[dict[str, Any]] = []
    file_summary: dict[str, dict[str, Any]] = {}
    for fname, source in files.items():
        rep = scan_python_sql(str(source), filename=str(fname))
        file_summary[str(fname)] = {
            "verdict": rep["verdict"],
            "findings_count": rep["findings_count"],
            "safe_calls": rep["safe_parameterized_calls"],
        }
        all_findings.extend(rep["findings"])
    penalty = min(100, sum(_SEV_WEIGHT.get(f["severity"], 5) for f in all_findings))
    verdict = "block" if any(f["severity"] == "critical" for f in all_findings) or penalty >= 45 else (
        "warn" if all_findings else "pass"
    )
    return {
        "files_scanned": len(files),
        "risk_score": penalty,
        "verdict": verdict,
        "file_summary": file_summary,
        "findings": all_findings,
    }


def explain_rules() -> dict[str, Any]:
    """Return active SQL parameterization audit rules."""
    return {"plugin_id": PLUGIN_ID, "rule_count": len(_RULES_META), "rules": list(_RULES_META)}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "scan_python_sql":
            result = scan_python_sql(args["code"], filename=str(args.get("filename", "module.py")))
        elif tool_name == "scan_sql_snippets":
            result = scan_sql_snippets(args["snippets"])
        elif tool_name == "suggest_parameterized":
            result = suggest_parameterized(args["query"], style=str(args.get("style", "qmark")))
        elif tool_name == "audit_query_builders":
            result = audit_query_builders(args["files"])
        elif tool_name == "explain_rules":
            result = explain_rules()
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="SQL parameterization guard")
    parser.add_argument("--list-tools", action="store_true", help="List available MCP tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, payload)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
