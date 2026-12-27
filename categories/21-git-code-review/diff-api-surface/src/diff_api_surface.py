"""Public export and __all__ consistency AST auditor (pure stdlib)."""

from __future__ import annotations

import argparse
import ast
import json
import sys
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-diff-api-surface"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_api_surface",
        "description": "Extract __all__, top-level definitions, imports, and effective public exports from Python source.",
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
        "name": "audit_dunder_all",
        "description": "Audit __all__ for missing targets, duplicates, private symbol leaks, and unlisted public symbols.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "filename": {"type": "string"},
                "require_dunder_all": {"type": "boolean"},
            },
            "required": ["source"],
        },
    },
    {
        "name": "diff_api_surfaces",
        "description": "Diff effective public exports between baseline and candidate Python source snapshots.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "baseline_source": {"type": "string"},
                "candidate_source": {"type": "string"},
                "filename": {"type": "string"},
            },
            "required": ["baseline_source", "candidate_source"],
        },
    },
    {
        "name": "render_surface_report",
        "description": "Render a Markdown report summarizing __all__ audit issues and optional surface diff.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "baseline_source": {"type": "string"},
                "filename": {"type": "string"},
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


def _extract_string_list(expr: ast.expr) -> tuple[list[str], bool]:
    if not isinstance(expr, (ast.List, ast.Tuple, ast.Set)):
        return [], False
    names: list[str] = []
    dynamic = False
    for elt in expr.elts:
        if isinstance(elt, ast.Constant) and isinstance(elt.value, str):
            names.append(elt.value)
        else:
            dynamic = True
    return names, dynamic


def _format_function_sig(node: ast.FunctionDef | ast.AsyncFunctionDef) -> str:
    posonly = [a.arg for a in node.args.posonlyargs]
    regular = [a.arg for a in node.args.args]
    kwonly = [a.arg for a in node.args.kwonlyargs]
    parts: list[str] = []
    if posonly:
        parts.extend(posonly)
        parts.append("/")
    parts.extend(regular)
    if node.args.vararg:
        parts.append(f"*{node.args.vararg.arg}")
    elif kwonly:
        parts.append("*")
    for kw in kwonly:
        parts.append(kw)
    if node.args.kwarg:
        parts.append(f"**{node.args.kwarg.arg}")
    prefix = "async def" if isinstance(node, ast.AsyncFunctionDef) else "def"
    return f"{prefix}({', '.join(parts)})"


def extract_api_surface(source: str, filename: str = "<string>") -> dict[str, Any]:
    """Extract declared __all__, top-level definitions, imports, and effective exports."""
    tree = _parse(source, filename=filename)
    defined_kinds: dict[str, str] = {}
    signatures: dict[str, str] = {}
    imported_names: set[str] = set()
    all_raw: list[str] = []
    has_all = False
    all_dynamic = False

    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            defined_kinds[node.name] = "async_function" if isinstance(node, ast.AsyncFunctionDef) else "function"
            signatures[node.name] = _format_function_sig(node)
        elif isinstance(node, ast.ClassDef):
            defined_kinds[node.name] = "class"
            signatures[node.name] = "class"
        elif isinstance(node, ast.Import):
            for alias in node.names:
                bound = alias.asname or alias.name.split(".")[0]
                imported_names.add(bound)
                defined_kinds.setdefault(bound, "import")
        elif isinstance(node, ast.ImportFrom):
            for alias in node.names:
                if alias.name == "*":
                    continue
                bound = alias.asname or alias.name
                imported_names.add(bound)
                defined_kinds.setdefault(bound, "import")
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    if target.id == "__all__":
                        has_all = True
                        vals, dyn = _extract_string_list(node.value)
                        all_raw = vals
                        all_dynamic = all_dynamic or dyn
                    else:
                        defined_kinds[target.id] = "constant"
        elif isinstance(node, ast.AugAssign) and isinstance(node.target, ast.Name) and node.target.id == "__all__":
            has_all = True
            if isinstance(node.op, ast.Add):
                vals, dyn = _extract_string_list(node.value)
                all_raw.extend(vals)
                all_dynamic = all_dynamic or dyn
            else:
                all_dynamic = True
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            if node.target.id == "__all__" and node.value is not None:
                has_all = True
                vals, dyn = _extract_string_list(node.value)
                all_raw = vals
                all_dynamic = all_dynamic or dyn
            else:
                defined_kinds[node.target.id] = "constant"

    public_defs = sorted(name for name, kind in defined_kinds.items() if not name.startswith("_") and kind != "import")
    private_defs = sorted(name for name in defined_kinds if name.startswith("_") and name != "__all__")
    effective_exports = sorted(set(all_raw)) if has_all else public_defs

    return {
        "filename": filename,
        "has_dunder_all": has_all,
        "dunder_all_dynamic": all_dynamic,
        "dunder_all": all_raw,
        "public_definitions": public_defs,
        "private_definitions": private_defs,
        "imported_symbols": sorted(imported_names),
        "effective_exports": effective_exports,
        "symbol_kinds": {name: defined_kinds[name] for name in sorted(defined_kinds)},
        "signatures": {name: signatures[name] for name in sorted(signatures)},
    }


def audit_dunder_all(
    source: str,
    filename: str = "<string>",
    require_dunder_all: bool = True,
) -> dict[str, Any]:
    """Audit __all__ declarations for consistency, duplicates, and private-symbol leaks."""
    surface = extract_api_surface(source, filename=filename)
    findings: list[dict[str, str]] = []
    known_symbols = set(surface["symbol_kinds"].keys())

    if not surface["has_dunder_all"]:
        if require_dunder_all:
            findings.append(
                {
                    "rule": "missing_dunder_all",
                    "severity": "medium",
                    "symbol": "__all__",
                    "message": "Module does not declare __all__; public surface is inferred implicitly.",
                }
            )
    else:
        if surface["dunder_all_dynamic"]:
            findings.append(
                {
                    "rule": "dynamic_dunder_all",
                    "severity": "low",
                    "symbol": "__all__",
                    "message": "__all__ contains dynamic expressions; static tooling cannot verify all entries.",
                }
            )
        counts = Counter(surface["dunder_all"])
        for sym, cnt in sorted(counts.items()):
            if cnt > 1:
                findings.append(
                    {
                        "rule": "duplicate_export",
                        "severity": "medium",
                        "symbol": sym,
                        "message": f"Symbol '{sym}' appears {cnt} times in __all__.",
                    }
                )
        for sym in sorted(set(surface["dunder_all"])):
            if sym not in known_symbols:
                findings.append(
                    {
                        "rule": "undefined_export",
                        "severity": "high",
                        "symbol": sym,
                        "message": f"Symbol '{sym}' is listed in __all__ but not defined or imported at module scope.",
                    }
                )
            if sym.startswith("_"):
                findings.append(
                    {
                        "rule": "private_symbol_leaked",
                        "severity": "medium",
                        "symbol": sym,
                        "message": f"Private symbol '{sym}' is exported via __all__.",
                    }
                )
        declared_set = set(surface["dunder_all"])
        for sym in surface["public_definitions"]:
            if sym not in declared_set:
                findings.append(
                    {
                        "rule": "unlisted_public_symbol",
                        "severity": "low",
                        "symbol": sym,
                        "message": f"Public symbol '{sym}' is defined at module scope but omitted from __all__.",
                    }
                )

    sev_counts = Counter(f["severity"] for f in findings)
    return {
        "filename": filename,
        "has_dunder_all": surface["has_dunder_all"],
        "effective_export_count": len(surface["effective_exports"]),
        "finding_count": len(findings),
        "severity_counts": {
            "high": sev_counts["high"],
            "medium": sev_counts["medium"],
            "low": sev_counts["low"],
        },
        "passed": sev_counts["high"] == 0 and sev_counts["medium"] == 0,
        "findings": findings,
    }


def diff_api_surfaces(
    baseline_source: str,
    candidate_source: str,
    filename: str = "<string>",
) -> dict[str, Any]:
    """Compare effective exports and callable signatures between two revisions."""
    base = extract_api_surface(baseline_source, filename=f"{filename}@baseline")
    cand = extract_api_surface(candidate_source, filename=f"{filename}@candidate")
    base_set = set(base["effective_exports"])
    cand_set = set(cand["effective_exports"])

    added = sorted(cand_set - base_set)
    removed = sorted(base_set - cand_set)
    changed_signatures: list[dict[str, str]] = []
    for sym in sorted(base_set & cand_set):
        b_sig = base["signatures"].get(sym)
        c_sig = cand["signatures"].get(sym)
        if b_sig and c_sig and b_sig != c_sig:
            changed_signatures.append({"symbol": sym, "before": b_sig, "after": c_sig})

    breaking = bool(removed or changed_signatures)
    return {
        "filename": filename,
        "baseline_export_count": len(base_set),
        "candidate_export_count": len(cand_set),
        "added": added,
        "removed": removed,
        "changed_signatures": changed_signatures,
        "breaking_risk": "high" if removed else ("medium" if changed_signatures else "none"),
        "is_breaking": breaking,
    }


def render_surface_report(
    source: str,
    baseline_source: str | None = None,
    filename: str = "<string>",
) -> dict[str, Any]:
    """Render a Markdown report for __all__ consistency and optional API diff."""
    audit = audit_dunder_all(source, filename=filename)
    lines = [
        f"# API Surface Audit: {filename}",
        "",
        f"- Declares `__all__`: **{audit['has_dunder_all']}**",
        f"- Effective exports: **{audit['effective_export_count']}**",
        f"- Audit status: **{'PASS' if audit['passed'] else 'FAIL'}** (high={audit['severity_counts']['high']}, medium={audit['severity_counts']['medium']}, low={audit['severity_counts']['low']})",
        "",
    ]
    if audit["findings"]:
        lines.append("## `__all__` Findings / 导出审计问题")
        lines.append("")
        lines.append("| Severity | Rule | Symbol | Message |")
        lines.append("| --- | --- | --- | --- |")
        for item in audit["findings"]:
            lines.append(f"| {item['severity']} | {item['rule']} | `{item['symbol']}` | {item['message']} |")
        lines.append("")

    diff_summary: dict[str, Any] | None = None
    if baseline_source is not None:
        diff_summary = diff_api_surfaces(baseline_source, source, filename=filename)
        lines.append("## Surface Diff / 接口面变化")
        lines.append("")
        lines.append(f"- Breaking risk: **{diff_summary['breaking_risk']}**")
        lines.append(f"- Added: {', '.join(f'`{s}`' for s in diff_summary['added']) or 'None'}")
        lines.append(f"- Removed: {', '.join(f'`{s}`' for s in diff_summary['removed']) or 'None'}")
        if diff_summary["changed_signatures"]:
            for ch in diff_summary["changed_signatures"]:
                lines.append(f"- Signature changed `{ch['symbol']}`: `{ch['before']}` -> `{ch['after']}`")

    return {
        "filename": filename,
        "passed": audit["passed"],
        "breaking_risk": diff_summary["breaking_risk"] if diff_summary else "none",
        "markdown": "\n".join(lines).rstrip() + "\n",
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations for diff-api-surface."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "extract_api_surface":
        return extract_api_surface(
            source=args.get("source", ""),
            filename=str(args.get("filename", "<string>")),
        )
    if name == "audit_dunder_all":
        return audit_dunder_all(
            source=args.get("source", ""),
            filename=str(args.get("filename", "<string>")),
            require_dunder_all=bool(args.get("require_dunder_all", True)),
        )
    if name == "diff_api_surfaces":
        return diff_api_surfaces(
            baseline_source=args.get("baseline_source", ""),
            candidate_source=args.get("candidate_source", ""),
            filename=str(args.get("filename", "<string>")),
        )
    if name == "render_surface_report":
        return render_surface_report(
            source=args.get("source", ""),
            baseline_source=args.get("baseline_source"),
            filename=str(args.get("filename", "<string>")),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog="diff_api_surface", description="Python __all__ and API surface auditor CLI")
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
