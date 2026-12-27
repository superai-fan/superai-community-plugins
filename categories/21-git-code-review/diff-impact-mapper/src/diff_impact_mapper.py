"""Diff Symbol & Test Impact Mapper (diff-impact-mapper).

Pure Python 3.12 stdlib implementation using ast.parse only:
- Unified diff hunk-to-line-range parser
- Python AST symbol-span mapper (functions, methods, classes)
- Forward and reverse module import dependency graph builder
- Transitive blast-radius analysis and minimal pytest target selector
"""

from __future__ import annotations

import argparse
import ast
from collections import deque
import json
import re
from typing import Any

PLUGIN_ID = "superai-diff-impact-mapper"

_DIFF_HEADER = r"^diff --git a/(.+) b/(.+)$"
_HUNK_HEADER = r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@"


def _norm_path(path: str) -> str:
    cleaned = str(path).replace("\\", "/").strip()
    if cleaned.startswith(("a/", "b/")):
        cleaned = cleaned[2:]
    while cleaned.startswith("./"):
        cleaned = cleaned[2:]
    return cleaned.lstrip("/")


def _module_name_from_path(path: str) -> str:
    norm = _norm_path(path)
    if norm.endswith("/__init__.py"):
        norm = norm[:-12]
    elif norm.endswith(".py"):
        norm = norm[:-3]
    return norm.replace("/", ".")


def _is_test_file(path: str) -> bool:
    norm = _norm_path(path).lower()
    base = norm.rsplit("/", 1)[-1]
    return base.startswith("test_") or base.endswith("_test.py") or norm.startswith("tests/") or "/tests/" in norm


def _parse_changed_lines(diff_text: str) -> dict[str, list[tuple[int, int]]]:
    if not isinstance(diff_text, str) or not diff_text.strip():
        raise ValueError("'diff_text' must be a non-empty unified diff string.")
    ranges: dict[str, list[tuple[int, int]]] = {}
    cur_path: str | None = None
    for line in diff_text.replace("\r\n", "\n").split("\n"):
        gm = re.match(_DIFF_HEADER, line)
        if gm:
            cur_path = _norm_path(gm.group(2))
            ranges.setdefault(cur_path, [])
            continue
        if line.startswith("+++ ") and line[4:].strip() != "/dev/null":
            cur_path = _norm_path(line[4:])
            ranges.setdefault(cur_path, [])
            continue
        if cur_path and line.startswith("@@ "):
            hm = re.match(_HUNK_HEADER, line)
            if hm:
                start = int(hm.group(1))
                length = int(hm.group(2) or "1")
                end = start + max(length, 1) - 1
                ranges[cur_path].append((start, end))
    return ranges


def _symbol_spans(source: str) -> list[dict[str, Any]]:
    tree = ast.parse(source)
    spans: list[dict[str, Any]] = []

    def visit(node: ast.AST, prefix: str) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.ClassDef):
                qual = f"{prefix}{child.name}"
                spans.append(
                    {
                        "name": qual,
                        "kind": "class",
                        "start": child.lineno,
                        "end": getattr(child, "end_lineno", child.lineno) or child.lineno,
                    }
                )
                visit(child, f"{qual}.")
            elif isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                qual = f"{prefix}{child.name}"
                spans.append(
                    {
                        "name": qual,
                        "kind": "method" if prefix else "function",
                        "start": child.lineno,
                        "end": getattr(child, "end_lineno", child.lineno) or child.lineno,
                    }
                )
                visit(child, f"{qual}.")

    visit(tree, "")
    return spans


def map_diff_symbols(diff_text: str, modules: dict[str, str]) -> dict[str, Any]:
    """Map changed unified-diff line ranges onto enclosing Python AST symbols."""
    if not isinstance(modules, dict):
        raise ValueError("'modules' must be a mapping of path -> Python source string.")

    norm_modules = {_norm_path(k): v for k, v in modules.items()}
    changed_ranges = _parse_changed_lines(diff_text)
    file_impacts: list[dict[str, Any]] = []
    all_symbols: list[str] = []

    for fpath in sorted(changed_ranges):
        hunks = changed_ranges[fpath]
        src = norm_modules.get(fpath)
        if src is None or not fpath.endswith(".py"):
            file_impacts.append({"path": fpath, "hunks": hunks, "symbols": [], "source_provided": src is not None})
            continue
        try:
            spans = _symbol_spans(src)
        except SyntaxError as exc:
            raise ValueError(f"Syntax error in '{fpath}' at line {exc.lineno}: {exc.msg}") from exc

        hit: list[dict[str, Any]] = []
        seen_names: set[str] = set()
        for start, end in hunks:
            for sp in spans:
                if sp["start"] <= end and sp["end"] >= start:
                    if sp["name"] not in seen_names:
                        seen_names.add(sp["name"])
                        hit.append({"name": sp["name"], "kind": sp["kind"], "lines": [sp["start"], sp["end"]]})
                        all_symbols.append(f"{fpath}:{sp['name']}")
        file_impacts.append({"path": fpath, "hunks": hunks, "symbols": hit, "source_provided": True})

    return {
        "changed_files": sorted(changed_ranges.keys()),
        "changed_symbol_count": len(all_symbols),
        "changed_symbols": all_symbols,
        "files": file_impacts,
    }


def _extract_imports(source: str, path: str) -> set[str]:
    tree = ast.parse(source)
    imports: set[str] = set()
    pkg_parts = _module_name_from_path(path).split(".")[:-1]

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imports.add(alias.name)
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            if node.level > 0:
                trim = node.level - 1
                prefix = pkg_parts[: len(pkg_parts) - trim] if trim <= len(pkg_parts) else []
                full_base = ".".join(prefix + ([base] if base else []))
            else:
                full_base = base
            if full_base:
                imports.add(full_base)
            for alias in node.names:
                if alias.name != "*":
                    imports.add(f"{full_base}.{alias.name}" if full_base else alias.name)
    return imports


def build_import_graph(modules: dict[str, str]) -> dict[str, Any]:
    """Build forward and reverse internal Python import graphs from module sources."""
    if not isinstance(modules, dict) or not modules:
        raise ValueError("'modules' must be a non-empty mapping of path -> Python source string.")

    norm_modules = {_norm_path(k): v for k, v in modules.items()}
    mod_to_path: dict[str, str] = {}
    for fpath in norm_modules:
        mod_to_path[_module_name_from_path(fpath)] = fpath

    forward: dict[str, list[str]] = {p: [] for p in sorted(norm_modules)}
    reverse: dict[str, list[str]] = {p: [] for p in sorted(norm_modules)}

    for fpath, src in sorted(norm_modules.items()):
        try:
            raw_imports = _extract_imports(src, fpath)
        except SyntaxError as exc:
            raise ValueError(f"Syntax error in '{fpath}' at line {exc.lineno}: {exc.msg}") from exc
        targets: set[str] = set()
        for imp in raw_imports:
            target = mod_to_path.get(imp)
            if target is None and "." in imp:
                parent = imp.rsplit(".", 1)[0]
                target = mod_to_path.get(parent)
            if target and target != fpath:
                targets.add(target)
        forward[fpath] = sorted(targets)
        for tgt in targets:
            reverse[tgt].append(fpath)

    for key in reverse:
        reverse[key] = sorted(set(reverse[key]))

    edge_count = sum(len(v) for v in forward.values())
    return {
        "module_count": len(norm_modules),
        "edge_count": edge_count,
        "forward": forward,
        "reverse": reverse,
    }


def select_impacted_tests(
    diff_text: str,
    modules: dict[str, str],
    max_depth: int = 8,
) -> dict[str, Any]:
    """Trace reverse imports from diffed files to select minimal affected pytest targets."""
    if max_depth < 0:
        raise ValueError("'max_depth' must be >= 0.")

    changed_ranges = _parse_changed_lines(diff_text)
    changed_files = sorted(changed_ranges.keys())
    graph = build_import_graph(modules)
    reverse = graph["reverse"]

    distances: dict[str, int] = {}
    queue: deque[tuple[str, int]] = deque()
    for fpath in changed_files:
        distances[fpath] = 0
        queue.append((fpath, 0))

    while queue:
        cur, depth = queue.popleft()
        if depth >= max_depth:
            continue
        for dependent in reverse.get(cur, []):
            if dependent not in distances:
                distances[dependent] = depth + 1
                queue.append((dependent, depth + 1))

    impacted_modules = sorted(p for p in distances if not _is_test_file(p))
    impacted_tests = sorted(p for p in distances if _is_test_file(p))
    direct_tests = sorted(p for p, d in distances.items() if _is_test_file(p) and d <= 1)
    total_tests = sum(1 for p in graph["reverse"] if _is_test_file(p))

    savings_pct = round(((total_tests - len(impacted_tests)) / total_tests) * 100.0, 1) if total_tests > 0 else 0.0
    pytest_cmd = f"pytest {' '.join(impacted_tests)}" if impacted_tests else "pytest -q"

    return {
        "changed_files": changed_files,
        "impacted_modules": impacted_modules,
        "impacted_tests": impacted_tests,
        "direct_tests": direct_tests,
        "total_known_tests": total_tests,
        "test_reduction_pct": max(0.0, savings_pct),
        "recommended_command": pytest_cmd,
        "hop_distances": {p: distances[p] for p in sorted(distances)},
    }


def generate_impact_summary(
    diff_text: str,
    modules: dict[str, str],
    max_depth: int = 8,
) -> dict[str, Any]:
    """Generate a combined symbol and test-impact Markdown summary."""
    sym = map_diff_symbols(diff_text, modules)
    tests = select_impacted_tests(diff_text, modules, max_depth=max_depth)

    lines = [
        "## Diff Impact Summary",
        "",
        f"- **Changed Files**: {len(tests['changed_files'])}",
        f"- **Changed Symbols**: {sym['changed_symbol_count']}",
        f"- **Impacted Modules**: {len(tests['impacted_modules'])}",
        f"- **Impacted Tests**: {len(tests['impacted_tests'])} / {tests['total_known_tests']} (reduction: {tests['test_reduction_pct']}%)",
        f"- **Recommended Command**: `{tests['recommended_command']}`",
        "",
    ]
    if sym["changed_symbols"]:
        lines.append("### Changed Symbols")
        for sname in sym["changed_symbols"]:
            lines.append(f"- `{sname}`")
        lines.append("")
    if tests["impacted_tests"]:
        lines.append("### Selected Test Targets")
        for tpath in tests["impacted_tests"]:
            lines.append(f"- `{tpath}` (distance={tests['hop_distances'][tpath]})")
        lines.append("")

    return {
        "symbols": sym,
        "tests": tests,
        "markdown": "\n".join(lines).strip() + "\n",
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "map_diff_symbols",
        "description": "Map unified diff line hunks onto enclosing Python AST functions, methods, and classes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "diff_text": {"type": "string"},
                "modules": {"type": "object"},
            },
            "required": ["diff_text", "modules"],
        },
    },
    {
        "name": "build_import_graph",
        "description": "Build forward and reverse internal Python import graphs from module source code.",
        "inputSchema": {
            "type": "object",
            "properties": {"modules": {"type": "object"}},
            "required": ["modules"],
        },
    },
    {
        "name": "select_impacted_tests",
        "description": "Traverse reverse imports from diffed files to pick minimal affected pytest targets.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "diff_text": {"type": "string"},
                "modules": {"type": "object"},
                "max_depth": {"type": "integer", "default": 8},
            },
            "required": ["diff_text", "modules"],
        },
    },
    {
        "name": "generate_impact_summary",
        "description": "Generate a Markdown impact report with changed symbols, blast radius, and pytest command.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "diff_text": {"type": "string"},
                "modules": {"type": "object"},
                "max_depth": {"type": "integer", "default": 8},
            },
            "required": ["diff_text", "modules"],
        },
    },
]


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")

    if name == "map_diff_symbols":
        return map_diff_symbols(diff_text=args["diff_text"], modules=args["modules"])
    if name == "build_import_graph":
        return build_import_graph(modules=args["modules"])
    if name == "select_impacted_tests":
        return select_impacted_tests(
            diff_text=args["diff_text"],
            modules=args["modules"],
            max_depth=int(args.get("max_depth", 8)),
        )
    if name == "generate_impact_summary":
        return generate_impact_summary(
            diff_text=args["diff_text"],
            modules=args["modules"],
            max_depth=int(args.get("max_depth", 8)),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool / --args."""
    parser = argparse.ArgumentParser(description="Diff Symbol & Test Impact Mapper MCP plugin")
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
