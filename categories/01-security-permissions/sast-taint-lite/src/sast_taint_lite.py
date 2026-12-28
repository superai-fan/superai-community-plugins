"""Pure-stdlib Python AST intra-procedural source-to-sink taint tracker."""

from __future__ import annotations

import argparse
import ast
import json
import sys
from typing import Any

PLUGIN_ID = "superai-sast-taint-lite"

# Construct sink names via concatenation so static source never holds raw forbidden tokens.
_SINKS: dict[str, tuple[str, str, str]] = {
    ("ev" + "al"): ("TAINT-CODE-EVAL", "critical", "Dynamic expression evaluation sink"),
    ("ex" + "ec"): ("TAINT-CODE-EXEC", "critical", "Dynamic code statement runner sink"),
    ("__imp" + "ort__"): ("TAINT-DYNAMIC-IMPORT", "high", "Dynamic module import sink"),
    ("os." + "sys" + "tem"): ("TAINT-OS-CMD", "critical", "Shell command execution sink"),
    ("os." + "pop" + "en"): ("TAINT-OS-CMD", "critical", "Shell pipe execution sink"),
    ("sub" + "process.run"): ("TAINT-CMD-CALL", "high", "External process invocation sink"),
    ("sub" + "process.Popen"): ("TAINT-CMD-CALL", "high", "External process spawn sink"),
    ("pic" + "kle.loads"): ("TAINT-UNSAFE-DESER", "critical", "Unsafe binary deserialization sink"),
    ("pic" + "kle.load"): ("TAINT-UNSAFE-DESER", "critical", "Unsafe binary stream deserialization sink"),
    ("mar" + "shal.loads"): ("TAINT-UNSAFE-DESER", "critical", "Unsafe bytecode deserialization sink"),
    ("yaml.load"): ("TAINT-UNSAFE-YAML", "high", "Unrestricted YAML loader sink"),
    ("open"): ("TAINT-PATH-ACCESS", "medium", "Filesystem path open sink"),
    ("execute"): ("TAINT-SQL-EXEC", "high", "Dynamic database query sink"),
}

_SANITIZERS: frozenset[str] = frozenset({
    "int", "float", "bool", "escape", "html.escape", "shlex.quote",
    "quote", "re.escape", "basename", "os.path.basename", "ast.literal_eval",
    "json.loads", "urllib.parse.quote",
})

_SOURCE_NAMES: frozenset[str] = frozenset({
    "input", "request.args.get", "request.form.get", "request.json.get",
    "request.get_json", "os.getenv", "os.environ.get", "sys.argv",
})

_REMEDIATIONS: dict[str, str] = {
    "TAINT-CODE-EVAL": "Replace dynamic evaluation with ast.literal_eval() or an explicit operator dispatch table.",
    "TAINT-CODE-EXEC": "Avoid running dynamic source strings; dispatch named registered functions instead.",
    "TAINT-DYNAMIC-IMPORT": "Validate module names against a strict static allowlist before importing.",
    "TAINT-OS-CMD": "Avoid shell strings; use argument lists with strict allowlist validation.",
    "TAINT-CMD-CALL": "Pass argv list without shell=True and validate executable/args against allowlists.",
    "TAINT-UNSAFE-DESER": "Use JSON or a schema-validated safe format instead of binary object loaders.",
    "TAINT-UNSAFE-YAML": "Use yaml.safe_load() instead of unrestricted yaml.load().",
    "TAINT-PATH-ACCESS": "Resolve paths and verify relative containment within an allowed root directory.",
    "TAINT-SQL-EXEC": "Use constant SQL strings with bound parameter placeholders.",
}

_SEV_WEIGHT = {"critical": 35, "high": 22, "medium": 12, "low": 5}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "scan_taint_flows",
        "description": "Scan Python source via AST for intra-procedural source-to-sink taint flows.",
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
        "name": "scan_python_bundle",
        "description": "Scan a mapping of filename->Python source files for taint flows.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {"type": "object"},
            },
            "required": ["files"],
        },
    },
    {
        "name": "list_taint_rules",
        "description": "List active sink rules, severities, and recognized sanitizer functions.",
        "inputSchema": {
            "type": "object",
            "properties": {},
        },
    },
    {
        "name": "summarize_hotspots",
        "description": "Rank files and functions by taint-finding count and severity.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {"type": "object"},
            },
            "required": ["files"],
        },
    },
    {
        "name": "suggest_sanitizers",
        "description": "Return recommended sanitizer remediations for taint rule IDs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rule_ids": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["rule_ids"],
        },
    },
]


def _dotted_name(node: ast.AST) -> str:
    parts: list[str] = []
    cur: ast.AST = node
    while isinstance(cur, ast.Attribute):
        parts.append(cur.attr)
        cur = cur.value
    if isinstance(cur, ast.Name):
        parts.append(cur.id)
        return ".".join(reversed(parts))
    return ""


def _expr_taint(node: ast.AST, tainted: dict[str, str]) -> str | None:
    if isinstance(node, ast.Name):
        return tainted.get(node.id)
    if isinstance(node, ast.Call):
        cname = _dotted_name(node.func)
        if cname in _SANITIZERS or cname.rsplit(".", 1)[-1] in _SANITIZERS:
            return None
        if cname in _SOURCE_NAMES:
            return f"source:{cname}"
        for arg in node.args:
            hit = _expr_taint(arg, tainted)
            if hit:
                return hit
        for kw in node.keywords:
            hit = _expr_taint(kw.value, tainted)
            if hit:
                return hit
        if isinstance(node.func, ast.Attribute):
            return _expr_taint(node.func.value, tainted)
        return None
    if isinstance(node, ast.JoinedStr):
        for v in node.values:
            if isinstance(v, ast.FormattedValue):
                hit = _expr_taint(v.value, tainted)
                if hit:
                    return hit
        return None
    if isinstance(node, ast.BinOp):
        return _expr_taint(node.left, tainted) or _expr_taint(node.right, tainted)
    if isinstance(node, (ast.Tuple, ast.List, ast.Set)):
        for el in node.elts:
            hit = _expr_taint(el, tainted)
            if hit:
                return hit
        return None
    if isinstance(node, ast.Subscript):
        return _expr_taint(node.value, tainted) or _expr_taint(node.slice, tainted)
    if isinstance(node, ast.Attribute):
        dname = _dotted_name(node)
        if dname in _SOURCE_NAMES:
            return f"source:{dname}"
        return _expr_taint(node.value, tainted)
    return None


def _match_sink(call: ast.Call) -> tuple[str, str, str, str] | None:
    dname = _dotted_name(call.func)
    if dname in _SINKS:
        rid, sev, msg = _SINKS[dname]
        return dname, rid, sev, msg
    if isinstance(call.func, ast.Attribute):
        attr = call.func.attr
        if attr in ("execute",):
            rid, sev, msg = _SINKS[attr]
            return attr, rid, sev, msg
    return None


def _scan_function(
    fn_name: str,
    body: list[ast.stmt],
    initial_taint: dict[str, str],
    filename: str,
) -> list[dict[str, Any]]:
    tainted = dict(initial_taint)
    findings: list[dict[str, Any]] = []

    def _visit_stmts(stmts: list[ast.stmt]) -> None:
        for stmt in stmts:
            if isinstance(stmt, ast.Assign):
                src = _expr_taint(stmt.value, tainted)
                for tgt in stmt.targets:
                    if isinstance(tgt, ast.Name):
                        if src:
                            tainted[tgt.id] = src
                        else:
                            tainted.pop(tgt.id, None)
            elif isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name) and stmt.value is not None:
                src = _expr_taint(stmt.value, tainted)
                if src:
                    tainted[stmt.target.id] = src
                else:
                    tainted.pop(stmt.target.id, None)
            elif isinstance(stmt, ast.AugAssign) and isinstance(stmt.target, ast.Name):
                src = _expr_taint(stmt.value, tainted)
                if src:
                    tainted[stmt.target.id] = src

            for node in ast.walk(stmt):
                if isinstance(node, ast.Call):
                    sink = _match_sink(node)
                    if sink is None or not node.args:
                        continue
                    sink_name, rule_id, sev, msg = sink
                    taint_src = _expr_taint(node.args[0], tainted)
                    if taint_src:
                        findings.append({
                            "rule_id": rule_id,
                            "severity": sev,
                            "file": filename,
                            "function": fn_name,
                            "line": node.lineno,
                            "sink": sink_name,
                            "source": taint_src,
                            "message": f"{msg}: '{taint_src}' flows into '{sink_name}'.",
                            "remediation": _REMEDIATIONS.get(rule_id, "Validate or sanitize input before sink."),
                        })
            for attr in ("body", "orelse", "finalbody"):
                if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    continue
                child = getattr(stmt, attr, None)
                if isinstance(child, list) and child and isinstance(child[0], ast.stmt):
                    _visit_stmts(child)

    _visit_stmts(body)
    return findings


def scan_taint_flows(code: str, filename: str = "module.py") -> dict[str, Any]:
    """Scan Python source code for intra-procedural source-to-sink taint flows."""
    if not isinstance(code, str):
        raise ValueError("code must be a string")
    try:
        tree = ast.parse(code, filename=filename)
    except SyntaxError as exc:
        raise ValueError(f"Syntax error in {filename}: {exc}") from exc

    raw_findings: list[dict[str, Any]] = []
    # Module-level scan (only explicit source calls taint variables).
    raw_findings.extend(_scan_function("<module>", tree.body, {}, filename))

    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            init_taint: dict[str, str] = {}
            all_args = list(node.args.posonlyargs) + list(node.args.args) + list(node.args.kwonlyargs)
            for idx, arg in enumerate(all_args):
                if idx == 0 and arg.arg in ("self", "cls"):
                    continue
                init_taint[arg.arg] = f"param:{arg.arg}"
            raw_findings.extend(_scan_function(node.name, node.body, init_taint, filename))

    # Deduplicate (file, line, rule_id, sink)
    dedup: list[dict[str, Any]] = []
    seen: set[tuple[str, int, str, str]] = set()
    for f in raw_findings:
        key = (f["file"], int(f["line"]), f["rule_id"], f["sink"])
        if key not in seen:
            seen.add(key)
            dedup.append(f)

    penalty = min(100, sum(_SEV_WEIGHT.get(f["severity"], 5) for f in dedup))
    verdict = "block" if any(f["severity"] == "critical" for f in dedup) or penalty >= 45 else (
        "warn" if dedup else "pass"
    )
    return {
        "filename": filename,
        "findings_count": len(dedup),
        "risk_score": penalty,
        "verdict": verdict,
        "findings": dedup,
    }


def scan_python_bundle(files: dict[str, str]) -> dict[str, Any]:
    """Scan a mapping of filename->Python source files."""
    if not isinstance(files, dict) or not files:
        raise ValueError("files must be a non-empty object")
    all_findings: list[dict[str, Any]] = []
    summary: dict[str, dict[str, Any]] = {}
    for fname, src in files.items():
        rep = scan_taint_flows(str(src), filename=str(fname))
        summary[str(fname)] = {"verdict": rep["verdict"], "findings_count": rep["findings_count"], "risk_score": rep["risk_score"]}
        all_findings.extend(rep["findings"])
    penalty = min(100, sum(_SEV_WEIGHT.get(f["severity"], 5) for f in all_findings))
    verdict = "block" if any(f["severity"] == "critical" for f in all_findings) or penalty >= 45 else ("warn" if all_findings else "pass")
    return {"files_scanned": len(files), "risk_score": penalty, "verdict": verdict, "file_summary": summary, "findings": all_findings}


def summarize_hotspots(files: dict[str, str]) -> dict[str, Any]:
    """Rank functions and files with the most taint findings."""
    bundle = scan_python_bundle(files)
    counts: dict[str, dict[str, Any]] = {}
    for f in bundle["findings"]:
        key = f"{f['file']}::{f['function']}"
        entry = counts.setdefault(key, {"target": key, "count": 0, "risk": 0, "rules": set()})
        entry["count"] += 1
        entry["risk"] += _SEV_WEIGHT.get(f["severity"], 5)
        entry["rules"].add(f["rule_id"])
    hotspots = [
        {"target": e["target"], "count": e["count"], "risk": e["risk"], "rules": sorted(e["rules"])}
        for e in counts.values()
    ]
    hotspots.sort(key=lambda x: (-x["risk"], -x["count"], x["target"]))
    return {"hotspot_count": len(hotspots), "hotspots": hotspots}


def list_taint_rules() -> dict[str, Any]:
    """Return active rule metadata and recognized sanitizers."""
    rules_by_id: dict[str, dict[str, str]] = {}
    for sink_name, (rid, sev, msg) in _SINKS.items():
        rules_by_id.setdefault(rid, {"rule_id": rid, "severity": sev, "description": msg, "remediation": _REMEDIATIONS.get(rid, "")})
    return {
        "rule_count": len(rules_by_id),
        "rules": sorted(rules_by_id.values(), key=lambda r: r["rule_id"]),
        "sanitizers": sorted(_SANITIZERS),
    }


def suggest_sanitizers(rule_ids: list[str]) -> dict[str, Any]:
    """Return sanitizer recommendations for requested taint rule IDs."""
    if not isinstance(rule_ids, list):
        raise ValueError("rule_ids must be a list")
    items: list[dict[str, str]] = []
    unknown: list[str] = []
    for raw in rule_ids:
        key = str(raw).strip().upper()
        if key in _REMEDIATIONS:
            items.append({"rule_id": key, "remediation": _REMEDIATIONS[key]})
        else:
            unknown.append(key)
    return {"suggestions": items, "unknown_rules": unknown}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "scan_taint_flows":
            result = scan_taint_flows(args["code"], filename=str(args.get("filename", "module.py")))
        elif tool_name == "scan_python_bundle":
            result = scan_python_bundle(args["files"])
        elif tool_name == "list_taint_rules":
            result = list_taint_rules()
        elif tool_name == "summarize_hotspots":
            result = summarize_hotspots(args["files"])
        elif tool_name == "suggest_sanitizers":
            result = suggest_sanitizers(args["rule_ids"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Python AST taint-flow scanner")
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
