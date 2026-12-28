"""Pure-stdlib AST-aware Python import sorter and __all__ consistency verifier."""

from __future__ import annotations

import argparse
import ast
import json
import sys
from collections import Counter, defaultdict
from typing import Any

PLUGIN_ID = "superai-py-import-sort-kit"

_STDLIB_NAMES: frozenset[str] = frozenset(getattr(sys, "stdlib_module_names", frozenset()))
_GROUP_ORDER: tuple[str, ...] = ("future", "stdlib", "third_party", "first_party")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "classify_imports",
        "description": "Classify top-level Python imports into future, stdlib, third_party, and first_party groups.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "first_party": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["source"],
        },
    },
    {
        "name": "sort_imports",
        "description": "Sort and deduplicate top-level Python imports into canonical PEP 8 / isort groups.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "first_party": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["source"],
        },
    },
    {
        "name": "audit_import_hygiene",
        "description": "Detect wildcard, duplicate, unused, and out-of-order imports in Python source.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "first_party": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["source"],
        },
    },
    {
        "name": "verify_dunder_all",
        "description": "Verify __all__ exports against defined and imported module-level symbols.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
            },
            "required": ["source"],
        },
    },
    {
        "name": "check_sort_needed",
        "description": "Check whether a Python source file's imports match canonical sorted order.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "first_party": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["source"],
        },
    },
]


def _parse(source: str) -> ast.Module:
    if not isinstance(source, str):
        raise ValueError("source must be a string")
    try:
        return ast.parse(source)
    except SyntaxError as exc:
        raise ValueError(f"SyntaxError at line {exc.lineno}: {exc.msg}") from exc


def _classify_module(module: str, is_relative: bool, first_party: set[str]) -> str:
    if module == "__future__":
        return "future"
    if is_relative:
        return "first_party"
    top = module.split(".", 1)[0]
    if top in first_party:
        return "first_party"
    if top in _STDLIB_NAMES:
        return "stdlib"
    return "third_party"


def _top_level_import_nodes(tree: ast.Module) -> list[ast.Import | ast.ImportFrom]:
    return [stmt for stmt in tree.body if isinstance(stmt, (ast.Import, ast.ImportFrom))]


def _format_alias(alias: ast.alias) -> str:
    return f"{alias.name} as {alias.asname}" if alias.asname else alias.name


def classify_imports(source: str, first_party: list[str] | None = None) -> dict[str, Any]:
    """Group top-level imports into future, stdlib, third_party, and first_party."""
    tree = _parse(source)
    fp_set = {p.split(".", 1)[0].strip() for p in (first_party or []) if isinstance(p, str) and p.strip()}
    groups: dict[str, list[dict[str, Any]]] = {g: [] for g in _GROUP_ORDER}

    for node in _top_level_import_nodes(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                grp = _classify_module(alias.name, False, fp_set)
                groups[grp].append({
                    "kind": "import",
                    "module": alias.name,
                    "name": None,
                    "asname": alias.asname,
                    "line": node.lineno,
                })
        else:
            is_rel = node.level > 0
            mod = ("." * node.level) + (node.module or "")
            grp = _classify_module(node.module or "", is_rel, fp_set)
            for alias in node.names:
                groups[grp].append({
                    "kind": "from",
                    "module": mod,
                    "name": alias.name,
                    "asname": alias.asname,
                    "line": node.lineno,
                })

    return {
        "counts": {g: len(groups[g]) for g in _GROUP_ORDER},
        "total": sum(len(v) for v in groups.values()),
        "groups": groups,
    }


def _build_sorted_groups(tree: ast.Module, fp_set: set[str]) -> tuple[list[str], int]:
    plain_imports: dict[str, set[str]] = {g: set() for g in _GROUP_ORDER}
    from_imports: dict[str, dict[str, set[str]]] = {g: defaultdict(set) for g in _GROUP_ORDER}
    seen_entries = 0
    unique_keys: set[tuple[str, str, str, str]] = set()

    for node in _top_level_import_nodes(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                seen_entries += 1
                grp = _classify_module(alias.name, False, fp_set)
                formatted = _format_alias(alias)
                plain_imports[grp].add(formatted)
                unique_keys.add(("import", alias.name, "", alias.asname or ""))
        else:
            is_rel = node.level > 0
            mod = ("." * node.level) + (node.module or "")
            grp = _classify_module(node.module or "", is_rel, fp_set)
            for alias in node.names:
                seen_entries += 1
                formatted = _format_alias(alias)
                from_imports[grp][mod].add(formatted)
                unique_keys.add(("from", mod, alias.name, alias.asname or ""))

    sections: list[str] = []
    for grp in _GROUP_ORDER:
        lines: list[str] = []
        for entry in sorted(plain_imports[grp], key=lambda s: s.lower()):
            lines.append(f"import {entry}")
        for mod in sorted(from_imports[grp], key=lambda s: (s.startswith("."), s.lower())):
            names = sorted(from_imports[grp][mod], key=lambda s: s.lower())
            lines.append(f"from {mod} import {', '.join(names)}")
        if lines:
            sections.append("\n".join(lines))

    duplicates_removed = max(0, seen_entries - len(unique_keys))
    return sections, duplicates_removed


def sort_imports(source: str, first_party: list[str] | None = None) -> dict[str, Any]:
    """Return a deterministically sorted, deduplicated PEP 8 import block."""
    tree = _parse(source)
    fp_set = {p.split(".", 1)[0].strip() for p in (first_party or []) if isinstance(p, str) and p.strip()}
    sections, dup_removed = _build_sorted_groups(tree, fp_set)
    sorted_block = "\n\n".join(sections)
    return {
        "group_count": len(sections),
        "duplicates_removed": dup_removed,
        "sorted_block": sorted_block,
    }


def _extract_dunder_all(tree: ast.Module) -> tuple[bool, list[str]]:
    for stmt in tree.body:
        if isinstance(stmt, ast.Assign):
            if any(isinstance(t, ast.Name) and t.id == "__all__" for t in stmt.targets):
                if isinstance(stmt.value, (ast.List, ast.Tuple, ast.Set)):
                    names = [
                        e.value for e in stmt.value.elts
                        if isinstance(e, ast.Constant) and isinstance(e.value, str)
                    ]
                    return True, names
    return False, []


def verify_dunder_all(source: str) -> dict[str, Any]:
    """Check __all__ exports against module-level definitions and imports."""
    tree = _parse(source)
    has_all, all_names = _extract_dunder_all(tree)
    defined: set[str] = set()
    imported: set[str] = set()

    for stmt in tree.body:
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            defined.add(stmt.name)
        elif isinstance(stmt, ast.Assign):
            for tgt in stmt.targets:
                if isinstance(tgt, ast.Name) and tgt.id != "__all__":
                    defined.add(tgt.id)
        elif isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
            defined.add(stmt.target.id)
        elif isinstance(stmt, ast.Import):
            for alias in stmt.names:
                imported.add(alias.asname or alias.name.split(".", 1)[0])
        elif isinstance(stmt, ast.ImportFrom):
            for alias in stmt.names:
                if alias.name != "*":
                    imported.add(alias.asname or alias.name)

    available = defined | imported
    public_defs = sorted(n for n in defined if not n.startswith("_"))
    if not has_all:
        return {
            "has_dunder_all": False,
            "consistent": True,
            "missing_definitions": [],
            "duplicates": [],
            "suggested_all": public_defs,
        }

    counts = Counter(all_names)
    duplicates = sorted(name for name, cnt in counts.items() if cnt > 1)
    missing_defs = sorted(name for name in set(all_names) if name not in available)
    unlisted_public = sorted(n for n in public_defs if n not in set(all_names))
    return {
        "has_dunder_all": True,
        "consistent": len(duplicates) == 0 and len(missing_defs) == 0,
        "declared_count": len(all_names),
        "duplicates": duplicates,
        "missing_definitions": missing_defs,
        "unlisted_public_definitions": unlisted_public,
        "suggested_all": sorted(set(public_defs) | (set(all_names) & available)),
    }


def _current_import_text(source: str, tree: ast.Module) -> str:
    nodes = _top_level_import_nodes(tree)
    if not nodes:
        return ""
    lines = source.splitlines()
    first_ln = nodes[0].lineno - 1
    last_ln = (nodes[-1].end_lineno or nodes[-1].lineno)
    return "\n".join(lines[first_ln:last_ln]).strip()


def check_sort_needed(source: str, first_party: list[str] | None = None) -> dict[str, Any]:
    """Compare current top-level import block against canonical sorted output."""
    tree = _parse(source)
    fp_set = {p.split(".", 1)[0].strip() for p in (first_party or []) if isinstance(p, str) and p.strip()}
    sections, dup_removed = _build_sorted_groups(tree, fp_set)
    expected = "\n\n".join(sections).strip()
    current = _current_import_text(source, tree).strip()
    return {
        "needs_sort": current != expected,
        "duplicates_removed": dup_removed,
        "current_block": current,
        "expected_block": expected,
    }


def audit_import_hygiene(source: str, first_party: list[str] | None = None) -> dict[str, Any]:
    """Audit Python source for wildcard, duplicate, unused, and unsorted imports."""
    tree = _parse(source)
    has_all, all_names = _extract_dunder_all(tree)
    exported = set(all_names) if has_all else set()
    issues: list[dict[str, Any]] = []
    seen: dict[tuple[str, str, str], int] = {}
    bound_names: dict[str, int] = {}
    used_names: set[str] = set()

    for node in tree.body:
        if isinstance(node, ast.If) and isinstance(node.test, ast.Name) and node.test.id == "TYPE_CHECKING":
            continue
        for sub in ast.walk(node):
            if isinstance(sub, ast.Name) and isinstance(sub.ctx, ast.Load):
                used_names.add(sub.id)

    for node in _top_level_import_nodes(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                key = ("import", alias.name, alias.asname or "")
                if key in seen:
                    issues.append({"code": "IMP001", "line": node.lineno, "severity": "low", "message": f"Duplicate import '{alias.name}' (first at line {seen[key]})"})
                else:
                    seen[key] = node.lineno
                bound = alias.asname or alias.name.split(".", 1)[0]
                bound_names[bound] = node.lineno
        else:
            mod = ("." * node.level) + (node.module or "")
            for alias in node.names:
                if alias.name == "*":
                    issues.append({"code": "IMP002", "line": node.lineno, "severity": "high", "message": f"Wildcard import from '{mod}'"})
                    continue
                if node.module == "__future__":
                    continue
                key = ("from", mod, f"{alias.name}:{alias.asname or ''}")
                if key in seen:
                    issues.append({"code": "IMP001", "line": node.lineno, "severity": "low", "message": f"Duplicate import '{alias.name}' from '{mod}'"})
                else:
                    seen[key] = node.lineno
                bound = alias.asname or alias.name
                bound_names[bound] = node.lineno

    for name, lineno in sorted(bound_names.items(), key=lambda kv: kv[1]):
        if name not in used_names and name not in exported and not name.startswith("_"):
            issues.append({"code": "IMP003", "line": lineno, "severity": "medium", "message": f"Unused import binding '{name}'"})

    sort_state = check_sort_needed(source, first_party=first_party)
    if sort_state["needs_sort"]:
        issues.append({"code": "IMP004", "line": 1, "severity": "low", "message": "Top-level imports are not in canonical PEP 8 order"})

    return {
        "clean": len(issues) == 0,
        "issue_count": len(issues),
        "needs_sort": sort_state["needs_sort"],
        "issues": issues,
    }


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    payload = args if args is not None else {}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "args must be an object"}
    try:
        if name == "classify_imports":
            result = classify_imports(payload["source"], first_party=payload.get("first_party"))
        elif name == "sort_imports":
            result = sort_imports(payload["source"], first_party=payload.get("first_party"))
        elif name == "audit_import_hygiene":
            result = audit_import_hygiene(payload["source"], first_party=payload.get("first_party"))
        elif name == "verify_dunder_all":
            result = verify_dunder_all(payload["source"])
        elif name == "check_sort_needed":
            result = check_sort_needed(payload["source"], first_party=payload.get("first_party"))
        else:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Offline Python import sorter and __all__ verifier")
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
