"""Python Public API Breaking-Change Detector (api-break-detector).

Pure Python 3.12 stdlib static analyzer using ast.parse only:
- Public API surface extraction honoring __all__ and underscore visibility
- Function/method signature diffing (renamed/reordered args, removed defaults,
  added required args, async change, annotation changes)
- Class base and method compatibility analysis
- SemVer bump recommendation and Markdown compatibility report builder
"""

from __future__ import annotations

import argparse
import ast
import json
from typing import Any

PLUGIN_ID = "superai-api-break-detector"


def _parse_module(source: str, label: str = "<module>") -> ast.Module:
    if not isinstance(source, str):
        raise ValueError(f"'{label}' must be a Python source string.")
    try:
        return ast.parse(source, filename=label)
    except SyntaxError as exc:
        raise ValueError(f"Syntax error in {label} at line {exc.lineno}: {exc.msg}") from exc


def _unparse_safe(node: ast.AST | None) -> str | None:
    if node is None:
        return None
    try:
        return ast.unparse(node)
    except ValueError:
        return type(node).__name__


def _extract_dunder_all(tree: ast.Module) -> list[str] | None:
    for stmt in tree.body:
        if isinstance(stmt, ast.Assign):
            for target in stmt.targets:
                if isinstance(target, ast.Name) and target.id == "__all__":
                    if isinstance(stmt.value, (ast.List, ast.Tuple, ast.Set)):
                        items: list[str] = []
                        for elt in stmt.value.elts:
                            if isinstance(elt, ast.Constant) and isinstance(elt.value, str):
                                items.append(elt.value)
                        return items
    return None


def _extract_signature(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> dict[str, Any]:
    args = fn.args
    pos_args = list(args.posonlyargs) + list(args.args)
    num_pos_defaults = len(args.defaults)
    first_default_idx = len(pos_args) - num_pos_defaults

    params: list[dict[str, Any]] = []
    for idx, arg in enumerate(pos_args):
        has_default = idx >= first_default_idx
        default_expr = _unparse_safe(args.defaults[idx - first_default_idx]) if has_default else None
        kind = "positional_only" if idx < len(args.posonlyargs) else "positional_or_keyword"
        params.append(
            {
                "name": arg.arg,
                "kind": kind,
                "annotation": _unparse_safe(arg.annotation),
                "has_default": has_default,
                "default": default_expr,
            }
        )

    for arg, kw_def in zip(args.kwonlyargs, args.kw_defaults):
        params.append(
            {
                "name": arg.arg,
                "kind": "keyword_only",
                "annotation": _unparse_safe(arg.annotation),
                "has_default": kw_def is not None,
                "default": _unparse_safe(kw_def) if kw_def is not None else None,
            }
        )

    return {
        "name": fn.name,
        "is_async": isinstance(fn, ast.AsyncFunctionDef),
        "params": params,
        "has_vararg": args.vararg is not None,
        "has_kwarg": args.kwarg is not None,
        "returns": _unparse_safe(fn.returns),
        "lineno": fn.lineno,
    }


def extract_public_api(source: str, module_name: str = "<module>") -> dict[str, Any]:
    """Extract the public API surface of a Python module source string."""
    tree = _parse_module(source, label=module_name)
    explicit_all = _extract_dunder_all(tree)
    allowed_set = set(explicit_all) if explicit_all is not None else None

    def is_public(sym: str) -> bool:
        if allowed_set is not None:
            return sym in allowed_set
        return not sym.startswith("_")

    functions: dict[str, dict[str, Any]] = {}
    classes: dict[str, dict[str, Any]] = {}
    constants: dict[str, dict[str, Any]] = {}

    for stmt in tree.body:
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)) and is_public(stmt.name):
            functions[stmt.name] = _extract_signature(stmt)
        elif isinstance(stmt, ast.ClassDef) and is_public(stmt.name):
            methods: dict[str, dict[str, Any]] = {}
            for member in stmt.body:
                if isinstance(member, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    if member.name == "__init__" or not member.name.startswith("_"):
                        methods[member.name] = _extract_signature(member)
            classes[stmt.name] = {
                "name": stmt.name,
                "bases": [_unparse_safe(b) or "" for b in stmt.bases],
                "methods": methods,
                "lineno": stmt.lineno,
            }
        elif isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
            name = stmt.target.id
            if is_public(name):
                constants[name] = {
                    "name": name,
                    "annotation": _unparse_safe(stmt.annotation),
                    "value": _unparse_safe(stmt.value),
                }
        elif isinstance(stmt, ast.Assign):
            for target in stmt.targets:
                if isinstance(target, ast.Name) and is_public(target.id) and target.id != "__all__":
                    constants[target.id] = {
                        "name": target.id,
                        "annotation": None,
                        "value": _unparse_safe(stmt.value),
                    }

    return {
        "module": module_name,
        "has_dunder_all": explicit_all is not None,
        "functions": functions,
        "classes": classes,
        "constants": constants,
        "symbol_count": len(functions) + len(classes) + len(constants),
    }


def _diff_callable(
    symbol: str,
    old_sig: dict[str, Any],
    new_sig: dict[str, Any],
    changes: list[dict[str, str]],
) -> None:
    if old_sig["is_async"] != new_sig["is_async"]:
        changes.append(
            {
                "kind": "async_changed",
                "severity": "breaking",
                "symbol": symbol,
                "detail": f"Changed async flag from {old_sig['is_async']} to {new_sig['is_async']}.",
            }
        )

    old_params = old_sig["params"]
    new_params = new_sig["params"]
    old_pos = [p for p in old_params if p["kind"] != "keyword_only"]
    new_pos = [p for p in new_params if p["kind"] != "keyword_only"]

    old_by_name = {p["name"]: p for p in old_params}
    new_by_name = {p["name"]: p for p in new_params}

    for idx, old_p in enumerate(old_pos):
        if idx < len(new_pos) and new_pos[idx]["name"] != old_p["name"]:
            if old_p["name"] in new_by_name:
                changes.append(
                    {
                        "kind": "parameter_reordered",
                        "severity": "breaking",
                        "symbol": symbol,
                        "detail": f"Positional parameter '{old_p['name']}' moved from index {idx}.",
                    }
                )
            else:
                changes.append(
                    {
                        "kind": "parameter_renamed_or_removed",
                        "severity": "breaking",
                        "symbol": symbol,
                        "detail": f"Parameter '{old_p['name']}' at index {idx} replaced by '{new_pos[idx]['name']}'.",
                    }
                )

    for name, old_p in old_by_name.items():
        if name not in new_by_name:
            if not any(c["symbol"] == symbol and c["kind"] == "parameter_renamed_or_removed" and name in c["detail"] for c in changes):
                changes.append(
                    {
                        "kind": "parameter_removed",
                        "severity": "breaking",
                        "symbol": symbol,
                        "detail": f"Parameter '{name}' was removed.",
                    }
                )
            continue
        new_p = new_by_name[name]
        if old_p["has_default"] and not new_p["has_default"]:
            changes.append(
                {
                    "kind": "default_removed",
                    "severity": "breaking",
                    "symbol": symbol,
                    "detail": f"Default value removed from parameter '{name}'.",
                }
            )
        elif old_p["has_default"] and new_p["has_default"] and old_p["default"] != new_p["default"]:
            changes.append(
                {
                    "kind": "default_changed",
                    "severity": "minor",
                    "symbol": symbol,
                    "detail": f"Default for '{name}' changed from {old_p['default']} to {new_p['default']}.",
                }
            )
        if old_p["annotation"] != new_p["annotation"] and old_p["annotation"] is not None:
            changes.append(
                {
                    "kind": "annotation_changed",
                    "severity": "breaking",
                    "symbol": symbol,
                    "detail": f"Type annotation for '{name}' changed from {old_p['annotation']} to {new_p['annotation']}.",
                }
            )

    for name, new_p in new_by_name.items():
        if name in old_by_name:
            continue
        if not new_p["has_default"]:
            changes.append(
                {
                    "kind": "required_parameter_added",
                    "severity": "breaking",
                    "symbol": symbol,
                    "detail": f"New required parameter '{name}' added.",
                }
            )
        else:
            changes.append(
                {
                    "kind": "optional_parameter_added",
                    "severity": "minor",
                    "symbol": symbol,
                    "detail": f"New optional parameter '{name}' added (default={new_p['default']}).",
                }
            )

    if old_sig["has_vararg"] and not new_sig["has_vararg"]:
        changes.append(
            {
                "kind": "vararg_removed",
                "severity": "breaking",
                "symbol": symbol,
                "detail": "Removed *args support.",
            }
        )
    if old_sig["has_kwarg"] and not new_sig["has_kwarg"]:
        changes.append(
            {
                "kind": "kwarg_removed",
                "severity": "breaking",
                "symbol": symbol,
                "detail": "Removed **kwargs support.",
            }
        )
    if old_sig["returns"] != new_sig["returns"] and old_sig["returns"] is not None:
        changes.append(
            {
                "kind": "return_annotation_changed",
                "severity": "breaking",
                "symbol": symbol,
                "detail": f"Return annotation changed from {old_sig['returns']} to {new_sig['returns']}.",
            }
        )


def compare_api_snapshots(
    old_source: str,
    new_source: str,
    module_name: str = "<module>",
) -> dict[str, Any]:
    """Compare two Python module source strings and classify public API changes."""
    old_api = extract_public_api(old_source, module_name=f"{module_name}:old")
    new_api = extract_public_api(new_source, module_name=f"{module_name}:new")
    changes: list[dict[str, str]] = []

    for fname in sorted(old_api["functions"]):
        if fname not in new_api["functions"]:
            changes.append(
                {
                    "kind": "function_removed",
                    "severity": "breaking",
                    "symbol": fname,
                    "detail": f"Public function '{fname}' was removed.",
                }
            )
        else:
            _diff_callable(fname, old_api["functions"][fname], new_api["functions"][fname], changes)
    for fname in sorted(new_api["functions"]):
        if fname not in old_api["functions"]:
            changes.append(
                {
                    "kind": "function_added",
                    "severity": "minor",
                    "symbol": fname,
                    "detail": f"Public function '{fname}' was added.",
                }
            )

    for cname in sorted(old_api["classes"]):
        if cname not in new_api["classes"]:
            changes.append(
                {
                    "kind": "class_removed",
                    "severity": "breaking",
                    "symbol": cname,
                    "detail": f"Public class '{cname}' was removed.",
                }
            )
            continue
        old_cls = old_api["classes"][cname]
        new_cls = new_api["classes"][cname]
        if old_cls["bases"] != new_cls["bases"]:
            changes.append(
                {
                    "kind": "bases_changed",
                    "severity": "breaking",
                    "symbol": cname,
                    "detail": f"Class bases changed from {old_cls['bases']} to {new_cls['bases']}.",
                }
            )
        for mname in sorted(old_cls["methods"]):
            if mname not in new_cls["methods"]:
                changes.append(
                    {
                        "kind": "method_removed",
                        "severity": "breaking",
                        "symbol": f"{cname}.{mname}",
                        "detail": f"Method '{cname}.{mname}' was removed.",
                    }
                )
            else:
                _diff_callable(f"{cname}.{mname}", old_cls["methods"][mname], new_cls["methods"][mname], changes)
        for mname in sorted(new_cls["methods"]):
            if mname not in old_cls["methods"]:
                changes.append(
                    {
                        "kind": "method_added",
                        "severity": "minor",
                        "symbol": f"{cname}.{mname}",
                        "detail": f"Method '{cname}.{mname}' was added.",
                    }
                )
    for cname in sorted(new_api["classes"]):
        if cname not in old_api["classes"]:
            changes.append(
                {
                    "kind": "class_added",
                    "severity": "minor",
                    "symbol": cname,
                    "detail": f"Public class '{cname}' was added.",
                }
            )

    for kname in sorted(old_api["constants"]):
        if kname not in new_api["constants"]:
            changes.append(
                {
                    "kind": "constant_removed",
                    "severity": "breaking",
                    "symbol": kname,
                    "detail": f"Public constant '{kname}' was removed.",
                }
            )
        elif old_api["constants"][kname]["annotation"] != new_api["constants"][kname]["annotation"]:
            if old_api["constants"][kname]["annotation"] is not None:
                changes.append(
                    {
                        "kind": "constant_type_changed",
                        "severity": "breaking",
                        "symbol": kname,
                        "detail": f"Constant '{kname}' type changed from {old_api['constants'][kname]['annotation']} to {new_api['constants'][kname]['annotation']}.",
                    }
                )
    for kname in sorted(new_api["constants"]):
        if kname not in old_api["constants"]:
            changes.append(
                {
                    "kind": "constant_added",
                    "severity": "minor",
                    "symbol": kname,
                    "detail": f"Public constant '{kname}' was added.",
                }
            )

    breaking_count = sum(1 for c in changes if c["severity"] == "breaking")
    minor_count = sum(1 for c in changes if c["severity"] == "minor")
    return {
        "module": module_name,
        "has_breaking_changes": breaking_count > 0,
        "breaking_count": breaking_count,
        "minor_count": minor_count,
        "total_changes": len(changes),
        "changes": changes,
    }


def recommend_semver_bump(
    old_source: str,
    new_source: str,
    module_name: str = "<module>",
) -> dict[str, Any]:
    """Recommend a SemVer bump level based on public API snapshot diff."""
    diff = compare_api_snapshots(old_source, new_source, module_name=module_name)
    if diff["breaking_count"] > 0:
        bump = "major"
        rationale = f"{diff['breaking_count']} breaking public API change(s) detected."
    elif diff["minor_count"] > 0:
        bump = "minor"
        rationale = f"{diff['minor_count']} backward-compatible API addition(s)/default change(s)."
    elif old_source.strip() != new_source.strip():
        bump = "patch"
        rationale = "Implementation changed without modifying the public API surface."
    else:
        bump = "none"
        rationale = "No source or API changes detected."

    return {
        "module": module_name,
        "recommended_bump": bump,
        "rationale": rationale,
        "breaking_count": diff["breaking_count"],
        "minor_count": diff["minor_count"],
        "diff": diff,
    }


def render_api_diff_report(
    old_source: str,
    new_source: str,
    module_name: str = "<module>",
) -> dict[str, Any]:
    """Render a Markdown compatibility report comparing two Python module snapshots."""
    rec = recommend_semver_bump(old_source, new_source, module_name=module_name)
    diff = rec["diff"]
    lines = [
        f"## API Compatibility Report: `{module_name}`",
        "",
        f"- **Recommended SemVer Bump**: `{rec['recommended_bump']}`",
        f"- **Rationale**: {rec['rationale']}",
        f"- **Breaking Changes**: {diff['breaking_count']} | **Minor Changes**: {diff['minor_count']}",
        "",
    ]
    breaking = [c for c in diff["changes"] if c["severity"] == "breaking"]
    minor = [c for c in diff["changes"] if c["severity"] == "minor"]
    if breaking:
        lines.append("### Breaking Changes")
        for item in breaking:
            lines.append(f"- `{item['symbol']}` (`{item['kind']}`): {item['detail']}")
        lines.append("")
    if minor:
        lines.append("### Backward-Compatible Changes")
        for item in minor:
            lines.append(f"- `{item['symbol']}` (`{item['kind']}`): {item['detail']}")
        lines.append("")
    return {
        "recommendation": rec,
        "markdown": "\n".join(lines).strip() + "\n",
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_public_api",
        "description": "Extract public functions, classes, methods, signatures, and constants from Python source.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "module_name": {"type": "string", "default": "<module>"},
            },
            "required": ["source"],
        },
    },
    {
        "name": "compare_api_snapshots",
        "description": "AST-compare two Python module snapshots to detect breaking and minor public API changes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_source": {"type": "string"},
                "new_source": {"type": "string"},
                "module_name": {"type": "string", "default": "<module>"},
            },
            "required": ["old_source", "new_source"],
        },
    },
    {
        "name": "recommend_semver_bump",
        "description": "Recommend a SemVer bump (major/minor/patch/none) from two Python module snapshots.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_source": {"type": "string"},
                "new_source": {"type": "string"},
                "module_name": {"type": "string", "default": "<module>"},
            },
            "required": ["old_source", "new_source"],
        },
    },
    {
        "name": "render_api_diff_report",
        "description": "Render a Markdown public API compatibility report and SemVer recommendation.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_source": {"type": "string"},
                "new_source": {"type": "string"},
                "module_name": {"type": "string", "default": "<module>"},
            },
            "required": ["old_source", "new_source"],
        },
    },
]


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")

    if name == "extract_public_api":
        return extract_public_api(
            source=args["source"],
            module_name=str(args.get("module_name", "<module>")),
        )
    if name == "compare_api_snapshots":
        return compare_api_snapshots(
            old_source=args["old_source"],
            new_source=args["new_source"],
            module_name=str(args.get("module_name", "<module>")),
        )
    if name == "recommend_semver_bump":
        return recommend_semver_bump(
            old_source=args["old_source"],
            new_source=args["new_source"],
            module_name=str(args.get("module_name", "<module>")),
        )
    if name == "render_api_diff_report":
        return render_api_diff_report(
            old_source=args["old_source"],
            new_source=args["new_source"],
            module_name=str(args.get("module_name", "<module>")),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool / --args."""
    parser = argparse.ArgumentParser(description="Python Public API Breaking-Change Detector MCP plugin")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON string of tool arguments.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>.")
    parsed_args = json.loads(ns.args)
    result = handle_tool_call(ns.tool, parsed_args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
