"""PEP 8 & isort Import Grouping Validator (py-import-sorter).

Pure Python 3.12 stdlib static analyzer using ast.parse and sys.stdlib_module_names:
- Top-level import classifier (future / stdlib / third_party / local)
- Group-order, alphabetical-order, and duplicate import validator
- Canonical deduplicated PEP 8 / isort import block formatter
- Markdown import audit report renderer
"""

from __future__ import annotations

import argparse
import ast
import json
import sys
from typing import Any

PLUGIN_ID = "superai-py-import-sorter"

_GROUP_ORDER = ("future", "stdlib", "third_party", "local")
_GROUP_RANK = {g: idx for idx, g in enumerate(_GROUP_ORDER)}
_STDLIB_NAMES: frozenset[str] = getattr(sys, "stdlib_module_names", frozenset())


def _parse_source(source: str, filename: str = "<input>") -> ast.Module:
    if not isinstance(source, str):
        raise ValueError("'source' must be a Python source string.")
    try:
        return ast.parse(source, filename=filename)
    except SyntaxError as exc:
        raise ValueError(f"Syntax error in '{filename}' at line {exc.lineno}: {exc.msg}") from exc


def _classify_module(mod_name: str, level: int, local_packages: set[str]) -> str:
    if level > 0:
        return "local"
    if mod_name == "__future__":
        return "future"
    top = mod_name.split(".", 1)[0]
    if top.lower() in local_packages:
        return "local"
    if top in _STDLIB_NAMES or top.lower() in _STDLIB_NAMES:
        return "stdlib"
    return "third_party"


def _extract_top_imports(tree: ast.Module, local_packages: set[str]) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for stmt in tree.body:
        if isinstance(stmt, ast.Import):
            for alias in stmt.names:
                grp = _classify_module(alias.name, 0, local_packages)
                rendered = f"import {alias.name}" + (f" as {alias.asname}" if alias.asname else "")
                items.append(
                    {
                        "line": stmt.lineno,
                        "group": grp,
                        "kind": "import",
                        "module": alias.name,
                        "level": 0,
                        "name": "",
                        "asname": alias.asname or "",
                        "rendered": rendered,
                    }
                )
        elif isinstance(stmt, ast.ImportFrom):
            mod = stmt.module or ""
            dots = "." * stmt.level
            grp = _classify_module(mod, stmt.level, local_packages)
            for alias in stmt.names:
                rendered = f"from {dots}{mod} import {alias.name}" + (f" as {alias.asname}" if alias.asname else "")
                items.append(
                    {
                        "line": stmt.lineno,
                        "group": grp,
                        "kind": "from",
                        "module": mod,
                        "level": stmt.level,
                        "name": alias.name,
                        "asname": alias.asname or "",
                        "rendered": rendered,
                    }
                )
    return items


def classify_imports(
    source: str,
    local_packages: list[str] | None = None,
    filename: str = "<input>",
) -> dict[str, Any]:
    """Classify top-level Python imports into future, stdlib, third_party, and local groups."""
    tree = _parse_source(source, filename=filename)
    locals_set = {p.strip().lower() for p in (local_packages or []) if p.strip()}
    items = _extract_top_imports(tree, locals_set)

    grouped: dict[str, list[str]] = {g: [] for g in _GROUP_ORDER}
    for item in items:
        grouped[item["group"]].append(item["rendered"])

    return {
        "filename": filename,
        "import_count": len(items),
        "groups": grouped,
        "imports": items,
    }


def validate_import_order(
    source: str,
    local_packages: list[str] | None = None,
    filename: str = "<input>",
) -> dict[str, Any]:
    """Check top-level imports for group order, alphabetical sorting, and duplicates."""
    tree = _parse_source(source, filename=filename)
    locals_set = {p.strip().lower() for p in (local_packages or []) if p.strip()}
    items = _extract_top_imports(tree, locals_set)
    findings: list[dict[str, Any]] = []

    seen_rendered: dict[str, int] = {}
    prev_rank = -1
    prev_sort_key: tuple[int, str, str] | None = None
    prev_grp = ""

    for item in items:
        rend = item["rendered"]
        if rend in seen_rendered:
            findings.append(
                {
                    "line": item["line"],
                    "rule": "duplicate_import",
                    "severity": "warning",
                    "detail": f"Duplicate import '{rend}' (first seen on line {seen_rendered[rend]}).",
                }
            )
        else:
            seen_rendered[rend] = item["line"]

        rank = _GROUP_RANK[item["group"]]
        if rank < prev_rank:
            findings.append(
                {
                    "line": item["line"],
                    "rule": "wrong_group_order",
                    "severity": "error",
                    "detail": f"'{item['group']}' import appears after '{prev_grp}' group.",
                }
            )
        elif rank == prev_rank:
            kind_rank = 0 if item["kind"] == "import" else 1
            cur_key = (kind_rank, item["module"].lower(), item["name"].lower())
            if prev_sort_key is not None and cur_key < prev_sort_key:
                findings.append(
                    {
                        "line": item["line"],
                        "rule": "unsorted_within_group",
                        "severity": "warning",
                        "detail": f"Import '{rend}' is out of alphabetical order inside '{item['group']}' group.",
                    }
                )
            prev_sort_key = cur_key
        else:
            kind_rank = 0 if item["kind"] == "import" else 1
            prev_sort_key = (kind_rank, item["module"].lower(), item["name"].lower())

        if rank >= prev_rank:
            prev_rank = rank
            prev_grp = item["group"]

    err_count = sum(1 for f in findings if f["severity"] == "error")
    warn_count = sum(1 for f in findings if f["severity"] == "warning")
    return {
        "filename": filename,
        "import_count": len(items),
        "valid": len(findings) == 0,
        "error_count": err_count,
        "warning_count": warn_count,
        "findings": findings,
    }


def format_sorted_imports(
    source: str,
    local_packages: list[str] | None = None,
    filename: str = "<input>",
) -> dict[str, Any]:
    """Generate a deduplicated, canonically ordered PEP 8 / isort import block."""
    tree = _parse_source(source, filename=filename)
    locals_set = {p.strip().lower() for p in (local_packages or []) if p.strip()}
    items = _extract_top_imports(tree, locals_set)

    buckets: dict[str, list[dict[str, Any]]] = {g: [] for g in _GROUP_ORDER}
    seen: set[str] = set()
    for item in items:
        if item["rendered"] in seen:
            continue
        seen.add(item["rendered"])
        buckets[item["group"]].append(item)

    blocks: list[str] = []
    for grp in _GROUP_ORDER:
        entries = buckets[grp]
        if not entries:
            continue
        entries.sort(key=lambda e: (0 if e["kind"] == "import" else 1, e["level"], e["module"].lower(), e["name"].lower()))
        blocks.append("\n".join(e["rendered"] for e in entries))

    formatted = ("\n\n".join(blocks) + "\n") if blocks else ""
    return {
        "filename": filename,
        "group_count": len(blocks),
        "unique_import_count": len(seen),
        "formatted_imports": formatted,
    }


def render_import_audit_report(
    source: str,
    local_packages: list[str] | None = None,
    filename: str = "<input>",
) -> dict[str, Any]:
    """Render a Markdown audit report comparing current imports with canonical ordering."""
    val = validate_import_order(source, local_packages=local_packages, filename=filename)
    fmt = format_sorted_imports(source, local_packages=local_packages, filename=filename)
    status = "PASS" if val["valid"] else "NEEDS_SORTING"

    lines = [
        f"## Import Order Audit: `{filename}` — `{status}`",
        "",
        f"- **Imports**: {val['import_count']} | **Errors**: {val['error_count']} | **Warnings**: {val['warning_count']}",
    ]
    if val["findings"]:
        lines.extend(["", "### Issues"])
        for f in val["findings"]:
            lines.append(f"- [{f['severity'].upper()}] L{f['line']} (`{f['rule']}`): {f['detail']}")
    if fmt["formatted_imports"]:
        lines.extend(["", "### Canonical Import Block", "```python", fmt["formatted_imports"].rstrip(), "```"])

    return {
        "validation": val,
        "formatted": fmt,
        "markdown": "\n".join(lines) + "\n",
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "classify_imports",
        "description": "Classify top-level Python imports into future, stdlib, third_party, and local groups.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "local_packages": {"type": "array", "items": {"type": "string"}},
                "filename": {"type": "string", "default": "<input>"},
            },
            "required": ["source"],
        },
    },
    {
        "name": "validate_import_order",
        "description": "Check PEP 8 / isort group order, alphabetical sorting, and duplicate imports.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "local_packages": {"type": "array", "items": {"type": "string"}},
                "filename": {"type": "string", "default": "<input>"},
            },
            "required": ["source"],
        },
    },
    {
        "name": "format_sorted_imports",
        "description": "Generate a deduplicated canonically sorted import header block.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "local_packages": {"type": "array", "items": {"type": "string"}},
                "filename": {"type": "string", "default": "<input>"},
            },
            "required": ["source"],
        },
    },
    {
        "name": "render_import_audit_report",
        "description": "Render a Markdown import-order audit report with canonical replacement block.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "local_packages": {"type": "array", "items": {"type": "string"}},
                "filename": {"type": "string", "default": "<input>"},
            },
            "required": ["source"],
        },
    },
]


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")

    filename = str(args.get("filename", "<input>"))
    local_pkgs = args.get("local_packages")
    if name == "classify_imports":
        return classify_imports(source=args["source"], local_packages=local_pkgs, filename=filename)
    if name == "validate_import_order":
        return validate_import_order(source=args["source"], local_packages=local_pkgs, filename=filename)
    if name == "format_sorted_imports":
        return format_sorted_imports(source=args["source"], local_packages=local_pkgs, filename=filename)
    if name == "render_import_audit_report":
        return render_import_audit_report(source=args["source"], local_packages=local_pkgs, filename=filename)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool / --args."""
    parser = argparse.ArgumentParser(description="PEP 8 & isort Import Grouping Validator MCP plugin")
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
