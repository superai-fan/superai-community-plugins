"""Pure-Python AST dunder-method contract auditor (superai-py-magic-dunder)."""

from __future__ import annotations

import argparse
import ast
import json
import sys
from typing import Any

PLUGIN_ID = "superai-py-magic-dunder"

_EXPECTED_ARITY: dict[str, int] = {
    "__repr__": 1,
    "__str__": 1,
    "__len__": 1,
    "__iter__": 1,
    "__hash__": 1,
    "__bool__": 1,
    "__enter__": 1,
    "__aenter__": 1,
    "__exit__": 4,
    "__aexit__": 4,
    "__eq__": 2,
    "__ne__": 2,
    "__lt__": 2,
    "__le__": 2,
    "__gt__": 2,
    "__ge__": 2,
    "__contains__": 2,
}
_ORDER_METHODS = frozenset({"__lt__", "__le__", "__gt__", "__ge__"})
_SEVERITY_WEIGHTS = {"high": 16, "medium": 10, "low": 4}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_dunder_contracts",
        "description": "Audit classes in Python source for DM001-DM007 dunder contract issues.",
        "inputSchema": {
            "type": "object",
            "properties": {"source": {"type": "string"}},
            "required": ["source"],
        },
    },
    {
        "name": "audit_dunder_batch",
        "description": "Scan multiple {path, source} Python files and rank dunder contract scores.",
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
        "name": "extract_dunder_inventory",
        "description": "Extract every dunder method per class with argument count and protocol tags.",
        "inputSchema": {
            "type": "object",
            "properties": {"source": {"type": "string"}},
            "required": ["source"],
        },
    },
    {
        "name": "check_protocol_pairs",
        "description": "Check paired dunder protocols (__eq__/__hash__, context managers, ordering).",
        "inputSchema": {
            "type": "object",
            "properties": {"source": {"type": "string"}},
            "required": ["source"],
        },
    },
    {
        "name": "suggest_dunder_stubs",
        "description": "Emit stub snippets for missing companion dunder methods.",
        "inputSchema": {
            "type": "object",
            "properties": {"source": {"type": "string"}},
            "required": ["source"],
        },
    },
]


def _is_dunder(name: str) -> bool:
    return name.startswith("__") and name.endswith("__") and len(name) > 4


def _deco_names(cls_node: ast.ClassDef) -> set[str]:
    names: set[str] = set()
    for dec in cls_node.decorator_list:
        if isinstance(dec, ast.Name):
            names.add(dec.id)
        elif isinstance(dec, ast.Attribute):
            names.add(dec.attr)
    return names


def _collect_classes(source: str) -> list[dict[str, Any]]:
    if not isinstance(source, str):
        raise ValueError("source must be a string")
    tree = ast.parse(source)
    classes: list[dict[str, Any]] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.ClassDef):
            continue
        methods: dict[str, dict[str, Any]] = {}
        assigned_dunders: set[str] = set()
        for item in node.body:
            if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and _is_dunder(item.name):
                arity = len(item.args.posonlyargs) + len(item.args.args)
                methods[item.name] = {
                    "name": item.name,
                    "line": item.lineno,
                    "arity": arity,
                    "has_vararg": item.args.vararg is not None,
                    "is_async": isinstance(item, ast.AsyncFunctionDef),
                }
            elif isinstance(item, ast.Assign):
                for t in item.targets:
                    if isinstance(t, ast.Name) and _is_dunder(t.id):
                        assigned_dunders.add(t.id)
        classes.append({
            "name": node.name,
            "line": node.lineno,
            "decorators": _deco_names(node),
            "methods": methods,
            "assigned_dunders": assigned_dunders,
        })
    classes.sort(key=lambda c: (c["line"], c["name"]))
    return classes


def _make_finding(rule: str, severity: str, lineno: int, symbol: str, message: str, stub: str = "") -> dict[str, Any]:
    return {"rule": rule, "severity": severity, "line": lineno, "symbol": symbol, "message": message, "stub": stub}


def audit_dunder_contracts(source: str) -> dict[str, Any]:
    classes = _collect_classes(source)
    findings: list[dict[str, Any]] = []
    for cls in classes:
        cname = cls["name"]
        m = cls["methods"]
        decos = cls["decorators"]
        assigned = cls["assigned_dunders"]

        if "__eq__" in m and "__hash__" not in m and "__hash__" not in assigned:
            findings.append(_make_finding(
                "DM001", "medium", m["__eq__"]["line"], f"{cname}.__eq__",
                f"Class '{cname}' defines __eq__ without explicit __hash__ (becomes unhashable).",
                "def __hash__(self) -> int: return hash((...))  # or __hash__ = None",
            ))
        if ("__enter__" in m) != ("__exit__" in m):
            missing = "__exit__" if "__enter__" in m else "__enter__"
            findings.append(_make_finding(
                "DM002", "high", cls["line"], cname,
                f"Class '{cname}' defines incomplete sync context manager (missing {missing}).",
                "def __exit__(self, exc_type, exc_val, exc_tb): return False" if missing == "__exit__" else "def __enter__(self): return self",
            ))
        if ("__aenter__" in m) != ("__aexit__" in m):
            missing = "__aexit__" if "__aenter__" in m else "__aenter__"
            findings.append(_make_finding(
                "DM002", "high", cls["line"], cname,
                f"Class '{cname}' defines incomplete async context manager (missing {missing}).",
                "async def __aexit__(self, exc_type, exc_val, exc_tb): return False" if missing == "__aexit__" else "async def __aenter__(self): return self",
            ))
        if "__str__" in m and "__repr__" not in m:
            findings.append(_make_finding(
                "DM004", "low", m["__str__"]["line"], f"{cname}.__str__",
                f"Class '{cname}' defines __str__ without __repr__.",
                f"def __repr__(self) -> str: return f'{cname}()'",
            ))
        present_order = set(m.keys()) & _ORDER_METHODS
        if present_order and "total_ordering" not in decos and len(present_order) < 4:
            findings.append(_make_finding(
                "DM005", "low", cls["line"], cname,
                f"Class '{cname}' defines partial ordering {sorted(present_order)} without @total_ordering.",
                "@functools.total_ordering",
            ))
        if "__del__" in m:
            findings.append(_make_finding(
                "DM007", "medium", m["__del__"]["line"], f"{cname}.__del__",
                f"Class '{cname}' defines fragile __del__ finalizer.",
                "Prefer a context manager (__enter__/__exit__) or close() method.",
            ))
        for mname, info in m.items():
            expected = _EXPECTED_ARITY.get(mname)
            if expected is not None and not info["has_vararg"] and info["arity"] != expected:
                rule = "DM003" if mname in {"__exit__", "__aexit__"} else "DM006"
                sev = "high" if rule == "DM003" else "medium"
                findings.append(_make_finding(
                    rule, sev, info["line"], f"{cname}.{mname}",
                    f"{cname}.{mname} has {info['arity']} positional params (expected {expected}).",
                ))

    findings.sort(key=lambda f: (f["line"], f["rule"], f["symbol"]))
    penalty = sum(_SEVERITY_WEIGHTS.get(f["severity"], 4) for f in findings)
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


def extract_dunder_inventory(source: str) -> dict[str, Any]:
    classes = _collect_classes(source)
    rows = [
        {
            "class_name": c["name"],
            "line": c["line"],
            "dunders": sorted(c["methods"].keys()),
            "details": list(sorted(c["methods"].values(), key=lambda d: d["line"])),
        }
        for c in classes
    ]
    return {"class_count": len(rows), "classes": rows}


def check_protocol_pairs(source: str) -> dict[str, Any]:
    rep = audit_dunder_contracts(source)
    hits = [f for f in rep["findings"] if f["rule"] in {"DM001", "DM002", "DM005"}]
    return {"issue_count": len(hits), "findings": hits}


def suggest_dunder_stubs(source: str) -> dict[str, Any]:
    rep = audit_dunder_contracts(source)
    stubs = [
        {"line": f["line"], "rule": f["rule"], "symbol": f["symbol"], "stub": f["stub"]}
        for f in rep["findings"]
        if f["stub"]
    ]
    return {"stub_count": len(stubs), "stubs": stubs}


def audit_dunder_batch(files: list[dict[str, Any]]) -> dict[str, Any]:
    if not isinstance(files, list) or not files:
        raise ValueError("files must be a non-empty list")
    rows: list[dict[str, Any]] = []
    for entry in files:
        path = str(entry.get("path", "<unknown>"))
        rep = audit_dunder_contracts(entry.get("source", ""))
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
        if name == "audit_dunder_contracts":
            result = audit_dunder_contracts(source=params["source"])
        elif name == "audit_dunder_batch":
            result = audit_dunder_batch(files=params["files"])
        elif name == "extract_dunder_inventory":
            result = extract_dunder_inventory(source=params["source"])
        elif name == "check_protocol_pairs":
            result = check_protocol_pairs(source=params["source"])
        elif name == "suggest_dunder_stubs":
            result = suggest_dunder_stubs(source=params["source"])
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, ValueError, TypeError, SyntaxError) as err:
        return {"ok": False, "error": str(err)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Python Dunder Contract Auditor CLI")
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
