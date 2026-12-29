"""Python class cohesion (LCOM4) and function coupling AST analyzer (pure stdlib)."""

from __future__ import annotations

import argparse
import ast
import json
import sys
from collections import defaultdict, deque
from typing import Any

PLUGIN_ID = "superai-py-lint-cognitive"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "analyze_class_cohesion",
        "description": "Compute LCOM4 cohesion components, attribute usage, and god-class hints for Python classes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "filename": {"type": "string"},
                "god_method_threshold": {"type": "integer"},
                "god_attr_threshold": {"type": "integer"},
            },
            "required": ["source"],
        },
    },
    {
        "name": "analyze_function_coupling",
        "description": "Compute afferent (fan-in), efferent (fan-out), and instability metrics for module functions.",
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
        "name": "suggest_class_splits",
        "description": "Suggest logical class splits for classes with LCOM4 > 1 based on connected method components.",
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
        "name": "render_architecture_report",
        "description": "Render a Markdown report combining class cohesion, function coupling, and split suggestions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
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


def _method_refs(method: ast.FunctionDef | ast.AsyncFunctionDef, class_methods: set[str]) -> tuple[set[str], set[str]]:
    attrs: set[str] = set()
    calls: set[str] = set()
    for node in ast.walk(method):
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "self":
            if node.attr in class_methods:
                calls.add(node.attr)
            else:
                attrs.add(node.attr)
    return attrs, calls


def _connected_components(methods: list[str], attrs_by_m: dict[str, set[str]], calls_by_m: dict[str, set[str]]) -> list[list[str]]:
    adj: dict[str, set[str]] = {m: set() for m in methods}
    for i, m1 in enumerate(methods):
        for m2 in methods[i + 1 :]:
            shares_attr = bool(attrs_by_m[m1] & attrs_by_m[m2])
            calls_each_other = (m2 in calls_by_m[m1]) or (m1 in calls_by_m[m2])
            if shares_attr or calls_each_other:
                adj[m1].add(m2)
                adj[m2].add(m1)

    visited: set[str] = set()
    comps: list[list[str]] = []
    for m in sorted(methods):
        if m in visited:
            continue
        comp: list[str] = []
        queue: deque[str] = deque([m])
        visited.add(m)
        while queue:
            cur = queue.popleft()
            comp.append(cur)
            for nxt in sorted(adj[cur]):
                if nxt not in visited:
                    visited.add(nxt)
                    queue.append(nxt)
        comps.append(sorted(comp))
    comps.sort(key=lambda c: (-len(c), c[0]))
    return comps


def analyze_class_cohesion(
    source: str,
    filename: str = "<string>",
    god_method_threshold: int = 10,
    god_attr_threshold: int = 8,
) -> dict[str, Any]:
    """Compute LCOM4 cohesion metrics and god-class risk flags for all classes."""
    tree = _parse(source, filename=filename)
    m_cap = max(1, int(god_method_threshold))
    a_cap = max(1, int(god_attr_threshold))
    classes_out: list[dict[str, Any]] = []

    for node in tree.body:
        if not isinstance(node, ast.ClassDef):
            continue
        methods = [
            child for child in node.body
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef))
        ]
        all_names = {m.name for m in methods}
        non_init_methods = [m for m in methods if m.name != "__init__"]
        non_init_names = [m.name for m in non_init_methods]

        attrs_by_m: dict[str, set[str]] = {}
        calls_by_m: dict[str, set[str]] = {}
        all_attrs: set[str] = set()
        for m in methods:
            attrs, calls = _method_refs(m, all_names)
            all_attrs |= attrs
            if m.name != "__init__":
                attrs_by_m[m.name] = attrs
                calls_by_m[m.name] = {c for c in calls if c in attrs_by_m or c in set(non_init_names)}

        comps = _connected_components(non_init_names, attrs_by_m, calls_by_m) if non_init_names else []
        lcom4 = len(comps)
        is_god = len(non_init_methods) >= m_cap or len(all_attrs) >= a_cap or lcom4 >= 3
        cohesion_status = "high" if lcom4 <= 1 else ("medium" if lcom4 == 2 else "low")
        classes_out.append(
            {
                "name": node.name,
                "line": node.lineno,
                "method_count": len(methods),
                "non_init_method_count": len(non_init_methods),
                "attribute_count": len(all_attrs),
                "attributes": sorted(all_attrs),
                "lcom4": lcom4,
                "cohesion": cohesion_status,
                "god_class_hint": is_god,
                "components": comps,
            }
        )

    return {
        "filename": filename,
        "class_count": len(classes_out),
        "low_cohesion_count": sum(1 for c in classes_out if c["cohesion"] == "low"),
        "god_class_count": sum(1 for c in classes_out if c["god_class_hint"]),
        "classes": classes_out,
    }


def analyze_function_coupling(source: str, filename: str = "<string>") -> dict[str, Any]:
    """Compute fan-in, fan-out, and instability ratio for top-level module functions."""
    tree = _parse(source, filename=filename)
    funcs = [
        node for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    ]
    func_names = {f.name for f in funcs}
    fan_out_map: dict[str, set[str]] = {}
    fan_in_map: dict[str, set[str]] = defaultdict(set)

    for func in funcs:
        called: set[str] = set()
        for sub in ast.walk(func):
            if isinstance(sub, ast.Call):
                if isinstance(sub.func, ast.Name) and sub.func.id != func.name:
                    called.add(sub.func.id)
                elif isinstance(sub.func, ast.Attribute):
                    if isinstance(sub.func.value, ast.Name):
                        called.add(f"{sub.func.value.id}.{sub.func.attr}")
                    else:
                        called.add(sub.func.attr)
        fan_out_map[func.name] = called
        for target in called:
            if target in func_names:
                fan_in_map[target].add(func.name)

    rows: list[dict[str, Any]] = []
    for func in funcs:
        ce = len(fan_out_map[func.name])
        ca = len(fan_in_map[func.name])
        denom = ca + ce
        instability = round(ce / denom, 2) if denom > 0 else 0.0
        rows.append(
            {
                "name": func.name,
                "line": func.lineno,
                "fan_in": ca,
                "fan_out": ce,
                "internal_calls": sorted(c for c in fan_out_map[func.name] if c in func_names),
                "external_calls": sorted(c for c in fan_out_map[func.name] if c not in func_names),
                "instability": instability,
                "high_coupling": ce >= 6,
            }
        )

    rows.sort(key=lambda r: (-r["fan_out"], -r["fan_in"], r["name"]))
    return {
        "filename": filename,
        "function_count": len(rows),
        "high_coupling_count": sum(1 for r in rows if r["high_coupling"]),
        "functions": rows,
    }


def suggest_class_splits(source: str, filename: str = "<string>") -> dict[str, Any]:
    """Propose candidate split classes for any class whose LCOM4 > 1."""
    coh = analyze_class_cohesion(source, filename=filename)
    suggestions: list[dict[str, Any]] = []
    for cls in coh["classes"]:
        if cls["lcom4"] <= 1:
            continue
        groups = [
            {
                "suggested_name": f"{cls['name']}Part{idx}",
                "methods": comp,
            }
            for idx, comp in enumerate(cls["components"], 1)
        ]
        suggestions.append(
            {
                "class_name": cls["name"],
                "lcom4": cls["lcom4"],
                "god_class_hint": cls["god_class_hint"],
                "suggested_groups": groups,
            }
        )
    return {
        "filename": filename,
        "split_candidate_count": len(suggestions),
        "suggestions": suggestions,
    }


def render_architecture_report(source: str, filename: str = "<string>") -> dict[str, Any]:
    """Render a Markdown cohesion, coupling, and split-suggestion report."""
    coh = analyze_class_cohesion(source, filename=filename)
    cpl = analyze_function_coupling(source, filename=filename)
    spl = suggest_class_splits(source, filename=filename)

    lines = [
        f"# Cohesion & Coupling Report: {filename}",
        "",
        f"- Classes analyzed: **{coh['class_count']}** (god-class hints=**{coh['god_class_count']}**)",
        f"- Functions analyzed: **{cpl['function_count']}** (high coupling=**{cpl['high_coupling_count']}**)",
        "",
    ]
    if coh["classes"]:
        lines.append("## Class Cohesion / 类内聚度")
        lines.append("")
        lines.append("| Class | Methods | Attrs | LCOM4 | Cohesion | God Hint |")
        lines.append("| --- | ---: | ---: | ---: | --- | --- |")
        for cls in coh["classes"]:
            lines.append(
                f"| `{cls['name']}` | {cls['non_init_method_count']} | {cls['attribute_count']} | {cls['lcom4']} | {cls['cohesion']} | {cls['god_class_hint']} |"
            )
        lines.append("")

    if cpl["functions"]:
        lines.append("## Function Coupling / 函数耦合度")
        lines.append("")
        lines.append("| Function | Fan-In | Fan-Out | Instability |")
        lines.append("| --- | ---: | ---: | ---: |")
        for fn in cpl["functions"]:
            lines.append(f"| `{fn['name']}` | {fn['fan_in']} | {fn['fan_out']} | {fn['instability']} |")
        lines.append("")

    if spl["suggestions"]:
        lines.append("## Suggested Splits / 建议拆分方案")
        lines.append("")
        for item in spl["suggestions"]:
            lines.append(f"- **`{item['class_name']}`** (LCOM4={item['lcom4']}):")
            for grp in item["suggested_groups"]:
                lines.append(f"  - `{grp['suggested_name']}`: {', '.join(grp['methods'])}")

    return {
        "filename": filename,
        "god_class_count": coh["god_class_count"],
        "split_candidate_count": spl["split_candidate_count"],
        "markdown": "\n".join(lines).rstrip() + "\n",
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations for py-lint-cognitive."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "analyze_class_cohesion":
        return analyze_class_cohesion(
            source=args.get("source", ""),
            filename=str(args.get("filename", "<string>")),
            god_method_threshold=int(args.get("god_method_threshold", 10)),
            god_attr_threshold=int(args.get("god_attr_threshold", 8)),
        )
    if name == "analyze_function_coupling":
        return analyze_function_coupling(source=args.get("source", ""), filename=str(args.get("filename", "<string>")))
    if name == "suggest_class_splits":
        return suggest_class_splits(source=args.get("source", ""), filename=str(args.get("filename", "<string>")))
    if name == "render_architecture_report":
        return render_architecture_report(source=args.get("source", ""), filename=str(args.get("filename", "<string>")))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog="py_lint_cognitive", description="Python cohesion and coupling analyzer CLI")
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
