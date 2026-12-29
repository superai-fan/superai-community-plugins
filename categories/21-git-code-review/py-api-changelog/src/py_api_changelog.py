"""Python AST Public-API Release Notes Gen (py-api-changelog).

Pure Python 3.12 stdlib static analyzer using ast.parse only:
- Public package API surface extractor (functions, classes, methods, deprecation cues)
- Snapshot differ into Added / Changed / Deprecated / Removed buckets
- Keep-a-Changelog Markdown API release-notes generator with SemVer hint
- Migration risk checklist summarizer
"""

from __future__ import annotations

import argparse
import ast
import json
from typing import Any

PLUGIN_ID = "superai-py-api-changelog"


def _signature_str(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> str:
    prefix = "async def" if isinstance(fn, ast.AsyncFunctionDef) else "def"
    args_str = ast.unparse(fn.args)
    ret_str = f" -> {ast.unparse(fn.returns)}" if fn.returns is not None else ""
    return f"{prefix} {fn.name}({args_str}){ret_str}"


def _is_deprecated(node: ast.AST) -> bool:
    doc = (ast.get_docstring(node) or "").lower()
    if "deprecated" in doc:
        return True
    for dec in getattr(node, "decorator_list", []):
        dec_src = ast.unparse(dec).lower()
        if "deprecated" in dec_src:
            return True
    return False


def extract_package_surface(modules: dict[str, str]) -> dict[str, Any]:
    """Extract public API symbols, signatures, and deprecation markers across modules."""
    if not isinstance(modules, dict) or not modules:
        raise ValueError("'modules' must be a non-empty mapping of path -> Python source.")

    symbols: dict[str, dict[str, Any]] = {}
    for path in sorted(modules):
        src = str(modules[path])
        try:
            tree = ast.parse(src, filename=path)
        except SyntaxError as exc:
            raise ValueError(f"Syntax error in '{path}' at line {exc.lineno}: {exc.msg}") from exc

        for stmt in tree.body:
            if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)) and not stmt.name.startswith("_"):
                key = f"{path}::{stmt.name}"
                symbols[key] = {
                    "module": path,
                    "symbol": stmt.name,
                    "kind": "function",
                    "signature": _signature_str(stmt),
                    "deprecated": _is_deprecated(stmt),
                }
            elif isinstance(stmt, ast.ClassDef) and not stmt.name.startswith("_"):
                key = f"{path}::{stmt.name}"
                bases = [ast.unparse(b) for b in stmt.bases]
                symbols[key] = {
                    "module": path,
                    "symbol": stmt.name,
                    "kind": "class",
                    "signature": f"class {stmt.name}({', '.join(bases)})" if bases else f"class {stmt.name}",
                    "deprecated": _is_deprecated(stmt),
                }
                for member in stmt.body:
                    if isinstance(member, (ast.FunctionDef, ast.AsyncFunctionDef)) and not member.name.startswith("_"):
                        mkey = f"{path}::{stmt.name}.{member.name}"
                        symbols[mkey] = {
                            "module": path,
                            "symbol": f"{stmt.name}.{member.name}",
                            "kind": "method",
                            "signature": _signature_str(member),
                            "deprecated": _is_deprecated(member),
                        }

    return {
        "module_count": len(modules),
        "symbol_count": len(symbols),
        "symbols": symbols,
    }


def diff_package_apis(
    old_modules: dict[str, str],
    new_modules: dict[str, str],
) -> dict[str, Any]:
    """Compare two Python package snapshots into Added/Changed/Deprecated/Removed lists."""
    old_surf = extract_package_surface(old_modules)["symbols"]
    new_surf = extract_package_surface(new_modules)["symbols"]

    added: list[dict[str, Any]] = []
    changed: list[dict[str, Any]] = []
    deprecated: list[dict[str, Any]] = []
    removed: list[dict[str, Any]] = []

    for key in sorted(new_surf):
        if key not in old_surf:
            added.append(new_surf[key])
            if new_surf[key]["deprecated"]:
                deprecated.append(new_surf[key])
        else:
            o = old_surf[key]
            n = new_surf[key]
            if o["signature"] != n["signature"]:
                changed.append(
                    {
                        "module": n["module"],
                        "symbol": n["symbol"],
                        "kind": n["kind"],
                        "old_signature": o["signature"],
                        "new_signature": n["signature"],
                    }
                )
            if not o["deprecated"] and n["deprecated"]:
                deprecated.append(n)

    for key in sorted(old_surf):
        if key not in new_surf:
            removed.append(old_surf[key])

    if removed or changed:
        recommended_bump = "major"
    elif added or deprecated:
        recommended_bump = "minor"
    else:
        recommended_bump = "patch"

    return {
        "recommended_bump": recommended_bump,
        "counts": {
            "added": len(added),
            "changed": len(changed),
            "deprecated": len(deprecated),
            "removed": len(removed),
        },
        "added": added,
        "changed": changed,
        "deprecated": deprecated,
        "removed": removed,
    }


def generate_api_release_notes(
    old_modules: dict[str, str],
    new_modules: dict[str, str],
    version: str = "Unreleased",
) -> dict[str, Any]:
    """Render structured Keep-a-Changelog Markdown API release notes."""
    diff = diff_package_apis(old_modules, new_modules)
    lines = [
        f"## [{version}] API Changes (Recommended bump: `{diff['recommended_bump']}`)",
        "",
    ]

    if diff["added"]:
        lines.append("### Added")
        for item in diff["added"]:
            lines.append(f"- `{item['module']}`: `{item['signature']}`")
        lines.append("")
    if diff["changed"]:
        lines.append("### Changed")
        for item in diff["changed"]:
            lines.append(f"- `{item['module']}` `{item['symbol']}`: `{item['old_signature']}` -> `{item['new_signature']}`")
        lines.append("")
    if diff["deprecated"]:
        lines.append("### Deprecated")
        for item in diff["deprecated"]:
            lines.append(f"- `{item['module']}`: `{item['symbol']}`")
        lines.append("")
    if diff["removed"]:
        lines.append("### Removed")
        for item in diff["removed"]:
            lines.append(f"- `{item['module']}`: `{item['symbol']}`")
        lines.append("")

    if not any(diff["counts"].values()):
        lines.append("No public API surface changes detected.")

    return {
        "version": version,
        "diff": diff,
        "markdown": "\n".join(lines).strip() + "\n",
    }


def summarize_migration_risk(
    old_modules: dict[str, str],
    new_modules: dict[str, str],
) -> dict[str, Any]:
    """Summarize breaking API counts and generate migration checklist items."""
    diff = diff_package_apis(old_modules, new_modules)
    checklist: list[str] = []
    if diff["removed"]:
        checklist.append(f"Update callers of {len(diff['removed'])} removed public symbol(s).")
    if diff["changed"]:
        checklist.append(f"Audit {len(diff['changed'])} changed function/class signature(s).")
    if diff["deprecated"]:
        checklist.append(f"Plan migration off {len(diff['deprecated'])} newly deprecated symbol(s).")
    if not checklist:
        checklist.append("Drop-in compatible upgrade; no caller migration required.")

    breaking = len(diff["removed"]) + len(diff["changed"])
    risk = "high" if breaking >= 3 else ("medium" if breaking >= 1 else "low")
    return {
        "risk_level": risk,
        "breaking_count": breaking,
        "recommended_bump": diff["recommended_bump"],
        "migration_checklist": checklist,
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "extract_package_surface",
        "description": "Extract public functions, classes, methods, and deprecation markers via AST.",
        "inputSchema": {
            "type": "object",
            "properties": {"modules": {"type": "object"}},
            "required": ["modules"],
        },
    },
    {
        "name": "diff_package_apis",
        "description": "Diff two Python package snapshots into Added/Changed/Deprecated/Removed buckets.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_modules": {"type": "object"},
                "new_modules": {"type": "object"},
            },
            "required": ["old_modules", "new_modules"],
        },
    },
    {
        "name": "generate_api_release_notes",
        "description": "Render Keep-a-Changelog Markdown API release notes with SemVer hint.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_modules": {"type": "object"},
                "new_modules": {"type": "object"},
                "version": {"type": "string", "default": "Unreleased"},
            },
            "required": ["old_modules", "new_modules"],
        },
    },
    {
        "name": "summarize_migration_risk",
        "description": "Summarize breaking API surface count and migration checklist items.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_modules": {"type": "object"},
                "new_modules": {"type": "object"},
            },
            "required": ["old_modules", "new_modules"],
        },
    },
]


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")

    if name == "extract_package_surface":
        return extract_package_surface(modules=args["modules"])
    if name == "diff_package_apis":
        return diff_package_apis(old_modules=args["old_modules"], new_modules=args["new_modules"])
    if name == "generate_api_release_notes":
        return generate_api_release_notes(
            old_modules=args["old_modules"],
            new_modules=args["new_modules"],
            version=str(args.get("version", "Unreleased")),
        )
    if name == "summarize_migration_risk":
        return summarize_migration_risk(old_modules=args["old_modules"], new_modules=args["new_modules"])
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool / --args."""
    parser = argparse.ArgumentParser(description="Python AST Public-API Release Notes Gen MCP plugin")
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
