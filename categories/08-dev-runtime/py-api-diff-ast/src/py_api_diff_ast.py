"""Pure-Python AST public-API surface differ (superai-py-api-diff-ast)."""

from __future__ import annotations

import argparse
import ast
import json
import re
import sys
from typing import Any

PLUGIN_ID = "superai-py-api-diff-ast"

_SEMVER_RE = re.compile(r"^(?P<major>\d+)\.(?P<minor>\d+)\.(?P<patch>\d+)$")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_api_surface",
        "description": "Extract public functions, classes, methods, and constants from Python source.",
        "inputSchema": {
            "type": "object",
            "properties": {"source": {"type": "string"}},
            "required": ["source"],
        },
    },
    {
        "name": "diff_api_surfaces",
        "description": "Compare v1 and v2 Python sources for breaking and compatible API changes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_source": {"type": "string"},
                "new_source": {"type": "string"},
            },
            "required": ["old_source", "new_source"],
        },
    },
    {
        "name": "recommend_semver_bump",
        "description": "Recommend major/minor/patch bump and compute next SemVer string.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_source": {"type": "string"},
                "new_source": {"type": "string"},
                "current_version": {"type": "string", "default": "1.0.0"},
            },
            "required": ["old_source", "new_source"],
        },
    },
    {
        "name": "check_backward_compat",
        "description": "Return a CI-friendly pass/fail backward-compatibility verdict.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_source": {"type": "string"},
                "new_source": {"type": "string"},
            },
            "required": ["old_source", "new_source"],
        },
    },
    {
        "name": "format_api_changelog",
        "description": "Render Markdown release notes summarizing API additions and breaking shifts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_source": {"type": "string"},
                "new_source": {"type": "string"},
                "current_version": {"type": "string", "default": "1.0.0"},
            },
            "required": ["old_source", "new_source"],
        },
    },
]


def _extract_dunder_all(tree: ast.Module) -> set[str] | None:
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id == "__all__":
                    if isinstance(node.value, (ast.List, ast.Tuple, ast.Set)):
                        names = {
                            elt.value for elt in node.value.elts
                            if isinstance(elt, ast.Constant) and isinstance(elt.value, str)
                        }
                        return names
    return None


def _sig_info(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> dict[str, Any]:
    args = fn.args
    pos_only = [a.arg for a in args.posonlyargs]
    regular = [a.arg for a in args.args]
    kw_only = [a.arg for a in args.kwonlyargs]
    all_pos = pos_only + regular
    default_offset = len(all_pos) - len(args.defaults)
    params: list[dict[str, Any]] = []
    for idx, pname in enumerate(all_pos):
        kind = "positional_only" if idx < len(pos_only) else "positional_or_keyword"
        has_default = idx >= default_offset
        default_val = ast.unparse(args.defaults[idx - default_offset]) if has_default else None
        params.append({"name": pname, "kind": kind, "has_default": has_default, "default": default_val})
    for idx, pname in enumerate(kw_only):
        kw_def = args.kw_defaults[idx]
        has_default = kw_def is not None
        params.append({
            "name": pname,
            "kind": "keyword_only",
            "has_default": has_default,
            "default": ast.unparse(kw_def) if kw_def is not None else None,
        })
    return {
        "is_async": isinstance(fn, ast.AsyncFunctionDef),
        "params": params,
        "has_vararg": args.vararg is not None,
        "has_kwarg": args.kwarg is not None,
        "return_annotation": ast.unparse(fn.returns) if fn.returns is not None else None,
    }


def extract_api_surface(source: str) -> dict[str, Any]:
    if not isinstance(source, str):
        raise ValueError("source must be a string")
    tree = ast.parse(source)
    explicit_all = _extract_dunder_all(tree)

    def is_public(name: str) -> bool:
        if explicit_all is not None:
            return name in explicit_all
        return not name.startswith("_")

    functions: dict[str, dict[str, Any]] = {}
    classes: dict[str, dict[str, Any]] = {}
    constants: list[str] = []

    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and is_public(node.name):
            functions[node.name] = _sig_info(node)
        elif isinstance(node, ast.ClassDef) and is_public(node.name):
            methods: dict[str, dict[str, Any]] = {}
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    if item.name == "__init__" or not item.name.startswith("_"):
                        methods[item.name] = _sig_info(item)
            classes[node.name] = {
                "bases": [ast.unparse(b) for b in node.bases],
                "methods": methods,
            }
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id != "__all__" and is_public(target.id):
                    constants.append(target.id)
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and is_public(node.target.id):
            constants.append(node.target.id)

    return {
        "uses_dunder_all": explicit_all is not None,
        "functions": functions,
        "classes": classes,
        "constants": sorted(set(constants)),
    }


def _diff_sig(symbol: str, old_sig: dict[str, Any], new_sig: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    breaking: list[dict[str, Any]] = []
    compatible: list[dict[str, Any]] = []
    if old_sig["is_async"] != new_sig["is_async"]:
        breaking.append({
            "kind": "async_changed",
            "symbol": symbol,
            "detail": f"is_async changed {old_sig['is_async']} -> {new_sig['is_async']}",
        })
    old_params = {p["name"]: (idx, p) for idx, p in enumerate(old_sig["params"])}
    new_params = {p["name"]: (idx, p) for idx, p in enumerate(new_sig["params"])}
    for pname, (old_idx, op) in old_params.items():
        if pname not in new_params:
            if not new_sig["has_kwarg"]:
                breaking.append({"kind": "param_removed", "symbol": symbol, "detail": f"Parameter '{pname}' removed."})
            continue
        new_idx, np = new_params[pname]
        if op["kind"] != "keyword_only" and np["kind"] == "keyword_only":
            breaking.append({"kind": "param_made_kwonly", "symbol": symbol, "detail": f"Parameter '{pname}' became keyword-only."})
        elif op["kind"] == "positional_or_keyword" and np["kind"] == "positional_only":
            breaking.append({"kind": "param_made_posonly", "symbol": symbol, "detail": f"Parameter '{pname}' became positional-only."})
        elif op["kind"] != "keyword_only" and np["kind"] != "keyword_only" and old_idx != new_idx:
            breaking.append({"kind": "param_reordered", "symbol": symbol, "detail": f"Parameter '{pname}' moved {old_idx} -> {new_idx}."})
        if op["has_default"] and not np["has_default"]:
            breaking.append({"kind": "default_removed", "symbol": symbol, "detail": f"Default removed from '{pname}'."})
        elif op["has_default"] and np["has_default"] and op["default"] != np["default"]:
            compatible.append({"kind": "default_changed", "symbol": symbol, "detail": f"Default for '{pname}' changed {op['default']} -> {np['default']}."})
    for pname, (_, np) in new_params.items():
        if pname not in old_params:
            if np["has_default"]:
                compatible.append({"kind": "optional_param_added", "symbol": symbol, "detail": f"Optional parameter '{pname}' added."})
            else:
                breaking.append({"kind": "required_param_added", "symbol": symbol, "detail": f"Required parameter '{pname}' added."})
    return breaking, compatible


def diff_api_surfaces(old_source: str, new_source: str) -> dict[str, Any]:
    old_api = extract_api_surface(old_source)
    new_api = extract_api_surface(new_source)
    breaking: list[dict[str, Any]] = []
    compatible: list[dict[str, Any]] = []

    for fname in sorted(set(old_api["functions"]) - set(new_api["functions"])):
        breaking.append({"kind": "function_removed", "symbol": fname, "detail": f"Public function '{fname}' removed."})
    for fname in sorted(set(new_api["functions"]) - set(old_api["functions"])):
        compatible.append({"kind": "function_added", "symbol": fname, "detail": f"Public function '{fname}' added."})
    for fname in sorted(set(old_api["functions"]) & set(new_api["functions"])):
        br, cm = _diff_sig(fname, old_api["functions"][fname], new_api["functions"][fname])
        breaking.extend(br)
        compatible.extend(cm)

    for cname in sorted(set(old_api["classes"]) - set(new_api["classes"])):
        breaking.append({"kind": "class_removed", "symbol": cname, "detail": f"Public class '{cname}' removed."})
    for cname in sorted(set(new_api["classes"]) - set(old_api["classes"])):
        compatible.append({"kind": "class_added", "symbol": cname, "detail": f"Public class '{cname}' added."})
    for cname in sorted(set(old_api["classes"]) & set(new_api["classes"])):
        old_m = old_api["classes"][cname]["methods"]
        new_m = new_api["classes"][cname]["methods"]
        for mname in sorted(set(old_m) - set(new_m)):
            breaking.append({"kind": "method_removed", "symbol": f"{cname}.{mname}", "detail": f"Method '{cname}.{mname}' removed."})
        for mname in sorted(set(new_m) - set(old_m)):
            compatible.append({"kind": "method_added", "symbol": f"{cname}.{mname}", "detail": f"Method '{cname}.{mname}' added."})
        for mname in sorted(set(old_m) & set(new_m)):
            br, cm = _diff_sig(f"{cname}.{mname}", old_m[mname], new_m[mname])
            breaking.extend(br)
            compatible.extend(cm)

    old_c = set(old_api["constants"])
    new_c = set(new_api["constants"])
    for const in sorted(old_c - new_c):
        breaking.append({"kind": "constant_removed", "symbol": const, "detail": f"Public constant '{const}' removed."})
    for const in sorted(new_c - old_c):
        compatible.append({"kind": "constant_added", "symbol": const, "detail": f"Public constant '{const}' added."})

    return {
        "breaking_count": len(breaking),
        "compatible_count": len(compatible),
        "breaking": breaking,
        "compatible": compatible,
    }


def recommend_semver_bump(old_source: str, new_source: str, current_version: str = "1.0.0") -> dict[str, Any]:
    diff = diff_api_surfaces(old_source, new_source)
    m = _SEMVER_RE.match(str(current_version).strip())
    if not m:
        raise ValueError("current_version must match X.Y.Z SemVer format")
    major, minor, patch = int(m.group("major")), int(m.group("minor")), int(m.group("patch"))
    if diff["breaking_count"] > 0:
        bump = "major"
        next_ver = f"{major + 1}.0.0"
    elif diff["compatible_count"] > 0:
        bump = "minor"
        next_ver = f"{major}.{minor + 1}.0"
    else:
        bump = "patch"
        next_ver = f"{major}.{minor}.{patch + 1}"
    return {
        "current_version": current_version,
        "bump": bump,
        "next_version": next_ver,
        "breaking_count": diff["breaking_count"],
        "compatible_count": diff["compatible_count"],
        "diff": diff,
    }


def check_backward_compat(old_source: str, new_source: str) -> dict[str, Any]:
    diff = diff_api_surfaces(old_source, new_source)
    return {
        "backward_compatible": diff["breaking_count"] == 0,
        "breaking_count": diff["breaking_count"],
        "breaking_symbols": sorted({item["symbol"] for item in diff["breaking"]}),
    }


def format_api_changelog(old_source: str, new_source: str, current_version: str = "1.0.0") -> dict[str, Any]:
    rec = recommend_semver_bump(old_source, new_source, current_version)
    lines = [
        f"## API Diff ({rec['current_version']} -> {rec['next_version']}, {rec['bump'].upper()})",
        "",
    ]
    if rec["diff"]["breaking"]:
        lines.append("### Breaking Changes")
        for item in rec["diff"]["breaking"]:
            lines.append(f"- `{item['symbol']}` ({item['kind']}): {item['detail']}")
        lines.append("")
    if rec["diff"]["compatible"]:
        lines.append("### Compatible Changes")
        for item in rec["diff"]["compatible"]:
            lines.append(f"- `{item['symbol']}` ({item['kind']}): {item['detail']}")
        lines.append("")
    if not rec["diff"]["breaking"] and not rec["diff"]["compatible"]:
        lines.append("No public API surface changes detected.")
    return {
        "bump": rec["bump"],
        "next_version": rec["next_version"],
        "markdown": "\n".join(lines).strip(),
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    params = args or {}
    try:
        if name == "extract_api_surface":
            result = extract_api_surface(source=params["source"])
        elif name == "diff_api_surfaces":
            result = diff_api_surfaces(old_source=params["old_source"], new_source=params["new_source"])
        elif name == "recommend_semver_bump":
            result = recommend_semver_bump(
                old_source=params["old_source"],
                new_source=params["new_source"],
                current_version=str(params.get("current_version", "1.0.0")),
            )
        elif name == "check_backward_compat":
            result = check_backward_compat(old_source=params["old_source"], new_source=params["new_source"])
        elif name == "format_api_changelog":
            result = format_api_changelog(
                old_source=params["old_source"],
                new_source=params["new_source"],
                current_version=str(params.get("current_version", "1.0.0")),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, ValueError, TypeError, SyntaxError) as err:
        return {"ok": False, "error": str(err)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Python AST API Diff Checker CLI")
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
