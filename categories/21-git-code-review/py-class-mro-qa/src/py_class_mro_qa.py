"""Python class hierarchy, C3 MRO, and method override AST auditor (pure stdlib)."""

from __future__ import annotations

import argparse
import ast
import json
import sys
from collections import Counter
from typing import Any

PLUGIN_ID = "superai-py-class-mro-qa"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_module_mros",
        "description": "Compute C3 linearization MROs for all classes defined in a Python module.",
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
        "name": "audit_inheritance",
        "description": "Audit class hierarchies for C3 conflicts, diamonds, deep trees, and override issues.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "filename": {"type": "string"},
                "max_depth": {"type": "integer"},
            },
            "required": ["source"],
        },
    },
    {
        "name": "find_method_overrides",
        "description": "List overridden methods with base source, arity drift, and super() presence.",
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
        "name": "render_mro_report",
        "description": "Render a Markdown class MRO and override audit report.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "filename": {"type": "string"},
                "max_depth": {"type": "integer"},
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


def _base_name(expr: ast.expr) -> str:
    if isinstance(expr, ast.Name):
        return expr.id
    if isinstance(expr, ast.Attribute):
        return expr.attr
    if isinstance(expr, ast.Subscript):
        return _base_name(expr.value)
    return ""


def _calls_super(func: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    for node in ast.walk(func):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "super":
            return True
    return False


def _required_param_count(func: ast.FunctionDef | ast.AsyncFunctionDef) -> int:
    pos = list(func.args.posonlyargs) + list(func.args.args)
    total = len(pos) - len(func.args.defaults)
    return max(0, total)


def _has_varargs(func: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    return func.args.vararg is not None or func.args.kwarg is not None


def _extract_classes(tree: ast.Module) -> dict[str, dict[str, Any]]:
    classes: dict[str, dict[str, Any]] = {}
    for node in tree.body:
        if not isinstance(node, ast.ClassDef):
            continue
        bases = [_base_name(b) for b in node.bases if _base_name(b)]
        methods: dict[str, dict[str, Any]] = {}
        for child in node.body:
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                methods[child.name] = {
                    "line": child.lineno,
                    "required_args": _required_param_count(child),
                    "has_varargs": _has_varargs(child),
                    "calls_super": _calls_super(child),
                }
        classes[node.name] = {
            "name": node.name,
            "line": node.lineno,
            "bases": bases,
            "methods": methods,
        }
    return classes


def _c3_merge(seqs: list[list[str]]) -> tuple[list[str] | None, str | None]:
    result: list[str] = []
    work = [list(s) for s in seqs if s]
    while work:
        work = [s for s in work if s]
        if not work:
            break
        candidate: str | None = None
        for seq in work:
            head = seq[0]
            in_tail = any(head in other[1:] for other in work)
            if not in_tail:
                candidate = head
                break
        if candidate is None:
            return None, f"Inconsistent C3 MRO among {[s[0] for s in work]}."
        result.append(candidate)
        for seq in work:
            if seq[0] == candidate:
                seq.pop(0)
    return result, None


def _compute_mro(
    cname: str,
    classes: dict[str, dict[str, Any]],
    cache: dict[str, tuple[list[str] | None, str | None]],
    visiting: set[str],
) -> tuple[list[str] | None, str | None]:
    if cname in cache:
        return cache[cname]
    if cname in visiting:
        return None, f"Cyclic inheritance involving '{cname}'."
    if cname not in classes:
        return [cname, "object"] if cname != "object" else ["object"], None

    visiting.add(cname)
    bases = classes[cname]["bases"] or ["object"]
    parent_mros: list[list[str]] = []
    for base in bases:
        bmro, err = _compute_mro(base, classes, cache, visiting)
        if err or bmro is None:
            visiting.discard(cname)
            cache[cname] = (None, err)
            return None, err
        parent_mros.append(bmro)

    merged, err = _c3_merge(parent_mros + [list(bases)])
    visiting.discard(cname)
    if err or merged is None:
        cache[cname] = (None, err)
        return None, err
    out = [cname] + [item for item in merged if item != cname]
    cache[cname] = (out, None)
    return out, None


def _has_diamond(cname: str, classes: dict[str, dict[str, Any]]) -> list[str]:
    if cname not in classes or len(classes[cname]["bases"]) < 2:
        return []
    ancestor_hits: Counter[str] = Counter()

    def collect(base: str, seen: set[str]) -> None:
        if base in seen or base == "object":
            return
        seen.add(base)
        ancestor_hits[base] += 1
        if base in classes:
            for parent in classes[base]["bases"]:
                collect(parent, seen)

    per_base_sets: list[set[str]] = []
    for base in classes[cname]["bases"]:
        s: set[str] = set()
        collect(base, s)
        per_base_sets.append(s)

    shared: Counter[str] = Counter()
    for s in per_base_sets:
        for anc in s:
            shared[anc] += 1
    return sorted(anc for anc, cnt in shared.items() if cnt >= 2)


def compute_module_mros(source: str, filename: str = "<string>") -> dict[str, Any]:
    """Compute C3 MROs for all classes defined at module scope."""
    tree = _parse(source, filename=filename)
    classes = _extract_classes(tree)
    cache: dict[str, tuple[list[str] | None, str | None]] = {}
    out: list[dict[str, Any]] = []
    error_count = 0

    for cname in sorted(classes, key=lambda n: classes[n]["line"]):
        mro, err = _compute_mro(cname, classes, cache, set())
        if err:
            error_count += 1
        depth = (len(mro) - 2) if mro else 0
        out.append(
            {
                "name": cname,
                "line": classes[cname]["line"],
                "bases": classes[cname]["bases"],
                "mro": mro,
                "depth": max(0, depth),
                "error": err,
                "diamond_ancestors": _has_diamond(cname, classes),
            }
        )

    return {
        "filename": filename,
        "class_count": len(out),
        "mro_error_count": error_count,
        "classes": out,
    }


def find_method_overrides(source: str, filename: str = "<string>") -> dict[str, Any]:
    """Identify overridden methods, base origin, super() calls, and arity drift."""
    tree = _parse(source, filename=filename)
    classes = _extract_classes(tree)
    cache: dict[str, tuple[list[str] | None, str | None]] = {}
    overrides: list[dict[str, Any]] = []

    for cname in sorted(classes, key=lambda n: classes[n]["line"]):
        mro, err = _compute_mro(cname, classes, cache, set())
        if err or not mro:
            continue
        ancestors = [anc for anc in mro[1:] if anc in classes]
        for mname, minfo in sorted(classes[cname]["methods"].items()):
            base_match: tuple[str, dict[str, Any]] | None = None
            for anc in ancestors:
                if mname in classes[anc]["methods"]:
                    base_match = (anc, classes[anc]["methods"][mname])
                    break
            if base_match is None:
                continue
            bname, binfo = base_match
            arity_drift = (not minfo["has_varargs"]) and (minfo["required_args"] > binfo["required_args"])
            overrides.append(
                {
                    "class_name": cname,
                    "method": mname,
                    "line": minfo["line"],
                    "overrides_base": bname,
                    "calls_super": minfo["calls_super"],
                    "child_required_args": minfo["required_args"],
                    "base_required_args": binfo["required_args"],
                    "incompatible_arity": arity_drift,
                }
            )

    return {
        "filename": filename,
        "override_count": len(overrides),
        "incompatible_count": sum(1 for o in overrides if o["incompatible_arity"]),
        "missing_super_init_count": sum(1 for o in overrides if o["method"] == "__init__" and not o["calls_super"]),
        "overrides": overrides,
    }


def audit_inheritance(
    source: str,
    filename: str = "<string>",
    max_depth: int = 4,
) -> dict[str, Any]:
    """Audit class hierarchies for MRO errors, diamonds, deep trees, and override bugs."""
    mros = compute_module_mros(source, filename=filename)
    ovr = find_method_overrides(source, filename=filename)
    depth_cap = max(1, int(max_depth))
    findings: list[dict[str, Any]] = []

    for cls in mros["classes"]:
        if cls["error"]:
            findings.append(
                {
                    "rule": "mro_error",
                    "severity": "high",
                    "class_name": cls["name"],
                    "line": cls["line"],
                    "message": cls["error"],
                }
            )
            continue
        if cls["diamond_ancestors"]:
            findings.append(
                {
                    "rule": "diamond_inheritance",
                    "severity": "low",
                    "class_name": cls["name"],
                    "line": cls["line"],
                    "message": f"Diamond inheritance via shared ancestor(s): {', '.join(cls['diamond_ancestors'])}.",
                }
            )
        if cls["depth"] > depth_cap:
            findings.append(
                {
                    "rule": "deep_inheritance",
                    "severity": "medium",
                    "class_name": cls["name"],
                    "line": cls["line"],
                    "message": f"Inheritance depth {cls['depth']} exceeds limit {depth_cap}.",
                }
            )

    for item in ovr["overrides"]:
        if item["method"] == "__init__" and not item["calls_super"]:
            findings.append(
                {
                    "rule": "missing_super_init",
                    "severity": "medium",
                    "class_name": item["class_name"],
                    "line": item["line"],
                    "message": f"'{item['class_name']}.__init__' overrides '{item['overrides_base']}.__init__' without calling super().",
                }
            )
        if item["incompatible_arity"]:
            findings.append(
                {
                    "rule": "override_arity_drift",
                    "severity": "high",
                    "class_name": item["class_name"],
                    "line": item["line"],
                    "message": (
                        f"'{item['class_name']}.{item['method']}' requires {item['child_required_args']} args "
                        f"vs base '{item['overrides_base']}' requiring {item['base_required_args']}."
                    ),
                }
            )

    findings.sort(key=lambda f: (f["line"], f["rule"]))
    sev_counts = Counter(f["severity"] for f in findings)
    return {
        "filename": filename,
        "class_count": mros["class_count"],
        "finding_count": len(findings),
        "severity_counts": {
            "high": sev_counts["high"],
            "medium": sev_counts["medium"],
            "low": sev_counts["low"],
        },
        "passed": sev_counts["high"] == 0,
        "findings": findings,
    }


def render_mro_report(
    source: str,
    filename: str = "<string>",
    max_depth: int = 4,
) -> dict[str, Any]:
    """Render a Markdown class MRO and inheritance audit report."""
    mros = compute_module_mros(source, filename=filename)
    audit = audit_inheritance(source, filename=filename, max_depth=max_depth)
    lines = [
        f"# Class MRO Audit Report: {filename}",
        "",
        f"- Classes scanned: **{mros['class_count']}** | Status: **{'PASS' if audit['passed'] else 'FAIL'}**",
        f"- Findings: high=**{audit['severity_counts']['high']}**, medium=**{audit['severity_counts']['medium']}**, low=**{audit['severity_counts']['low']}**",
        "",
    ]
    if mros["classes"]:
        lines.append("## C3 MRO Table / 类线性化顺序")
        lines.append("")
        lines.append("| Class | Depth | MRO |")
        lines.append("| --- | ---: | --- |")
        for cls in mros["classes"]:
            mro_txt = " -> ".join(cls["mro"]) if cls["mro"] else f"ERROR: {cls['error']}"
            lines.append(f"| `{cls['name']}` | {cls['depth']} | `{mro_txt}` |")
        lines.append("")

    if audit["findings"]:
        lines.append("## Findings / 继承审计问题")
        lines.append("")
        lines.append("| Line | Severity | Class | Rule | Message |")
        lines.append("| ---: | --- | --- | --- | --- |")
        for item in audit["findings"]:
            lines.append(
                f"| {item['line']} | {item['severity']} | `{item['class_name']}` | {item['rule']} | {item['message']} |"
            )

    return {
        "filename": filename,
        "passed": audit["passed"],
        "mro_error_count": mros["mro_error_count"],
        "markdown": "\n".join(lines).rstrip() + "\n",
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations for py-class-mro-qa."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "compute_module_mros":
        return compute_module_mros(source=args.get("source", ""), filename=str(args.get("filename", "<string>")))
    if name == "audit_inheritance":
        return audit_inheritance(
            source=args.get("source", ""),
            filename=str(args.get("filename", "<string>")),
            max_depth=int(args.get("max_depth", 4)),
        )
    if name == "find_method_overrides":
        return find_method_overrides(source=args.get("source", ""), filename=str(args.get("filename", "<string>")))
    if name == "render_mro_report":
        return render_mro_report(
            source=args.get("source", ""),
            filename=str(args.get("filename", "<string>")),
            max_depth=int(args.get("max_depth", 4)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog="py_class_mro_qa", description="Python class MRO auditor CLI")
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
