"""Pure-stdlib AST linter for magic numbers, duplicate strings, and nested ternaries."""

from __future__ import annotations

import argparse
import ast
import json
import re
import sys
from collections import Counter, defaultdict
from typing import Any

PLUGIN_ID = "superai-py-magic-num-lint"

_TRIVIAL_NUMS = frozenset({-1, 0, 1, 2, 10, 100})
_PENALTY = {"high": 16, "medium": 10, "low": 4}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_literals",
        "description": "Audit a Python source for magic numbers, duplicate strings, nested ternaries, and long unpacks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "filename": {"type": "string"},
                "min_string_repeats": {"type": "integer"},
                "max_unpack_targets": {"type": "integer"},
            },
            "required": ["source"],
        },
    },
    {
        "name": "find_magic_numbers",
        "description": "Detect only unnamed magic numeric literals (MN001).",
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
        "name": "find_duplicate_strings",
        "description": "Detect repeated non-docstring string literals (MN002).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "min_repeats": {"type": "integer"},
                "min_length": {"type": "integer"},
            },
            "required": ["source"],
        },
    },
    {
        "name": "suggest_constants",
        "description": "Generate suggested UPPER_SNAKE_CASE constant declarations for repeated/magic literals.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "min_string_repeats": {"type": "integer"},
            },
            "required": ["source"],
        },
    },
    {
        "name": "audit_files",
        "description": "Batch-audit multiple Python source files with aggregate counts and grades.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {"type": "object"},
            },
            "required": ["files"],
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


def _docstring_node_ids(tree: ast.Module) -> set[int]:
    ids: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.body and isinstance(node.body[0], ast.Expr) and isinstance(node.body[0].value, ast.Constant):
                if isinstance(node.body[0].value.value, str):
                    ids.add(id(node.body[0].value))
    return ids


def _upper_const_value_ids(tree: ast.Module) -> set[int]:
    ids: set[int] = set()
    for stmt in tree.body:
        if isinstance(stmt, ast.Assign):
            if any(isinstance(t, ast.Name) and t.id.isupper() for t in stmt.targets):
                for sub in ast.walk(stmt.value):
                    ids.add(id(sub))
        elif isinstance(stmt, ast.AnnAssign) and stmt.value is not None:
            if isinstance(stmt.target, ast.Name) and stmt.target.id.isupper():
                for sub in ast.walk(stmt.value):
                    ids.add(id(sub))
    return ids


def _is_named_const_name(node: ast.AST | None) -> bool:
    return isinstance(node, ast.Name) and node.id.isupper()


def _to_const_name(val: Any, prefix: str = "CONST") -> str:
    if isinstance(val, str):
        cleaned = re.sub(r"[^A-Za-z0-9]+", "_", val).strip("_").upper()[:24]
        return f"STR_{cleaned}" if cleaned and not cleaned[0].isdigit() else f"{prefix}_TEXT"
    if isinstance(val, float):
        return f"{prefix}_{str(val).replace('.', '_').replace('-', 'NEG_')}"
    return f"{prefix}_{str(val).replace('-', 'NEG_')}"


def _audit_tree(
    tree: ast.Module,
    filename: str,
    min_string_repeats: int = 3,
    min_string_len: int = 4,
    max_unpack_targets: int = 4,
    max_string_len: int = 120,
) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []
    doc_ids = _docstring_node_ids(tree)
    const_ids = _upper_const_value_ids(tree)
    str_locs: dict[str, list[int]] = defaultdict(list)

    for node in ast.walk(tree):
        # MN001: magic numbers
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
            if id(node) not in const_ids and node.value not in _TRIVIAL_NUMS:
                findings.append({
                    "code": "MN001",
                    "severity": "low",
                    "filename": filename,
                    "line": node.lineno,
                    "value": node.value,
                    "message": f"Unnamed magic number {node.value!r} at line {node.lineno}",
                })

        # Collect strings for MN002 and check MN005 length
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            if id(node) in doc_ids or id(node) in const_ids:
                continue
            val = node.value.strip()
            if len(val) >= min_string_len and not val.isdigit():
                str_locs[val].append(node.lineno)
            if len(node.value) > max_string_len and "\n" not in node.value:
                findings.append({
                    "code": "MN005",
                    "severity": "low",
                    "filename": filename,
                    "line": node.lineno,
                    "message": f"Overly long single-line string literal ({len(node.value)} chars)",
                })

        # MN003: nested ternary expressions
        elif isinstance(node, ast.IfExp):
            if isinstance(node.body, ast.IfExp) or isinstance(node.orelse, ast.IfExp):
                findings.append({
                    "code": "MN003",
                    "severity": "medium",
                    "filename": filename,
                    "line": node.lineno,
                    "message": "Nested ternary conditional expression hurts readability",
                })

        # MN004: long tuple/list unpacking assignment
        elif isinstance(node, ast.Assign):
            for tgt in node.targets:
                if isinstance(tgt, (ast.Tuple, ast.List)) and len(tgt.elts) > max_unpack_targets:
                    findings.append({
                        "code": "MN004",
                        "severity": "medium",
                        "filename": filename,
                        "line": node.lineno,
                        "message": f"Long unpack assignment with {len(tgt.elts)} targets (limit {max_unpack_targets})",
                    })

    for sval, lines in sorted(str_locs.items(), key=lambda kv: -len(kv[1])):
        if len(lines) >= min_string_repeats:
            findings.append({
                "code": "MN002",
                "severity": "medium",
                "filename": filename,
                "line": lines[0],
                "value": sval,
                "occurrences": len(lines),
                "lines": lines,
                "message": f"String literal {sval[:32]!r} repeated {len(lines)} times",
            })

    return findings


def audit_literals(
    source: str,
    filename: str = "<string>",
    min_string_repeats: int = 3,
    max_unpack_targets: int = 4,
) -> dict[str, Any]:
    """Run all maintainability literal checks (MN001-MN005) on a Python source."""
    tree = _parse(source, filename)
    findings = _audit_tree(tree, filename, min_string_repeats=min_string_repeats, max_unpack_targets=max_unpack_targets)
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


def find_magic_numbers(source: str, filename: str = "<string>") -> dict[str, Any]:
    """Return only MN001 magic-number findings."""
    rep = audit_literals(source, filename=filename)
    hits = [f for f in rep["findings"] if f["code"] == "MN001"]
    return {"filename": filename, "count": len(hits), "findings": hits}


def find_duplicate_strings(source: str, min_repeats: int = 3, min_length: int = 4) -> dict[str, Any]:
    """Return only MN002 duplicate string-literal findings."""
    tree = _parse(source, "<string>")
    findings = _audit_tree(tree, "<string>", min_string_repeats=min_repeats, min_string_len=min_length)
    hits = [f for f in findings if f["code"] == "MN002"]
    return {"count": len(hits), "findings": hits}


def suggest_constants(source: str, min_string_repeats: int = 3) -> dict[str, Any]:
    """Generate module-level UPPER_SNAKE_CASE constant declarations."""
    rep = audit_literals(source, min_string_repeats=min_string_repeats)
    decls: list[str] = []
    seen_vals: set[tuple[str, Any]] = set()
    for f in rep["findings"]:
        if f["code"] == "MN001":
            key = ("num", f["value"])
            if key not in seen_vals:
                seen_vals.add(key)
                decls.append(f"{_to_const_name(f['value'], 'NUM')} = {f['value']!r}")
        elif f["code"] == "MN002":
            key = ("str", f["value"])
            if key not in seen_vals:
                seen_vals.add(key)
                decls.append(f"{_to_const_name(f['value'], 'STR')} = {f['value']!r}")
    return {"count": len(decls), "declarations": decls, "block": "\n".join(decls)}


def audit_files(files: dict[str, str]) -> dict[str, Any]:
    """Batch-audit multiple Python source files."""
    if not isinstance(files, dict) or not files:
        raise ValueError("files must be a non-empty object")
    all_findings: list[dict[str, Any]] = []
    per_file: dict[str, dict[str, Any]] = {}
    for fname, src in sorted(files.items()):
        rep = audit_literals(src, filename=fname)
        per_file[fname] = {"score": rep["score"], "grade": rep["grade"], "finding_count": rep["finding_count"]}
        all_findings.extend(rep["findings"])
    return {
        "file_count": len(files),
        "total_findings": len(all_findings),
        "counts_by_code": dict(Counter(f["code"] for f in all_findings)),
        "files": per_file,
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    payload = args if args is not None else {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "audit_literals":
            result = audit_literals(
                payload["source"],
                filename=str(payload.get("filename", "<string>")),
                min_string_repeats=int(payload.get("min_string_repeats", 3)),
                max_unpack_targets=int(payload.get("max_unpack_targets", 4)),
            )
        elif name == "find_magic_numbers":
            result = find_magic_numbers(payload["source"], filename=str(payload.get("filename", "<string>")))
        elif name == "find_duplicate_strings":
            result = find_duplicate_strings(
                payload["source"],
                min_repeats=int(payload.get("min_repeats", 3)),
                min_length=int(payload.get("min_length", 4)),
            )
        elif name == "suggest_constants":
            result = suggest_constants(payload["source"], min_string_repeats=int(payload.get("min_string_repeats", 3)))
        elif name == "audit_files":
            result = audit_files(payload["files"])
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline Python magic literals linter")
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
