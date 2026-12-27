"""Pure-Python AST PEP 8 naming, shadowing & export linter (superai-ast-naming-lint)."""

from __future__ import annotations

import argparse
import ast
import builtins
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-ast-naming-lint"

_SNAKE_RE = re.compile(r"^_?[a-z][a-z0-9_]*_?$")
_UPPER_RE = re.compile(r"^_?[A-Z][A-Z0-9_]*$")
_CAMEL_CLASS_RE = re.compile(r"^_?[A-Z][a-zA-Z0-9]*$")
_AMBIGUOUS_NAMES = frozenset({"l", "O", "I"})
_COMMON_BUILTINS = frozenset(name for name in dir(builtins) if not name.startswith("_"))
_SEVERITY_WEIGHTS = {"high": 14, "medium": 8, "low": 4}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "lint_naming",
        "description": "Audit Python source for NM001-NM007 PEP 8 naming, shadowing, and __all__ issues.",
        "inputSchema": {
            "type": "object",
            "properties": {"source": {"type": "string"}},
            "required": ["source"],
        },
    },
    {
        "name": "lint_naming_batch",
        "description": "Lint multiple {path, source} Python files and rank naming scores.",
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
        "name": "find_builtin_shadows",
        "description": "List bindings shadowing Python built-in names with line numbers and scopes.",
        "inputSchema": {
            "type": "object",
            "properties": {"source": {"type": "string"}},
            "required": ["source"],
        },
    },
    {
        "name": "check_dunder_all",
        "description": "Verify __all__ entries exist in module scope and contain no duplicates.",
        "inputSchema": {
            "type": "object",
            "properties": {"source": {"type": "string"}},
            "required": ["source"],
        },
    },
    {
        "name": "suggest_renames",
        "description": "Generate canonical PEP 8 rename suggestions for flagged identifiers.",
        "inputSchema": {
            "type": "object",
            "properties": {"source": {"type": "string"}},
            "required": ["source"],
        },
    },
]


def _to_snake(name: str) -> str:
    step1 = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1_\2", name)
    step2 = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", step1)
    return step2.lower()


def _to_camel(name: str) -> str:
    parts = [p for p in name.strip("_").split("_") if p]
    return "".join(p.capitalize() for p in parts) or name


def _is_dunder(name: str) -> bool:
    return name.startswith("__") and name.endswith("__") and len(name) > 4


def _make_finding(
    rule: str,
    severity: str,
    lineno: int,
    symbol: str,
    message: str,
    suggested_name: str = "",
) -> dict[str, Any]:
    return {
        "rule": rule,
        "severity": severity,
        "line": lineno,
        "symbol": symbol,
        "message": message,
        "suggested_name": suggested_name,
    }


def _collect_defined_symbols(tree: ast.Module) -> set[str]:
    defined: set[str] = set()
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            defined.add(node.name)
        elif isinstance(node, ast.Assign):
            for t in node.targets:
                if isinstance(t, ast.Name):
                    defined.add(t.id)
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            defined.add(node.target.id)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                defined.add(alias.asname or alias.name.split(".", 1)[0])
        elif isinstance(node, ast.ImportFrom):
            for alias in node.names:
                if alias.name != "*":
                    defined.add(alias.asname or alias.name)
    return defined


def check_dunder_all(source: str) -> dict[str, Any]:
    if not isinstance(source, str):
        raise ValueError("source must be a string")
    tree = ast.parse(source)
    entries: list[str] = []
    has_all = False
    line_no = 0
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for t in node.targets:
                if isinstance(t, ast.Name) and t.id == "__all__":
                    has_all = True
                    line_no = node.lineno
                    if isinstance(node.value, (ast.List, ast.Tuple)):
                        entries = [
                            elt.value for elt in node.value.elts
                            if isinstance(elt, ast.Constant) and isinstance(elt.value, str)
                        ]
    if not has_all:
        return {"has_dunder_all": False, "line": 0, "exports": [], "missing": [], "duplicates": []}
    defined = _collect_defined_symbols(tree)
    seen: set[str] = set()
    dupes: list[str] = []
    for name in entries:
        if name in seen and name not in dupes:
            dupes.append(name)
        seen.add(name)
    missing = sorted(name for name in seen if name not in defined)
    return {
        "has_dunder_all": True,
        "line": line_no,
        "exports": entries,
        "missing": missing,
        "duplicates": dupes,
    }


def _check_function(
    fn: ast.FunctionDef | ast.AsyncFunctionDef,
    in_class: bool,
    findings: list[dict[str, Any]],
    shadows: list[dict[str, Any]],
) -> None:
    if not _is_dunder(fn.name) and not _SNAKE_RE.match(fn.name):
        findings.append(_make_finding(
            "NM001", "low", fn.lineno, fn.name,
            f"Function '{fn.name}' is not snake_case.",
            suggested_name=_to_snake(fn.name),
        ))
    if fn.name in _COMMON_BUILTINS:
        findings.append(_make_finding(
            "NM004", "medium", fn.lineno, fn.name,
            f"Function '{fn.name}' shadows Python built-in.",
            suggested_name=f"{fn.name}_value",
        ))
        shadows.append({"name": fn.name, "line": fn.lineno, "scope": "function_def"})
    deco_names = {d.id for d in fn.decorator_list if isinstance(d, ast.Name)}
    args = list(fn.args.posonlyargs) + list(fn.args.args)
    if in_class and "staticmethod" not in deco_names and args:
        first_arg = args[0].arg
        expected = "cls" if "classmethod" in deco_names else "self"
        if fn.name == "__new__":
            expected = "cls"
        if first_arg != expected:
            findings.append(_make_finding(
                "NM007", "medium", fn.lineno, f"{fn.name}({first_arg})",
                f"First argument of '{fn.name}' should be '{expected}', got '{first_arg}'.",
                suggested_name=expected,
            ))
    all_params = args + list(fn.args.kwonlyargs)
    for param in all_params:
        pname = param.arg
        if pname in _AMBIGUOUS_NAMES:
            findings.append(_make_finding(
                "NM005", "low", fn.lineno, pname,
                f"Ambiguous single-letter parameter '{pname}' in '{fn.name}'.",
                suggested_name="value",
            ))
        elif pname in _COMMON_BUILTINS:
            findings.append(_make_finding(
                "NM004", "medium", fn.lineno, pname,
                f"Parameter '{pname}' in '{fn.name}' shadows Python built-in.",
                suggested_name=f"{pname}_val",
            ))
            shadows.append({"name": pname, "line": fn.lineno, "scope": f"param:{fn.name}"})
        elif not _SNAKE_RE.match(pname):
            findings.append(_make_finding(
                "NM001", "low", fn.lineno, pname,
                f"Parameter '{pname}' in '{fn.name}' is not snake_case.",
                suggested_name=_to_snake(pname),
            ))
    for node in ast.walk(fn):
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    vname = target.id
                    if vname in _AMBIGUOUS_NAMES:
                        findings.append(_make_finding(
                            "NM005", "low", node.lineno, vname,
                            f"Ambiguous single-letter variable '{vname}' in '{fn.name}'.",
                            suggested_name="item",
                        ))
                    elif vname in _COMMON_BUILTINS:
                        findings.append(_make_finding(
                            "NM004", "medium", node.lineno, vname,
                            f"Variable '{vname}' in '{fn.name}' shadows Python built-in.",
                            suggested_name=f"{vname}_data",
                        ))
                        shadows.append({"name": vname, "line": node.lineno, "scope": f"local:{fn.name}"})


def lint_naming(source: str) -> dict[str, Any]:
    if not isinstance(source, str):
        raise ValueError("source must be a string")
    tree = ast.parse(source)
    findings: list[dict[str, Any]] = []
    shadows: list[dict[str, Any]] = []

    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            if not _CAMEL_CLASS_RE.match(node.name):
                findings.append(_make_finding(
                    "NM002", "medium", node.lineno, node.name,
                    f"Class '{node.name}' should use CapWords naming.",
                    suggested_name=_to_camel(node.name),
                ))
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    _check_function(item, True, findings, shadows)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            _check_function(node, False, findings, shadows)
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    tname = target.id
                    if tname in _AMBIGUOUS_NAMES:
                        findings.append(_make_finding(
                            "NM005", "low", node.lineno, tname,
                            f"Ambiguous module-level name '{tname}'.",
                            suggested_name="ITEM",
                        ))
                    elif tname in _COMMON_BUILTINS:
                        findings.append(_make_finding(
                            "NM004", "medium", node.lineno, tname,
                            f"Module binding '{tname}' shadows Python built-in.",
                            suggested_name=f"{tname.upper()}_VALUE",
                        ))
                        shadows.append({"name": tname, "line": node.lineno, "scope": "module"})
                    elif isinstance(node.value, ast.Constant) and not tname.startswith("_") and not _UPPER_RE.match(tname):
                        findings.append(_make_finding(
                            "NM003", "low", node.lineno, tname,
                            f"Module constant '{tname}' should use UPPER_CASE.",
                            suggested_name=_to_snake(tname).upper(),
                        ))

    all_report = check_dunder_all(source)
    for missing in all_report["missing"]:
        findings.append(_make_finding(
            "NM006", "high", all_report["line"], missing,
            f"'__all__' exports undefined symbol '{missing}'.",
            suggested_name="",
        ))
    for dupe in all_report["duplicates"]:
        findings.append(_make_finding(
            "NM006", "low", all_report["line"], dupe,
            f"'__all__' lists duplicate symbol '{dupe}'.",
            suggested_name="",
        ))

    findings.sort(key=lambda item: (item["line"], item["rule"], item["symbol"]))
    penalty = sum(_SEVERITY_WEIGHTS.get(item["severity"], 4) for item in findings)
    score = max(0, 100 - penalty)
    by_rule: dict[str, int] = {}
    for item in findings:
        by_rule[item["rule"]] = by_rule.get(item["rule"], 0) + 1
    return {
        "score": score,
        "finding_count": len(findings),
        "by_rule": by_rule,
        "shadow_count": len(shadows),
        "findings": findings,
    }


def lint_naming_batch(files: list[dict[str, Any]]) -> dict[str, Any]:
    if not isinstance(files, list) or not files:
        raise ValueError("files must be a non-empty list")
    rows: list[dict[str, Any]] = []
    for entry in files:
        path = str(entry.get("path", "<unknown>"))
        rep = lint_naming(entry.get("source", ""))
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


def find_builtin_shadows(source: str) -> dict[str, Any]:
    report = lint_naming(source)
    hits = [f for f in report["findings"] if f["rule"] == "NM004"]
    return {"shadow_count": len(hits), "shadows": hits}


def suggest_renames(source: str) -> dict[str, Any]:
    report = lint_naming(source)
    suggestions = [
        {
            "line": f["line"],
            "rule": f["rule"],
            "current": f["symbol"],
            "suggested": f["suggested_name"],
            "reason": f["message"],
        }
        for f in report["findings"]
        if f["suggested_name"]
    ]
    return {"suggestion_count": len(suggestions), "suggestions": suggestions}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    params = args or {}
    try:
        if name == "lint_naming":
            result = lint_naming(source=params["source"])
        elif name == "lint_naming_batch":
            result = lint_naming_batch(files=params["files"])
        elif name == "find_builtin_shadows":
            result = find_builtin_shadows(source=params["source"])
        elif name == "check_dunder_all":
            result = check_dunder_all(source=params["source"])
        elif name == "suggest_renames":
            result = suggest_renames(source=params["source"])
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, ValueError, TypeError, SyntaxError) as err:
        return {"ok": False, "error": str(err)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="AST PEP 8 Naming Linter CLI")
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
