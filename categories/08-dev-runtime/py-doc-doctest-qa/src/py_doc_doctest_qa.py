"""Pure-Python AST docstring >>> snippet & syntax auditor (superai-py-doc-doctest-qa)."""

from __future__ import annotations

import argparse
import ast
import builtins
import json
import sys
from typing import Any

PLUGIN_ID = "superai-py-doc-doctest-qa"

_BUILTINS = frozenset(name for name in dir(builtins) if not name.startswith("_"))
_SEVERITY_WEIGHTS = {"high": 18, "medium": 10, "low": 4}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_doctests",
        "description": "Audit >>> doctest blocks via static AST parsing (zero dynamic running).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "require_output": {"type": "boolean", "default": False},
            },
            "required": ["source"],
        },
    },
    {
        "name": "extract_doctest_blocks",
        "description": "Extract structured >>> / ... snippet blocks and expected outputs from docstrings.",
        "inputSchema": {
            "type": "object",
            "properties": {"source": {"type": "string"}},
            "required": ["source"],
        },
    },
    {
        "name": "check_doctest_syntax",
        "description": "Check AST syntax validity of every doctest snippet without running code.",
        "inputSchema": {
            "type": "object",
            "properties": {"source": {"type": "string"}},
            "required": ["source"],
        },
    },
    {
        "name": "score_doctest_coverage",
        "description": "Compute fraction of public functions and classes that include doctest examples.",
        "inputSchema": {
            "type": "object",
            "properties": {"source": {"type": "string"}},
            "required": ["source"],
        },
    },
    {
        "name": "audit_doctests_batch",
        "description": "Audit multiple {path, source} Python files and rank doctest quality scores.",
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
]


def _collect_module_names(tree: ast.Module) -> set[str]:
    names = set(_BUILTINS)
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(node.name)
        elif isinstance(node, ast.Assign):
            for t in node.targets:
                if isinstance(t, ast.Name):
                    names.add(t.id)
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            names.add(node.target.id)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                names.add(alias.asname or alias.name.split(".", 1)[0])
        elif isinstance(node, ast.ImportFrom):
            for alias in node.names:
                if alias.name != "*":
                    names.add(alias.asname or alias.name)
    return names


def _parse_docstring_blocks(owner: str, doc_line: int, doc: str) -> list[dict[str, Any]]:
    raw_lines = doc.splitlines()
    blocks: list[dict[str, Any]] = []
    idx = 0
    while idx < len(raw_lines):
        raw = raw_lines[idx]
        stripped = raw.lstrip()
        if not stripped.startswith(">>>"):
            idx += 1
            continue
        start_line = doc_line + idx
        trailing_ws = raw.endswith((" ", "\t"))
        code_lines = [stripped[3:].lstrip(" ")]
        if stripped.strip() == ">>>":
            blocks.append({
                "owner": owner,
                "line": start_line,
                "code": "",
                "expected": "",
                "empty_prompt": True,
                "trailing_ws": trailing_ws,
                "missing_cont": False,
            })
            idx += 1
            continue
        idx += 1
        missing_cont = False
        while idx < len(raw_lines):
            nxt_raw = raw_lines[idx]
            nxt = nxt_raw.lstrip()
            if nxt.startswith("..."):
                code_lines.append(nxt[3:].lstrip(" ") if not nxt[3:].startswith("    ") else nxt[4:])
                trailing_ws = trailing_ws or nxt_raw.endswith((" ", "\t"))
                idx += 1
            elif nxt_raw.startswith(("        ", "\t\t")) and nxt and not nxt.startswith(">>>"):
                missing_cont = True
                break
            else:
                break
        expected_lines: list[str] = []
        while idx < len(raw_lines):
            cand = raw_lines[idx].lstrip()
            if not cand or cand.startswith(">>>"):
                break
            expected_lines.append(cand)
            idx += 1
        blocks.append({
            "owner": owner,
            "line": start_line,
            "code": "\n".join(code_lines).rstrip(),
            "expected": "\n".join(expected_lines).strip(),
            "empty_prompt": False,
            "trailing_ws": trailing_ws,
            "missing_cont": missing_cont,
        })
    return blocks


def _iter_doc_owners(tree: ast.Module) -> list[tuple[str, int, str]]:
    owners: list[tuple[str, int, str]] = []
    mod_doc = ast.get_docstring(tree, clean=False)
    if mod_doc and tree.body and isinstance(tree.body[0], ast.Expr):
        owners.append(("<module>", tree.body[0].lineno, mod_doc))
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            doc = ast.get_docstring(node, clean=False)
            if doc and node.body:
                owners.append((node.name, node.body[0].lineno, doc))
        elif isinstance(node, ast.ClassDef):
            doc = ast.get_docstring(node, clean=False)
            if doc and node.body:
                owners.append((node.name, node.body[0].lineno, doc))
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    mdoc = ast.get_docstring(item, clean=False)
                    if mdoc and item.body:
                        owners.append((f"{node.name}.{item.name}", item.body[0].lineno, mdoc))
    return owners


def extract_doctest_blocks(source: str) -> dict[str, Any]:
    if not isinstance(source, str):
        raise ValueError("source must be a string")
    tree = ast.parse(source)
    blocks: list[dict[str, Any]] = []
    for owner, line, doc in _iter_doc_owners(tree):
        blocks.extend(_parse_docstring_blocks(owner, line, doc))
    return {"block_count": len(blocks), "blocks": blocks}


def _record_defined_names(node: ast.AST, scope: set[str]) -> None:
    for sub in ast.walk(node):
        if isinstance(sub, ast.Name) and isinstance(sub.ctx, ast.Store):
            scope.add(sub.id)
        elif isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            scope.add(sub.name)
        elif isinstance(sub, ast.Import):
            for alias in sub.names:
                scope.add(alias.asname or alias.name.split(".", 1)[0])
        elif isinstance(sub, ast.ImportFrom):
            for alias in sub.names:
                if alias.name != "*":
                    scope.add(alias.asname or alias.name)
        elif isinstance(sub, ast.comprehension):
            for target in ast.walk(sub.target):
                if isinstance(target, ast.Name):
                    scope.add(target.id)


def _find_undefined_names(snippet_tree: ast.AST, known: set[str]) -> list[str]:
    local_defs: set[str] = set()
    _record_defined_names(snippet_tree, local_defs)
    visible = known | local_defs
    missing: set[str] = set()
    for sub in ast.walk(snippet_tree):
        if isinstance(sub, ast.Name) and isinstance(sub.ctx, ast.Load):
            if sub.id not in visible:
                missing.add(sub.id)
    return sorted(missing)


def audit_doctests(source: str, require_output: bool = False) -> dict[str, Any]:
    if not isinstance(source, str):
        raise ValueError("source must be a string")
    tree = ast.parse(source)
    known = _collect_module_names(tree)
    findings: list[dict[str, Any]] = []
    total_blocks = 0
    for owner, line, doc in _iter_doc_owners(tree):
        owner_scope = set(known)
        blocks = _parse_docstring_blocks(owner, line, doc)
        for blk in blocks:
            total_blocks += 1
            if blk["empty_prompt"]:
                findings.append({
                    "rule": "DT005",
                    "severity": "low",
                    "line": blk["line"],
                    "owner": owner,
                    "message": "Empty >>> doctest prompt line.",
                })
                continue
            if blk["trailing_ws"]:
                findings.append({
                    "rule": "DT005",
                    "severity": "low",
                    "line": blk["line"],
                    "owner": owner,
                    "message": "Trailing whitespace in doctest prompt line.",
                })
            if blk["missing_cont"]:
                findings.append({
                    "rule": "DT003",
                    "severity": "medium",
                    "line": blk["line"],
                    "owner": owner,
                    "message": "Multiline doctest block appears to be missing '...' continuation prefix.",
                })
            try:
                parsed = ast.parse(blk["code"], mode="single")
            except SyntaxError as err:
                findings.append({
                    "rule": "DT001",
                    "severity": "high",
                    "line": blk["line"],
                    "owner": owner,
                    "message": f"Doctest syntax error: {err.msg}",
                })
                continue
            undefined = _find_undefined_names(parsed, owner_scope)
            if undefined:
                findings.append({
                    "rule": "DT002",
                    "severity": "medium",
                    "line": blk["line"],
                    "owner": owner,
                    "message": f"Undefined name(s) in doctest: {', '.join(undefined)}.",
                })
            _record_defined_names(parsed, owner_scope)
            is_expr = len(parsed.body) == 1 and isinstance(parsed.body[0], ast.Expr)
            if require_output and is_expr and not blk["expected"]:
                findings.append({
                    "rule": "DT004",
                    "severity": "low",
                    "line": blk["line"],
                    "owner": owner,
                    "message": "Expression doctest has no expected output line.",
                })
    findings.sort(key=lambda f: (f["line"], f["rule"]))
    penalty = sum(_SEVERITY_WEIGHTS.get(f["severity"], 4) for f in findings)
    score = max(0, 100 - penalty)
    by_rule: dict[str, int] = {}
    for f in findings:
        by_rule[f["rule"]] = by_rule.get(f["rule"], 0) + 1
    return {
        "score": score,
        "block_count": total_blocks,
        "finding_count": len(findings),
        "by_rule": by_rule,
        "findings": findings,
    }


def check_doctest_syntax(source: str) -> dict[str, Any]:
    extracted = extract_doctest_blocks(source)
    errors: list[dict[str, Any]] = []
    valid_count = 0
    for blk in extracted["blocks"]:
        if blk["empty_prompt"]:
            errors.append({"owner": blk["owner"], "line": blk["line"], "error": "empty prompt"})
            continue
        try:
            ast.parse(blk["code"], mode="single")
            valid_count += 1
        except SyntaxError as err:
            errors.append({"owner": blk["owner"], "line": blk["line"], "error": err.msg})
    return {
        "total_blocks": extracted["block_count"],
        "valid_blocks": valid_count,
        "error_count": len(errors),
        "errors": errors,
    }


def score_doctest_coverage(source: str) -> dict[str, Any]:
    if not isinstance(source, str):
        raise ValueError("source must be a string")
    tree = ast.parse(source)
    public_symbols = [
        node for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and not node.name.startswith("_")
    ]
    covered: list[str] = []
    uncovered: list[str] = []
    for node in public_symbols:
        doc = ast.get_docstring(node, clean=False) or ""
        if ">>>" in doc:
            covered.append(node.name)
        else:
            uncovered.append(node.name)
    ratio = round(len(covered) / len(public_symbols), 2) if public_symbols else 1.0
    return {
        "public_count": len(public_symbols),
        "covered_count": len(covered),
        "coverage_ratio": ratio,
        "covered": covered,
        "uncovered": uncovered,
    }


def audit_doctests_batch(files: list[dict[str, Any]]) -> dict[str, Any]:
    if not isinstance(files, list) or not files:
        raise ValueError("files must be a non-empty list")
    rows: list[dict[str, Any]] = []
    for entry in files:
        path = str(entry.get("path", "<unknown>"))
        rep = audit_doctests(entry.get("source", ""))
        rows.append({
            "path": path,
            "score": rep["score"],
            "block_count": rep["block_count"],
            "finding_count": rep["finding_count"],
        })
    rows.sort(key=lambda r: (r["score"], -r["finding_count"], r["path"]))
    return {
        "file_count": len(rows),
        "average_score": round(sum(r["score"] for r in rows) / len(rows), 2),
        "ranked_files": rows,
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    params = args or {}
    try:
        if name == "audit_doctests":
            result = audit_doctests(source=params["source"], require_output=bool(params.get("require_output", False)))
        elif name == "extract_doctest_blocks":
            result = extract_doctest_blocks(source=params["source"])
        elif name == "check_doctest_syntax":
            result = check_doctest_syntax(source=params["source"])
        elif name == "score_doctest_coverage":
            result = score_doctest_coverage(source=params["source"])
        elif name == "audit_doctests_batch":
            result = audit_doctests_batch(files=params["files"])
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, ValueError, TypeError, SyntaxError) as err:
        return {"ok": False, "error": str(err)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Python Doctest AST Auditor CLI")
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
