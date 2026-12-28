"""Pure-stdlib Python AST static performance anti-pattern linter."""

from __future__ import annotations

import argparse
import ast
import json
import sys
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-py-perf-hotspot"

_RULE_CATALOG: dict[str, dict[str, str]] = {
    "PF001": {"severity": "medium", "title": "String concatenation (+=) inside loop", "hint": "Collect parts into a list and call ''.join(parts) once after the loop for O(n) scaling."},
    "PF002": {"severity": "medium", "title": "Repeated re.compile() inside loop or function", "hint": "Hoist constant re.compile(...) patterns to module scope."},
    "PF003": {"severity": "low", "title": "Membership check against literal list inside loop", "hint": "Convert the literal list to a set or frozenset constant for O(1) lookups."},
    "PF004": {"severity": "high", "title": "Nested loop O(n^2) hotspot", "hint": "Consider indexing the inner collection in a dict/set for O(n) lookup instead of scanning."},
    "PF005": {"severity": "low", "title": "sorted(...)[0] / [-1] full sort for extremum", "hint": "Replace sorted(items)[0] with min(items) or sorted(items)[-1] with max(items) for O(n)."},
    "PF006": {"severity": "low", "title": "Unnecessary list() copy inside len() or membership", "hint": "Drop list(...) around iterables inside sum/any/all/for or dict.keys() checks."},
}

_PENALTY = {"high": 18, "medium": 10, "low": 4}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_performance",
        "description": "Audit a Python source for static performance anti-patterns (PF001-PF006).",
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
        "description": "Batch-audit multiple Python source files with aggregate grades.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {"type": "object"},
            },
            "required": ["files"],
        },
    },
    {
        "name": "find_nested_loops",
        "description": "Return only PF004 nested-loop O(n^2) hotspot findings.",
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
        "name": "find_loop_allocs",
        "description": "Return loop-level string concat, regex compile, and list-scan findings (PF001-PF003).",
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
        "description": "Explain a rule code (PF001-PF006) or list all built-in rules.",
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


def _collect_str_vars(node: ast.AST) -> set[str]:
    names: set[str] = set()
    for sub in ast.walk(node):
        if isinstance(sub, ast.Assign) and isinstance(sub.value, ast.Constant) and isinstance(sub.value.value, str):
            for t in sub.targets:
                if isinstance(t, ast.Name):
                    names.add(t.id)
        elif isinstance(sub, ast.AnnAssign) and isinstance(sub.target, ast.Name):
            if isinstance(sub.annotation, ast.Name) and sub.annotation.id == "str":
                names.add(sub.target.id)
    return names


def _audit_tree(tree: ast.Module, filename: str) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []
    str_vars = _collect_str_vars(tree)

    def walk_node(node: ast.AST, loop_depth: int, in_func: bool) -> None:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for child in node.body:
                walk_node(child, 0, True)
            return
        if isinstance(node, (ast.For, ast.AsyncFor, ast.While)):
            new_depth = loop_depth + 1
            if new_depth >= 2:
                findings.append(_make_finding("PF004", filename, node.lineno, f"Nested loop depth {new_depth} risks O(n^{new_depth}) runtime"))
            for stmt in node.body:
                walk_node(stmt, new_depth, in_func)
            for stmt in node.orelse:
                walk_node(stmt, loop_depth, in_func)
            return

        if isinstance(node, ast.AugAssign) and isinstance(node.op, ast.Add) and loop_depth >= 1:
            is_str_rhs = isinstance(node.value, (ast.Constant, ast.JoinedStr)) and (not isinstance(node.value, ast.Constant) or isinstance(node.value.value, str))
            is_str_lhs = isinstance(node.target, ast.Name) and node.target.id in str_vars
            if is_str_rhs or is_str_lhs:
                findings.append(_make_finding("PF001", filename, node.lineno, "String '+=' inside loop causes repeated allocations"))

        if isinstance(node, ast.Compare) and loop_depth >= 1:
            for op, comp in zip(node.ops, node.comparators):
                if isinstance(op, (ast.In, ast.NotIn)) and isinstance(comp, ast.List) and len(comp.elts) >= 3:
                    findings.append(_make_finding("PF003", filename, node.lineno, f"Membership test against literal list ({len(comp.elts)} items) inside loop"))

        if isinstance(node, ast.Call):
            if (loop_depth >= 1 or in_func) and isinstance(node.func, ast.Attribute) and node.func.attr == "compile":
                if isinstance(node.func.value, ast.Name) and node.func.value.id == "re":
                    if node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
                        findings.append(_make_finding("PF002", filename, node.lineno, "Constant re.compile() inside loop/function should be hoisted to module scope"))
            if isinstance(node.func, ast.Name) and node.func.id in ("sum", "any", "all") and node.args:
                if isinstance(node.args[0], ast.ListComp):
                    findings.append(_make_finding("PF006", filename, node.lineno, f"Pass a generator expression directly to {node.func.id}() instead of a list comprehension"))

        if isinstance(node, ast.Subscript) and isinstance(node.value, ast.Call):
            if isinstance(node.value.func, ast.Name) and node.value.func.id == "sorted":
                idx_val: int | None = None
                if isinstance(node.slice, ast.Constant) and node.slice.value == 0:
                    idx_val = 0
                elif (
                    isinstance(node.slice, ast.UnaryOp)
                    and isinstance(node.slice.op, ast.USub)
                    and isinstance(node.slice.operand, ast.Constant)
                    and node.slice.operand.value == 1
                ):
                    idx_val = -1
                if idx_val is not None:
                    alt = "min" if idx_val == 0 else "max"
                    findings.append(_make_finding("PF005", filename, node.lineno, f"sorted(...)[{idx_val}] does full O(n log n) sort; use {alt}()"))

        for child in ast.iter_child_nodes(node):
            walk_node(child, loop_depth, in_func)

    walk_node(tree, 0, False)
    return findings


def audit_performance(source: str, filename: str = "<string>") -> dict[str, Any]:
    """Run all static performance checks (PF001-PF006) on a Python source."""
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


def audit_files(files: dict[str, str]) -> dict[str, Any]:
    """Batch-audit static performance anti-patterns across multiple files."""
    if not isinstance(files, dict) or not files:
        raise ValueError("files must be a non-empty object")
    all_findings: list[dict[str, Any]] = []
    per_file: dict[str, dict[str, Any]] = {}
    for fname, src in sorted(files.items()):
        rep = audit_performance(src, filename=fname)
        per_file[fname] = {"score": rep["score"], "grade": rep["grade"], "finding_count": rep["finding_count"]}
        all_findings.extend(rep["findings"])
    return {
        "file_count": len(files),
        "total_findings": len(all_findings),
        "counts_by_code": dict(Counter(f["code"] for f in all_findings)),
        "files": per_file,
    }


def find_nested_loops(source: str, filename: str = "<string>") -> dict[str, Any]:
    """Return only PF004 nested-loop hotspot findings."""
    rep = audit_performance(source, filename=filename)
    hits = [f for f in rep["findings"] if f["code"] == "PF004"]
    return {"filename": filename, "count": len(hits), "findings": hits}


def find_loop_allocs(source: str, filename: str = "<string>") -> dict[str, Any]:
    """Return only PF001-PF003 loop allocation/compile/lookup findings."""
    rep = audit_performance(source, filename=filename)
    hits = [f for f in rep["findings"] if f["code"] in ("PF001", "PF002", "PF003")]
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
        if name == "audit_performance":
            result = audit_performance(payload["source"], filename=str(payload.get("filename", "<string>")))
        elif name == "audit_files":
            result = audit_files(payload["files"])
        elif name == "find_nested_loops":
            result = find_nested_loops(payload["source"], filename=str(payload.get("filename", "<string>")))
        elif name == "find_loop_allocs":
            result = find_loop_allocs(payload["source"], filename=str(payload.get("filename", "<string>")))
        elif name == "explain_rule":
            result = explain_rule(payload.get("code"))
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline Python performance hotspot linter")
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
