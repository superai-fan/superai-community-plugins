"""Pure-Python AST mypy/pyright strict-typing readiness checker (superai-py-typing-strict)."""

from __future__ import annotations

import argparse
import ast
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-py-typing-strict"

_SEVERITY_WEIGHTS = {"high": 15, "medium": 9, "low": 4}
_BARE_GENERICS = frozenset({
    "list", "dict", "set", "tuple", "frozenset",
    "List", "Dict", "Set", "Tuple", "FrozenSet",
    "Sequence", "Mapping", "Iterable", "Callable",
})
_LEGACY_TYPING = {
    "List": "list",
    "Dict": "dict",
    "Set": "set",
    "Tuple": "tuple",
    "FrozenSet": "frozenset",
    "Type": "type",
}
_TYPE_IGNORE_RE = re.compile(r"#\s*type:\s*ignore(\[[^\]]+\])?", re.IGNORECASE)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_strict_readiness",
        "description": "Audit Python source for TS001-TS006 strict-typing readiness issues.",
        "inputSchema": {
            "type": "object",
            "properties": {"source": {"type": "string"}},
            "required": ["source"],
        },
    },
    {
        "name": "audit_readiness_batch",
        "description": "Scan multiple {path, source} Python files and rank strict readiness scores.",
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
        "name": "audit_type_ignores",
        "description": "Inventory # type: ignore comments and flag unscoped suppressions.",
        "inputSchema": {
            "type": "object",
            "properties": {"source": {"type": "string"}},
            "required": ["source"],
        },
    },
    {
        "name": "score_annotation_coverage",
        "description": "Compute parameter and return annotation coverage ratios per function.",
        "inputSchema": {
            "type": "object",
            "properties": {"source": {"type": "string"}},
            "required": ["source"],
        },
    },
    {
        "name": "plan_strict_waves",
        "description": "Group multiple files into Wave 1/2/3 strict-mode rollout batches.",
        "inputSchema": {
            "type": "object",
            "properties": {"files": {"type": "array", "items": {"type": "object"}}},
            "required": ["files"],
        },
    },
]


def _make_finding(rule: str, severity: str, lineno: int, symbol: str, message: str) -> dict[str, Any]:
    return {"rule": rule, "severity": severity, "line": lineno, "symbol": symbol, "message": message}


def _check_annotation(ann: ast.expr, lineno: int, symbol: str, findings: list[dict[str, Any]]) -> None:
    for node in ast.walk(ann):
        if isinstance(node, ast.Subscript):
            # Walk only type arguments inside subscript, not the outer base name as a bare generic.
            if isinstance(node.value, ast.Name) and node.value.id in _LEGACY_TYPING:
                repl = _LEGACY_TYPING[node.value.id]
                findings.append(_make_finding(
                    "TS006", "low", lineno, symbol,
                    f"Legacy typing.{node.value.id}[...] can use PEP 585 {repl}[...].",
                ))
            continue
        if isinstance(node, ast.Name):
            if node.id == "Any":
                findings.append(_make_finding(
                    "TS003", "medium", lineno, symbol,
                    f"Explicit 'Any' annotation on '{symbol}' weakens strict checks.",
                ))
            elif node.id == "Optional":
                findings.append(_make_finding(
                    "TS006", "low", lineno, symbol,
                    f"Legacy Optional[...] on '{symbol}' can use PEP 604 'T | None'.",
                ))
    # Check outer annotation node directly for bare generic usage.
    if isinstance(ann, ast.Name) and ann.id in _BARE_GENERICS:
        findings.append(_make_finding(
            "TS002", "medium", lineno, symbol,
            f"Bare generic '{ann.id}' on '{symbol}' lacks type parameters.",
        ))


def _allows_none(ann: ast.expr) -> bool:
    txt = ast.unparse(ann)
    return "None" in txt or "Optional" in txt or "Any" in txt


def audit_type_ignores(source: str) -> dict[str, Any]:
    if not isinstance(source, str):
        raise ValueError("source must be a string")
    items: list[dict[str, Any]] = []
    for idx, line in enumerate(source.splitlines(), start=1):
        match = _TYPE_IGNORE_RE.search(line)
        if match:
            code = match.group(1) or ""
            items.append({
                "line": idx,
                "code": code,
                "scoped": bool(code),
                "text": line.strip(),
            })
    return {
        "total": len(items),
        "unscoped_count": sum(1 for item in items if not item["scoped"]),
        "items": items,
    }


def score_annotation_coverage(source: str) -> dict[str, Any]:
    if not isinstance(source, str):
        raise ValueError("source must be a string")
    tree = ast.parse(source)
    rows: list[dict[str, Any]] = []
    total_params = 0
    typed_params = 0
    total_fns = 0
    typed_returns = 0
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        total_fns += 1
        params = [
            a for a in node.args.posonlyargs + node.args.args + node.args.kwonlyargs
            if a.arg not in {"self", "cls"}
        ]
        p_typed = sum(1 for p in params if p.annotation is not None)
        has_ret = node.returns is not None
        total_params += len(params)
        typed_params += p_typed
        if has_ret:
            typed_returns += 1
        denom = len(params) + 1
        cov = round((p_typed + (1 if has_ret else 0)) / denom, 2)
        rows.append({
            "function": node.name,
            "line": node.lineno,
            "params_total": len(params),
            "params_typed": p_typed,
            "return_typed": has_ret,
            "coverage": cov,
        })
    rows.sort(key=lambda r: (r["coverage"], r["line"]))
    overall = round(
        (typed_params + typed_returns) / (total_params + total_fns), 2
    ) if (total_params + total_fns) else 1.0
    return {
        "function_count": total_fns,
        "overall_coverage": overall,
        "param_coverage": round(typed_params / total_params, 2) if total_params else 1.0,
        "return_coverage": round(typed_returns / total_fns, 2) if total_fns else 1.0,
        "functions": rows,
    }


def audit_strict_readiness(source: str) -> dict[str, Any]:
    if not isinstance(source, str):
        raise ValueError("source must be a string")
    tree = ast.parse(source)
    findings: list[dict[str, Any]] = []
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        pos_all = list(node.args.posonlyargs) + list(node.args.args)
        def_offset = len(pos_all) - len(node.args.defaults)
        for idx, param in enumerate(pos_all):
            if param.arg in {"self", "cls"}:
                continue
            default_node = node.args.defaults[idx - def_offset] if idx >= def_offset else None
            if param.annotation is None:
                findings.append(_make_finding(
                    "TS001", "high", node.lineno, f"{node.name}.{param.arg}",
                    f"Parameter '{param.arg}' in '{node.name}' lacks a type annotation.",
                ))
            else:
                _check_annotation(param.annotation, node.lineno, f"{node.name}.{param.arg}", findings)
                if isinstance(default_node, ast.Constant) and default_node.value is None and not _allows_none(param.annotation):
                    findings.append(_make_finding(
                        "TS005", "high", node.lineno, f"{node.name}.{param.arg}",
                        f"Parameter '{param.arg}' defaults to None without Optional/| None annotation.",
                    ))
        for idx, param in enumerate(node.args.kwonlyargs):
            default_node = node.args.kw_defaults[idx]
            if param.annotation is None:
                findings.append(_make_finding(
                    "TS001", "high", node.lineno, f"{node.name}.{param.arg}",
                    f"Keyword-only parameter '{param.arg}' in '{node.name}' lacks a type annotation.",
                ))
            else:
                _check_annotation(param.annotation, node.lineno, f"{node.name}.{param.arg}", findings)
                if isinstance(default_node, ast.Constant) and default_node.value is None and not _allows_none(param.annotation):
                    findings.append(_make_finding(
                        "TS005", "high", node.lineno, f"{node.name}.{param.arg}",
                        f"Parameter '{param.arg}' defaults to None without Optional/| None annotation.",
                    ))
        if node.returns is None:
            findings.append(_make_finding(
                "TS001", "high", node.lineno, node.name,
                f"Function '{node.name}' lacks a return type annotation.",
            ))
        else:
            _check_annotation(node.returns, node.lineno, f"{node.name}->return", findings)

    ignores = audit_type_ignores(source)
    for item in ignores["items"]:
        if not item["scoped"]:
            findings.append(_make_finding(
                "TS004", "medium", item["line"], "type: ignore",
                "Unscoped '# type: ignore' comment omits a specific error code.",
            ))
    findings.sort(key=lambda f: (f["line"], f["rule"], f["symbol"]))
    penalty = sum(_SEVERITY_WEIGHTS.get(f["severity"], 4) for f in findings)
    score = max(0, 100 - penalty)
    by_rule: dict[str, int] = {}
    for f in findings:
        by_rule[f["rule"]] = by_rule.get(f["rule"], 0) + 1
    return {
        "score": score,
        "strict_ready": score >= 95 and by_rule.get("TS001", 0) == 0,
        "finding_count": len(findings),
        "by_rule": by_rule,
        "findings": findings,
    }


def audit_readiness_batch(files: list[dict[str, Any]]) -> dict[str, Any]:
    if not isinstance(files, list) or not files:
        raise ValueError("files must be a non-empty list")
    rows: list[dict[str, Any]] = []
    for entry in files:
        path = str(entry.get("path", "<unknown>"))
        rep = audit_strict_readiness(entry.get("source", ""))
        rows.append({
            "path": path,
            "score": rep["score"],
            "strict_ready": rep["strict_ready"],
            "finding_count": rep["finding_count"],
        })
    rows.sort(key=lambda r: (r["score"], -r["finding_count"], r["path"]))
    return {
        "file_count": len(rows),
        "average_score": round(sum(r["score"] for r in rows) / len(rows), 2),
        "ranked_files": rows,
    }


def plan_strict_waves(files: list[dict[str, Any]]) -> dict[str, Any]:
    batch = audit_readiness_batch(files)
    waves: dict[str, list[str]] = {"wave_1_ready": [], "wave_2_quick_fixes": [], "wave_3_refactor": []}
    for row in batch["ranked_files"]:
        if row["strict_ready"] or row["score"] >= 85:
            waves["wave_1_ready"].append(row["path"])
        elif row["score"] >= 55:
            waves["wave_2_quick_fixes"].append(row["path"])
        else:
            waves["wave_3_refactor"].append(row["path"])
    return {"file_count": batch["file_count"], "waves": waves}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    params = args or {}
    try:
        if name == "audit_strict_readiness":
            result = audit_strict_readiness(source=params["source"])
        elif name == "audit_readiness_batch":
            result = audit_readiness_batch(files=params["files"])
        elif name == "audit_type_ignores":
            result = audit_type_ignores(source=params["source"])
        elif name == "score_annotation_coverage":
            result = score_annotation_coverage(source=params["source"])
        elif name == "plan_strict_waves":
            result = plan_strict_waves(files=params["files"])
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, ValueError, TypeError, SyntaxError) as err:
        return {"ok": False, "error": str(err)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Python Strict Typing Readiness CLI")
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
