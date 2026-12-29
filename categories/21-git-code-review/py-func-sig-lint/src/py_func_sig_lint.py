"""Python function signature, keyword-only, and mutable-default AST auditor (pure stdlib)."""

from __future__ import annotations

import argparse
import ast
import json
import sys
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-py-func-sig-lint"

MUTABLE_CALL_NAMES = {"list", "dict", "set", "bytearray", "defaultdict", "deque", "Counter"}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_signatures",
        "description": "Extract positional, keyword-only, default, and annotation metadata for all functions and methods.",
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
        "name": "audit_signatures",
        "description": "Audit function signatures for excessive positional args, bool traps, mutable defaults, and typing gaps.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "filename": {"type": "string"},
                "max_positional": {"type": "integer"},
                "max_total_params": {"type": "integer"},
            },
            "required": ["source"],
        },
    },
    {
        "name": "suggest_kwonly_refactor",
        "description": "Suggest refactored Python signatures promoting boolean flags and excess defaults to keyword-only.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "filename": {"type": "string"},
                "max_positional": {"type": "integer"},
            },
            "required": ["source"],
        },
    },
    {
        "name": "render_signature_report",
        "description": "Render a Markdown audit report of signature issues and keyword-only refactoring suggestions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "filename": {"type": "string"},
                "max_positional": {"type": "integer"},
            },
            "required": ["source"],
        },
    },
]


def _parse(source: str, filename: str = "<string>") -> ast.Module:
    if not isinstance(source, str):
        raise ValueError("'source' must be a Python source string.")
    try:
        return ast.parse(source, filename=filename)
    except SyntaxError as exc:
        raise ValueError(f"Syntax error at line {exc.lineno}: {exc.msg}") from exc


def _is_mutable_default(expr: ast.expr | None) -> bool:
    if expr is None:
        return False
    if isinstance(expr, (ast.List, ast.Dict, ast.Set, ast.ListComp, ast.DictComp, ast.SetComp)):
        return True
    if isinstance(expr, ast.Call):
        if isinstance(expr.func, ast.Name) and expr.func.id in MUTABLE_CALL_NAMES:
            return True
        if isinstance(expr.func, ast.Attribute) and expr.func.attr in MUTABLE_CALL_NAMES:
            return True
    return False


def _is_bool_param(arg: ast.arg, default: ast.expr | None) -> bool:
    if arg.annotation is not None:
        ann = ast.unparse(arg.annotation).strip().lower()
        if ann == "bool" or ann in {"bool | none", "none | bool", "optional[bool]"}:
            return True
    if isinstance(default, ast.Constant) and isinstance(default.value, bool):
        return True
    return False


def _build_callable_record(qname: str, func: ast.FunctionDef | ast.AsyncFunctionDef, is_method: bool) -> dict[str, Any]:
    posonly = list(func.args.posonlyargs)
    regular = list(func.args.args)
    all_pos = posonly + regular
    defaults_padded: list[ast.expr | None] = [None] * (len(all_pos) - len(func.args.defaults)) + list(func.args.defaults)
    kwonly = list(func.args.kwonlyargs)
    kw_defaults = list(func.args.kw_defaults)

    # Ignore leading self/cls for parameter ergonomics counts on methods.
    start_idx = 1 if (is_method and all_pos and all_pos[0].arg in {"self", "cls"}) else 0
    user_pos = all_pos[start_idx:]
    user_pos_defaults = defaults_padded[start_idx:]

    pos_params: list[dict[str, Any]] = []
    for arg, dflt in zip(user_pos, user_pos_defaults):
        pos_params.append(
            {
                "name": arg.arg,
                "annotation": ast.unparse(arg.annotation) if arg.annotation else "",
                "has_default": dflt is not None,
                "default_repr": ast.unparse(dflt) if dflt is not None else "",
                "is_mutable_default": _is_mutable_default(dflt),
                "is_bool": _is_bool_param(arg, dflt),
            }
        )

    kw_params: list[dict[str, Any]] = []
    for arg, dflt in zip(kwonly, kw_defaults):
        kw_params.append(
            {
                "name": arg.arg,
                "annotation": ast.unparse(arg.annotation) if arg.annotation else "",
                "has_default": dflt is not None,
                "default_repr": ast.unparse(dflt) if dflt is not None else "",
                "is_mutable_default": _is_mutable_default(dflt),
                "is_bool": _is_bool_param(arg, dflt),
            }
        )

    return {
        "name": qname,
        "line": func.lineno,
        "is_async": isinstance(func, ast.AsyncFunctionDef),
        "is_method": is_method,
        "leading_self": start_idx == 1,
        "leading_name": all_pos[0].arg if start_idx == 1 else "",
        "positional_count": len(pos_params),
        "kwonly_count": len(kw_params),
        "total_params": len(pos_params) + len(kw_params),
        "has_vararg": func.args.vararg is not None,
        "has_kwarg": func.args.kwarg is not None,
        "has_return_annotation": func.returns is not None,
        "positional_params": pos_params,
        "kwonly_params": kw_params,
    }


def extract_signatures(source: str, filename: str = "<string>") -> dict[str, Any]:
    """Extract metadata for every top-level function and class method."""
    tree = _parse(source, filename=filename)
    records: list[dict[str, Any]] = []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            records.append(_build_callable_record(node.name, node, is_method=False))
        elif isinstance(node, ast.ClassDef):
            for child in node.body:
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    records.append(_build_callable_record(f"{node.name}.{child.name}", child, is_method=True))
    return {
        "filename": filename,
        "callable_count": len(records),
        "callables": records,
    }


def audit_signatures(
    source: str,
    filename: str = "<string>",
    max_positional: int = 4,
    max_total_params: int = 6,
) -> dict[str, Any]:
    """Audit Python callable signatures for ergonomics, defaults, and typing issues."""
    extracted = extract_signatures(source, filename=filename)
    pos_cap = max(1, int(max_positional))
    tot_cap = max(pos_cap, int(max_total_params))
    findings: list[dict[str, Any]] = []

    for rec in extracted["callables"]:
        qname = rec["name"]
        short_name = qname.rsplit(".", 1)[-1]
        if rec["positional_count"] > pos_cap:
            findings.append(
                {
                    "callable": qname,
                    "line": rec["line"],
                    "severity": "medium",
                    "rule": "too_many_positional_args",
                    "message": f"'{qname}' takes {rec['positional_count']} positional args (limit {pos_cap}); promote options to keyword-only (*).",
                }
            )
        if rec["total_params"] > tot_cap:
            findings.append(
                {
                    "callable": qname,
                    "line": rec["line"],
                    "severity": "medium",
                    "rule": "too_many_params",
                    "message": f"'{qname}' takes {rec['total_params']} parameters (limit {tot_cap}); consider a config dataclass.",
                }
            )

        bool_flags = [p["name"] for p in rec["positional_params"] if p["is_bool"]]
        if len(bool_flags) >= 2:
            findings.append(
                {
                    "callable": qname,
                    "line": rec["line"],
                    "severity": "medium",
                    "rule": "positional_bool_trap",
                    "message": f"'{qname}' accepts multiple positional boolean flags ({', '.join(bool_flags)}); make them keyword-only.",
                }
            )

        for param in rec["positional_params"] + rec["kwonly_params"]:
            if param["is_mutable_default"]:
                findings.append(
                    {
                        "callable": qname,
                        "line": rec["line"],
                        "severity": "high",
                        "rule": "mutable_default_arg",
                        "message": f"Parameter '{param['name']}' in '{qname}' uses mutable default '{param['default_repr']}'; default to None.",
                    }
                )

        if not short_name.startswith("_") and not rec["has_return_annotation"]:
            findings.append(
                {
                    "callable": qname,
                    "line": rec["line"],
                    "severity": "low",
                    "rule": "missing_return_annotation",
                    "message": f"Public callable '{qname}' omits a return type annotation.",
                }
            )

    findings.sort(key=lambda f: (f["line"], f["rule"]))
    sev_counts = Counter(f["severity"] for f in findings)
    return {
        "filename": filename,
        "callable_count": extracted["callable_count"],
        "finding_count": len(findings),
        "severity_counts": {
            "high": sev_counts["high"],
            "medium": sev_counts["medium"],
            "low": sev_counts["low"],
        },
        "passed": sev_counts["high"] == 0,
        "findings": findings,
    }


def _fmt_param(param: dict[str, Any]) -> str:
    txt = param["name"]
    if param["annotation"]:
        txt += f": {param['annotation']}"
    if param["has_default"]:
        dflt = "None" if param["is_mutable_default"] else param["default_repr"]
        txt += f" = {dflt}"
    return txt


def suggest_kwonly_refactor(
    source: str,
    filename: str = "<string>",
    max_positional: int = 4,
) -> dict[str, Any]:
    """Generate refactored keyword-only signatures for flagged callables."""
    extracted = extract_signatures(source, filename=filename)
    pos_cap = max(1, int(max_positional))
    suggestions: list[dict[str, Any]] = []

    for rec in extracted["callables"]:
        pos = rec["positional_params"]
        bool_count = sum(1 for p in pos if p["is_bool"])
        has_mut = any(p["is_mutable_default"] for p in pos + rec["kwonly_params"])
        if rec["positional_count"] <= pos_cap and bool_count < 2 and not has_mut:
            continue

        keep_pos: list[dict[str, Any]] = []
        promote_kw: list[dict[str, Any]] = []
        for idx, param in enumerate(pos):
            if idx < min(2, pos_cap) and not param["is_bool"] and not param["has_default"]:
                keep_pos.append(param)
            else:
                promote_kw.append(param)
        all_kw = promote_kw + rec["kwonly_params"]
        parts: list[str] = []
        if rec["leading_self"]:
            parts.append(rec["leading_name"])
        parts.extend(_fmt_param(p) for p in keep_pos)
        if all_kw:
            parts.append("*")
            parts.extend(_fmt_param(p) for p in all_kw)
        prefix = "async def" if rec["is_async"] else "def"
        short_name = rec["name"].rsplit(".", 1)[-1]
        suggestions.append(
            {
                "callable": rec["name"],
                "line": rec["line"],
                "suggested_signature": f"{prefix} {short_name}({', '.join(parts)})",
            }
        )

    return {
        "filename": filename,
        "suggestion_count": len(suggestions),
        "suggestions": suggestions,
    }


def render_signature_report(
    source: str,
    filename: str = "<string>",
    max_positional: int = 4,
) -> dict[str, Any]:
    """Render a Markdown signature audit and refactoring report."""
    audit = audit_signatures(source, filename=filename, max_positional=max_positional)
    refactors = suggest_kwonly_refactor(source, filename=filename, max_positional=max_positional)
    lines = [
        f"# Function Signature Audit: {filename}",
        "",
        f"- Callables scanned: **{audit['callable_count']}** | Status: **{'PASS' if audit['passed'] else 'FAIL'}**",
        f"- Findings: high=**{audit['severity_counts']['high']}**, medium=**{audit['severity_counts']['medium']}**, low=**{audit['severity_counts']['low']}**",
        "",
    ]
    if audit["findings"]:
        lines.append("## Findings / 签名问题")
        lines.append("")
        lines.append("| Line | Severity | Rule | Callable | Message |")
        lines.append("| ---: | --- | --- | --- | --- |")
        for item in audit["findings"]:
            lines.append(f"| {item['line']} | {item['severity']} | {item['rule']} | `{item['callable']}` | {item['message']} |")
        lines.append("")
    if refactors["suggestions"]:
        lines.append("## Suggested Keyword-Only Refactors / 建议重构签名")
        lines.append("")
        for sug in refactors["suggestions"]:
            lines.append(f"- Line {sug['line']} `{sug['callable']}`: `{sug['suggested_signature']}`")

    return {
        "filename": filename,
        "passed": audit["passed"],
        "finding_count": audit["finding_count"],
        "markdown": "\n".join(lines).rstrip() + "\n",
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations for py-func-sig-lint."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "extract_signatures":
        return extract_signatures(source=args.get("source", ""), filename=str(args.get("filename", "<string>")))
    if name == "audit_signatures":
        return audit_signatures(
            source=args.get("source", ""),
            filename=str(args.get("filename", "<string>")),
            max_positional=int(args.get("max_positional", 4)),
            max_total_params=int(args.get("max_total_params", 6)),
        )
    if name == "suggest_kwonly_refactor":
        return suggest_kwonly_refactor(
            source=args.get("source", ""),
            filename=str(args.get("filename", "<string>")),
            max_positional=int(args.get("max_positional", 4)),
        )
    if name == "render_signature_report":
        return render_signature_report(
            source=args.get("source", ""),
            filename=str(args.get("filename", "<string>")),
            max_positional=int(args.get("max_positional", 4)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog="py_func_sig_lint", description="Python signature AST auditor CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for --tool")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    try:
        parsed_args = json.loads(ns.args)
        result = handle_tool_call(ns.tool, parsed_args)
    except (ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
