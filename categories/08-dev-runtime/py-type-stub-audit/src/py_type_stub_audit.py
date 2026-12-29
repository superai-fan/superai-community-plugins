"""Pure-stdlib Python AST type-annotation coverage auditor and .pyi stub generator."""

from __future__ import annotations

import argparse
import ast
import json
import sys
from typing import Any

PLUGIN_ID = "superai-py-type-stub-audit"

_LEGACY_GENERICS = {"List", "Dict", "Set", "Tuple", "FrozenSet", "Optional", "Union", "Type"}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_annotations",
        "description": "Audit parameter, return, variable type annotations, and docstrings for a Python source.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string", "description": "Python source code text."},
                "filename": {"type": "string"},
                "include_private": {"type": "boolean"},
            },
            "required": ["source"],
        },
    },
    {
        "name": "find_any_leaks",
        "description": "Find bare Any annotations and legacy typing generic aliases in Python source.",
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
        "name": "check_quality_gate",
        "description": "Enforce annotation, docstring, and Any-count gates across one or more Python files.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {"type": "object", "description": "Mapping of filename to Python source text."},
                "min_param_pct": {"type": "number"},
                "min_return_pct": {"type": "number"},
                "min_docstring_pct": {"type": "number"},
                "max_any_count": {"type": "integer"},
            },
            "required": ["files"],
        },
    },
    {
        "name": "generate_stub",
        "description": "Generate a .pyi stub skeleton for public functions, classes, and annotated module variables.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "include_private": {"type": "boolean"},
            },
            "required": ["source"],
        },
    },
    {
        "name": "audit_files",
        "description": "Batch-audit multiple Python source files with aggregate coverage and lowest-scored ranking.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {"type": "object"},
                "include_private": {"type": "boolean"},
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


def _is_public_name(name: str) -> bool:
    if name.startswith("__") and name.endswith("__"):
        return name == "__init__"
    return not name.startswith("_")


def _safe_unparse(node: ast.AST | None) -> str:
    if node is None:
        return ""
    return ast.unparse(node)


def _annotation_contains_any(node: ast.AST | None) -> bool:
    if node is None:
        return False
    for sub in ast.walk(node):
        if isinstance(sub, ast.Name) and sub.id == "Any":
            return True
        if isinstance(sub, ast.Attribute) and sub.attr == "Any":
            return True
    return False


def _iter_params(fn: ast.FunctionDef | ast.AsyncFunctionDef, is_method: bool) -> list[ast.arg]:
    all_args = list(fn.args.posonlyargs) + list(fn.args.args) + list(fn.args.kwonlyargs)
    if fn.args.vararg is not None:
        all_args.append(fn.args.vararg)
    if fn.args.kwarg is not None:
        all_args.append(fn.args.kwarg)
    if is_method and all_args and all_args[0].arg in ("self", "cls"):
        return all_args[1:]
    return all_args


def _pct(done: int, total: int) -> float:
    return round((done / total) * 100.0, 2) if total > 0 else 100.0


def audit_annotations(
    source: str,
    filename: str = "<string>",
    include_private: bool = False,
) -> dict[str, Any]:
    """Compute annotation and docstring coverage metrics for a single Python source."""
    tree = _parse(source, filename)
    module_doc = bool(ast.get_docstring(tree))

    param_total = 0
    param_typed = 0
    ret_total = 0
    ret_typed = 0
    var_total = 0
    var_typed = 0
    doc_total = 0
    doc_present = 0
    any_count = 0
    untyped_public: list[dict[str, Any]] = []
    missing_docs: list[dict[str, Any]] = []

    def inspect_func(fn: ast.FunctionDef | ast.AsyncFunctionDef, qualname: str, is_method: bool) -> None:
        nonlocal param_total, param_typed, ret_total, ret_typed, doc_total, doc_present, any_count
        public = _is_public_name(fn.name)
        if not include_private and not public:
            return
        params = _iter_params(fn, is_method)
        missing_params: list[str] = []
        for p in params:
            param_total += 1
            if p.annotation is not None:
                param_typed += 1
                if _annotation_contains_any(p.annotation):
                    any_count += 1
            else:
                missing_params.append(p.arg)
        ret_total += 1
        missing_ret = fn.returns is None
        if not missing_ret:
            ret_typed += 1
            if _annotation_contains_any(fn.returns):
                any_count += 1
        if public and (missing_params or missing_ret):
            untyped_public.append({
                "kind": "method" if is_method else "function",
                "name": qualname,
                "lineno": fn.lineno,
                "missing_params": missing_params,
                "missing_return": missing_ret,
            })
        doc_total += 1
        if ast.get_docstring(fn):
            doc_present += 1
        elif public and fn.name != "__init__":
            missing_docs.append({"kind": "method" if is_method else "function", "name": qualname, "lineno": fn.lineno})

    for stmt in tree.body:
        if isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
            if include_private or _is_public_name(stmt.target.id):
                var_total += 1
                var_typed += 1
                if _annotation_contains_any(stmt.annotation):
                    any_count += 1
        elif isinstance(stmt, ast.Assign):
            for tgt in stmt.targets:
                if isinstance(tgt, ast.Name) and tgt.id != "__all__" and (include_private or _is_public_name(tgt.id)):
                    var_total += 1
        elif isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
            inspect_func(stmt, stmt.name, False)
        elif isinstance(stmt, ast.ClassDef):
            if not include_private and not _is_public_name(stmt.name):
                continue
            doc_total += 1
            if ast.get_docstring(stmt):
                doc_present += 1
            else:
                missing_docs.append({"kind": "class", "name": stmt.name, "lineno": stmt.lineno})
            for item in stmt.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    inspect_func(item, f"{stmt.name}.{item.name}", True)
                elif isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name):
                    var_total += 1
                    var_typed += 1
                    if _annotation_contains_any(item.annotation):
                        any_count += 1

    param_pct = _pct(param_typed, param_total)
    ret_pct = _pct(ret_typed, ret_total)
    var_pct = _pct(var_typed, var_total)
    doc_pct = _pct(doc_present, doc_total)
    overall_done = param_typed + ret_typed
    overall_total = param_total + ret_total
    overall_pct = _pct(overall_done, overall_total)

    return {
        "filename": filename,
        "module_docstring": module_doc,
        "coverage": {
            "param_typed": param_typed,
            "param_total": param_total,
            "param_pct": param_pct,
            "return_typed": ret_typed,
            "return_total": ret_total,
            "return_pct": ret_pct,
            "variable_typed": var_typed,
            "variable_total": var_total,
            "variable_pct": var_pct,
            "docstring_present": doc_present,
            "docstring_total": doc_total,
            "docstring_pct": doc_pct,
            "overall_pct": overall_pct,
        },
        "any_count": any_count,
        "untyped_public_count": len(untyped_public),
        "untyped_public": untyped_public,
        "missing_docstrings": missing_docs,
    }


def find_any_leaks(source: str, filename: str = "<string>") -> dict[str, Any]:
    """Locate bare Any annotations and legacy typing generic aliases."""
    tree = _parse(source, filename)
    any_hits: list[dict[str, Any]] = []
    legacy_hits: list[dict[str, Any]] = []

    def scan_annotation(node: ast.AST | None, ctx: str, lineno: int) -> None:
        if node is None:
            return
        for sub in ast.walk(node):
            if isinstance(sub, ast.Name) and sub.id == "Any":
                any_hits.append({"context": ctx, "lineno": lineno, "annotation": _safe_unparse(node)})
            elif isinstance(sub, ast.Attribute) and sub.attr == "Any":
                any_hits.append({"context": ctx, "lineno": lineno, "annotation": _safe_unparse(node)})
            elif isinstance(sub, ast.Name) and sub.id in _LEGACY_GENERICS:
                legacy_hits.append({"context": ctx, "lineno": lineno, "symbol": sub.id, "hint": "Prefer PEP 585/604 syntax"})

    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for arg in list(node.args.posonlyargs) + list(node.args.args) + list(node.args.kwonlyargs):
                scan_annotation(arg.annotation, f"{node.name}({arg.arg})", node.lineno)
            if node.args.vararg:
                scan_annotation(node.args.vararg.annotation, f"{node.name}(*{node.args.vararg.arg})", node.lineno)
            if node.args.kwarg:
                scan_annotation(node.args.kwarg.annotation, f"{node.name}(**{node.args.kwarg.arg})", node.lineno)
            scan_annotation(node.returns, f"{node.name}->return", node.lineno)
        elif isinstance(node, ast.AnnAssign):
            tgt = _safe_unparse(node.target)
            scan_annotation(node.annotation, f"var:{tgt}", node.lineno)

    return {
        "filename": filename,
        "any_leak_count": len(any_hits),
        "legacy_generic_count": len(legacy_hits),
        "any_leaks": any_hits,
        "legacy_generics": legacy_hits,
    }


def _normalize_files(files: Any) -> dict[str, str]:
    if not isinstance(files, dict) or not files:
        raise ValueError("files must be a non-empty mapping of filename to source")
    out: dict[str, str] = {}
    for k, v in files.items():
        if not isinstance(k, str) or not isinstance(v, str):
            raise ValueError("Each entry in files must map string filename to string source")
        out[k] = v
    return out


def audit_files(files: dict[str, str], include_private: bool = False) -> dict[str, Any]:
    """Batch-audit multiple Python source files and rank lowest coverage first."""
    mapping = _normalize_files(files)
    reports: list[dict[str, Any]] = []
    totals = {"param_typed": 0, "param_total": 0, "return_typed": 0, "return_total": 0, "doc_present": 0, "doc_total": 0, "any_count": 0}
    for fname, src in sorted(mapping.items()):
        rep = audit_annotations(src, filename=fname, include_private=include_private)
        cov = rep["coverage"]
        totals["param_typed"] += cov["param_typed"]
        totals["param_total"] += cov["param_total"]
        totals["return_typed"] += cov["return_typed"]
        totals["return_total"] += cov["return_total"]
        totals["doc_present"] += cov["docstring_present"]
        totals["doc_total"] += cov["docstring_total"]
        totals["any_count"] += rep["any_count"]
        reports.append({
            "filename": fname,
            "overall_pct": cov["overall_pct"],
            "param_pct": cov["param_pct"],
            "return_pct": cov["return_pct"],
            "docstring_pct": cov["docstring_pct"],
            "any_count": rep["any_count"],
            "untyped_public_count": rep["untyped_public_count"],
        })
    reports.sort(key=lambda r: (r["overall_pct"], -r["any_count"]))
    return {
        "file_count": len(reports),
        "aggregate": {
            "param_pct": _pct(totals["param_typed"], totals["param_total"]),
            "return_pct": _pct(totals["return_typed"], totals["return_total"]),
            "overall_pct": _pct(totals["param_typed"] + totals["return_typed"], totals["param_total"] + totals["return_total"]),
            "docstring_pct": _pct(totals["doc_present"], totals["doc_total"]),
            "any_count": totals["any_count"],
        },
        "files": reports,
    }


def check_quality_gate(
    files: dict[str, str],
    min_param_pct: float = 80.0,
    min_return_pct: float = 80.0,
    min_docstring_pct: float = 60.0,
    max_any_count: int = 10,
) -> dict[str, Any]:
    """Evaluate aggregate typing and docstring metrics against threshold gates."""
    batch = audit_files(files)
    agg = batch["aggregate"]
    failures: list[str] = []
    if agg["param_pct"] < min_param_pct:
        failures.append(f"param_pct {agg['param_pct']}% < {min_param_pct}%")
    if agg["return_pct"] < min_return_pct:
        failures.append(f"return_pct {agg['return_pct']}% < {min_return_pct}%")
    if agg["docstring_pct"] < min_docstring_pct:
        failures.append(f"docstring_pct {agg['docstring_pct']}% < {min_docstring_pct}%")
    if agg["any_count"] > max_any_count:
        failures.append(f"any_count {agg['any_count']} > {max_any_count}")
    return {
        "passed": len(failures) == 0,
        "thresholds": {
            "min_param_pct": min_param_pct,
            "min_return_pct": min_return_pct,
            "min_docstring_pct": min_docstring_pct,
            "max_any_count": max_any_count,
        },
        "aggregate": agg,
        "failures": failures,
    }


def _format_func_sig(fn: ast.FunctionDef | ast.AsyncFunctionDef, is_method: bool) -> str:
    prefix = "async def" if isinstance(fn, ast.AsyncFunctionDef) else "def"
    parts: list[str] = []
    args = fn.args
    positional = list(args.posonlyargs) + list(args.args)
    default_offset = len(positional) - len(args.defaults)
    for idx, arg in enumerate(positional):
        if is_method and idx == 0 and arg.arg in ("self", "cls"):
            parts.append(arg.arg)
            continue
        ann = _safe_unparse(arg.annotation) if arg.annotation else "Incomplete"
        default = " = ..." if idx >= default_offset else ""
        parts.append(f"{arg.arg}: {ann}{default}")
        if args.posonlyargs and idx == len(args.posonlyargs) - 1:
            parts.append("/")
    if args.vararg:
        ann = _safe_unparse(args.vararg.annotation) if args.vararg.annotation else "Incomplete"
        parts.append(f"*{args.vararg.arg}: {ann}")
    elif args.kwonlyargs:
        parts.append("*")
    for idx, arg in enumerate(args.kwonlyargs):
        ann = _safe_unparse(arg.annotation) if arg.annotation else "Incomplete"
        default = " = ..." if idx < len(args.kw_defaults) and args.kw_defaults[idx] is not None else ""
        parts.append(f"{arg.arg}: {ann}{default}")
    if args.kwarg:
        ann = _safe_unparse(args.kwarg.annotation) if args.kwarg.annotation else "Incomplete"
        parts.append(f"**{args.kwarg.arg}: {ann}")
    ret = _safe_unparse(fn.returns) if fn.returns else ("None" if fn.name == "__init__" else "Incomplete")
    return f"{prefix} {fn.name}({', '.join(parts)}) -> {ret}: ..."


def generate_stub(source: str, include_private: bool = False) -> dict[str, Any]:
    """Generate a .pyi stub skeleton for a Python source string."""
    tree = _parse(source)
    lines: list[str] = ["from _typeshed import Incomplete", ""]
    symbol_count = 0

    for stmt in tree.body:
        if isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
            if include_private or _is_public_name(stmt.target.id):
                lines.append(f"{stmt.target.id}: {_safe_unparse(stmt.annotation)}")
                symbol_count += 1
        elif isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if include_private or _is_public_name(stmt.name):
                lines.append(_format_func_sig(stmt, False))
                symbol_count += 1
        elif isinstance(stmt, ast.ClassDef):
            if not include_private and not _is_public_name(stmt.name):
                continue
            bases = ", ".join(_safe_unparse(b) for b in stmt.bases)
            header = f"class {stmt.name}({bases}):" if bases else f"class {stmt.name}:"
            lines.append(header)
            body_lines: list[str] = []
            for item in stmt.body:
                if isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name):
                    if include_private or _is_public_name(item.target.id):
                        body_lines.append(f"    {item.target.id}: {_safe_unparse(item.annotation)}")
                elif isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    if include_private or _is_public_name(item.name):
                        body_lines.append(f"    {_format_func_sig(item, True)}")
            if not body_lines:
                body_lines.append("    ...")
            lines.extend(body_lines)
            lines.append("")
            symbol_count += 1

    return {"symbol_count": symbol_count, "stub": "\n".join(lines).strip() + "\n"}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    payload = args if args is not None else {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "audit_annotations":
            result = audit_annotations(
                payload["source"],
                filename=str(payload.get("filename", "<string>")),
                include_private=bool(payload.get("include_private", False)),
            )
        elif name == "find_any_leaks":
            result = find_any_leaks(payload["source"], filename=str(payload.get("filename", "<string>")))
        elif name == "check_quality_gate":
            result = check_quality_gate(
                payload["files"],
                min_param_pct=float(payload.get("min_param_pct", 80.0)),
                min_return_pct=float(payload.get("min_return_pct", 80.0)),
                min_docstring_pct=float(payload.get("min_docstring_pct", 60.0)),
                max_any_count=int(payload.get("max_any_count", 10)),
            )
        elif name == "generate_stub":
            result = generate_stub(payload["source"], include_private=bool(payload.get("include_private", False)))
        elif name == "audit_files":
            result = audit_files(payload["files"], include_private=bool(payload.get("include_private", False)))
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline Python type and stub auditor")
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
