"""Pure-Python AST ABC/@abstractmethod/@override checker (superai-py-abc-protocol)."""

from __future__ import annotations

import argparse
import ast
import json
import sys
from typing import Any

PLUGIN_ID = "superai-py-abc-protocol"

_ABC_BASES = frozenset({"ABC", "ABCMeta"})
_SEVERITY_WEIGHTS = {"high": 18, "medium": 10, "low": 5}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_abc_hierarchy",
        "description": "Audit Python class hierarchies for AB001-AB006 ABC and Liskov issues.",
        "inputSchema": {
            "type": "object",
            "properties": {"source": {"type": "string"}},
            "required": ["source"],
        },
    },
    {
        "name": "extract_class_hierarchy",
        "description": "Extract base classes, abstract methods, overrides, and methods per class.",
        "inputSchema": {
            "type": "object",
            "properties": {"source": {"type": "string"}},
            "required": ["source"],
        },
    },
    {
        "name": "check_subclass_completeness",
        "description": "Check concrete subclasses for unimplemented inherited @abstractmethod members.",
        "inputSchema": {
            "type": "object",
            "properties": {"source": {"type": "string"}},
            "required": ["source"],
        },
    },
    {
        "name": "check_liskov_overrides",
        "description": "Validate override signatures against base methods for LSP compatibility.",
        "inputSchema": {
            "type": "object",
            "properties": {"source": {"type": "string"}},
            "required": ["source"],
        },
    },
    {
        "name": "audit_abc_batch",
        "description": "Scan multiple {path, source} Python files and rank hierarchy compliance.",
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


def _deco_names(node: ast.FunctionDef | ast.AsyncFunctionDef) -> set[str]:
    names: set[str] = set()
    for dec in node.decorator_list:
        if isinstance(dec, ast.Name):
            names.add(dec.id)
        elif isinstance(dec, ast.Attribute):
            names.add(dec.attr)
    return names


def _sig_info(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> dict[str, Any]:
    pos_all = [a.arg for a in fn.args.posonlyargs + fn.args.args if a.arg not in {"self", "cls"}]
    kw_only = [a.arg for a in fn.args.kwonlyargs]
    def_offset = len(fn.args.posonlyargs) + len(fn.args.args) - len(fn.args.defaults)
    raw_pos = fn.args.posonlyargs + fn.args.args
    req_params: set[str] = set()
    for idx, arg in enumerate(raw_pos):
        if arg.arg in {"self", "cls"}:
            continue
        if idx < def_offset:
            req_params.add(arg.arg)
    for idx, arg in enumerate(fn.args.kwonlyargs):
        if fn.args.kw_defaults[idx] is None:
            req_params.add(arg.arg)
    return {
        "line": fn.lineno,
        "is_async": isinstance(fn, ast.AsyncFunctionDef),
        "all_params": set(pos_all) | set(kw_only),
        "required_params": req_params,
        "has_vararg": fn.args.vararg is not None,
        "has_kwarg": fn.args.kwarg is not None,
    }


def _parse_classes(source: str) -> dict[str, dict[str, Any]]:
    if not isinstance(source, str):
        raise ValueError("source must be a string")
    tree = ast.parse(source)
    classes: dict[str, dict[str, Any]] = {}
    for node in tree.body:
        if not isinstance(node, ast.ClassDef):
            continue
        bases = []
        for base in node.bases:
            if isinstance(base, ast.Name):
                bases.append(base.id)
            elif isinstance(base, ast.Attribute):
                bases.append(base.attr)
        has_abc_meta = any(
            kw.arg == "metaclass" and isinstance(kw.value, ast.Name) and kw.value.id in _ABC_BASES
            for kw in node.keywords
        )
        methods: dict[str, dict[str, Any]] = {}
        abstract_methods: set[str] = set()
        override_methods: set[str] = set()
        for item in node.body:
            if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                decos = _deco_names(item)
                methods[item.name] = _sig_info(item)
                if "abstractmethod" in decos:
                    abstract_methods.add(item.name)
                if "override" in decos:
                    override_methods.add(item.name)
        is_direct_abc = any(b in _ABC_BASES for b in bases) or has_abc_meta
        classes[node.name] = {
            "name": node.name,
            "line": node.lineno,
            "bases": bases,
            "is_direct_abc": is_direct_abc,
            "methods": methods,
            "abstract_methods": abstract_methods,
            "override_methods": override_methods,
        }
    return classes


def _resolve_inherited_methods(
    cls_name: str,
    classes: dict[str, dict[str, Any]],
) -> tuple[dict[str, tuple[str, dict[str, Any]]], set[str]]:
    base_methods: dict[str, tuple[str, dict[str, Any]]] = {}
    inherited_abstract: set[str] = set()
    visited: set[str] = set()

    def walk(name: str) -> None:
        info = classes.get(name)
        if not info:
            return
        for bname in info["bases"]:
            if bname in visited:
                continue
            visited.add(bname)
            walk(bname)
            binfo = classes.get(bname)
            if not binfo:
                continue
            for mname, msig in binfo["methods"].items():
                base_methods.setdefault(mname, (bname, msig))
            inherited_abstract.update(binfo["abstract_methods"])

    walk(cls_name)
    return base_methods, inherited_abstract


def extract_class_hierarchy(source: str) -> dict[str, Any]:
    classes = _parse_classes(source)
    rows = [
        {
            "name": c["name"],
            "line": c["line"],
            "bases": c["bases"],
            "is_abc": c["is_direct_abc"],
            "abstract_methods": sorted(c["abstract_methods"]),
            "overrides": sorted(c["override_methods"]),
            "methods": sorted(c["methods"].keys()),
        }
        for c in sorted(classes.values(), key=lambda x: x["line"])
    ]
    return {"class_count": len(rows), "classes": rows}


def audit_abc_hierarchy(source: str) -> dict[str, Any]:
    classes = _parse_classes(source)
    findings: list[dict[str, Any]] = []
    for cname, info in sorted(classes.items(), key=lambda kv: kv[1]["line"]):
        if info["abstract_methods"] and not info["is_direct_abc"]:
            findings.append({
                "rule": "AB002",
                "severity": "medium",
                "line": info["line"],
                "symbol": cname,
                "message": f"Class '{cname}' declares @abstractmethod without inheriting ABC/ABCMeta.",
            })
        base_methods, inherited_abstract = _resolve_inherited_methods(cname, classes)
        is_concrete = not info["abstract_methods"] and not info["is_direct_abc"]
        if is_concrete and inherited_abstract:
            missing = sorted(m for m in inherited_abstract if m not in info["methods"])
            for mname in missing:
                findings.append({
                    "rule": "AB001",
                    "severity": "high",
                    "line": info["line"],
                    "symbol": f"{cname}.{mname}",
                    "message": f"Concrete subclass '{cname}' does not implement abstract method '{mname}'.",
                })
        for mname in sorted(info["override_methods"]):
            if mname not in base_methods:
                findings.append({
                    "rule": "AB005",
                    "severity": "medium",
                    "line": info["methods"][mname]["line"],
                    "symbol": f"{cname}.{mname}",
                    "message": f"'{cname}.{mname}' is marked @override but matches no base method.",
                })
        for mname, msig in sorted(info["methods"].items()):
            if mname == "__init__" or mname not in base_methods:
                continue
            bname, bsig = base_methods[mname]
            if msig["is_async"] != bsig["is_async"]:
                findings.append({
                    "rule": "AB004",
                    "severity": "high",
                    "line": msig["line"],
                    "symbol": f"{cname}.{mname}",
                    "message": f"Async/sync mismatch overriding '{bname}.{mname}'.",
                })
            new_req = sorted(msig["required_params"] - bsig["all_params"])
            if new_req and not bsig["has_vararg"]:
                findings.append({
                    "rule": "AB003",
                    "severity": "high",
                    "line": msig["line"],
                    "symbol": f"{cname}.{mname}",
                    "message": f"Override '{cname}.{mname}' adds required parameter(s) {new_req} absent in '{bname}.{mname}'.",
                })
            dropped = sorted(bsig["all_params"] - msig["all_params"])
            if dropped and not msig["has_kwarg"] and not msig["has_vararg"]:
                findings.append({
                    "rule": "AB006",
                    "severity": "medium",
                    "line": msig["line"],
                    "symbol": f"{cname}.{mname}",
                    "message": f"Override '{cname}.{mname}' drops base parameter(s) {dropped} from '{bname}.{mname}'.",
                })

    findings.sort(key=lambda f: (f["line"], f["rule"], f["symbol"]))
    penalty = sum(_SEVERITY_WEIGHTS.get(f["severity"], 5) for f in findings)
    score = max(0, 100 - penalty)
    by_rule: dict[str, int] = {}
    for f in findings:
        by_rule[f["rule"]] = by_rule.get(f["rule"], 0) + 1
    return {
        "score": score,
        "class_count": len(classes),
        "finding_count": len(findings),
        "by_rule": by_rule,
        "findings": findings,
    }


def check_subclass_completeness(source: str) -> dict[str, Any]:
    rep = audit_abc_hierarchy(source)
    hits = [f for f in rep["findings"] if f["rule"] in {"AB001", "AB002"}]
    return {"issue_count": len(hits), "findings": hits}


def check_liskov_overrides(source: str) -> dict[str, Any]:
    rep = audit_abc_hierarchy(source)
    hits = [f for f in rep["findings"] if f["rule"] in {"AB003", "AB004", "AB005", "AB006"}]
    return {"issue_count": len(hits), "findings": hits}


def audit_abc_batch(files: list[dict[str, Any]]) -> dict[str, Any]:
    if not isinstance(files, list) or not files:
        raise ValueError("files must be a non-empty list")
    rows: list[dict[str, Any]] = []
    for entry in files:
        path = str(entry.get("path", "<unknown>"))
        rep = audit_abc_hierarchy(entry.get("source", ""))
        rows.append({"path": path, "score": rep["score"], "finding_count": rep["finding_count"], "by_rule": rep["by_rule"]})
    rows.sort(key=lambda r: (r["score"], -r["finding_count"], r["path"]))
    return {
        "file_count": len(rows),
        "average_score": round(sum(r["score"] for r in rows) / len(rows), 2),
        "ranked_files": rows,
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    params = args or {}
    try:
        if name == "audit_abc_hierarchy":
            result = audit_abc_hierarchy(source=params["source"])
        elif name == "extract_class_hierarchy":
            result = extract_class_hierarchy(source=params["source"])
        elif name == "check_subclass_completeness":
            result = check_subclass_completeness(source=params["source"])
        elif name == "check_liskov_overrides":
            result = check_liskov_overrides(source=params["source"])
        elif name == "audit_abc_batch":
            result = audit_abc_batch(files=params["files"])
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, ValueError, TypeError, SyntaxError) as err:
        return {"ok": False, "error": str(err)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Python ABC & Override Auditor CLI")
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
