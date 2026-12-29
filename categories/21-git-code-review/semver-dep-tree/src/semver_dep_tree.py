"""Transitive Dependency Tree & Diamond QA (semver-dep-tree).

Pure Python 3.12 stdlib implementation providing:
- Transitive dependency graph traversal with depth and cycle detection
- Diamond SemVer version-conflict detector (major mismatch / pinned divergence)
- Upgrade-path convergence advisor
- ASCII tree and Markdown dependency QA report renderer
"""

from __future__ import annotations

import argparse
import json
import re
from typing import Any

PLUGIN_ID = "superai-semver-dep-tree"

_VER_RE = r"^[v^~>=<]*(\d+)(?:\.(\d+))?(?:\.(\d+))?"


def _parse_ver_tuple(spec: str) -> tuple[int, int, int] | None:
    m = re.match(_VER_RE, str(spec).strip())
    if not m:
        return None
    return (int(m.group(1)), int(m.group(2) or "0"), int(m.group(3) or "0"))


def _validate_graph(graph: dict[str, dict[str, str]], roots: list[str] | None) -> list[str]:
    if not isinstance(graph, dict) or not graph:
        raise ValueError("'graph' must be a non-empty mapping of pkg -> {dep: version_spec}.")
    if roots is None:
        all_deps = {d for deps in graph.values() if isinstance(deps, dict) for d in deps}
        inferred = sorted(p for p in graph if p not in all_deps)
        return inferred if inferred else [sorted(graph.keys())[0]]
    if not isinstance(roots, list) or not roots:
        raise ValueError("'roots' must be a non-empty list of root package names.")
    return [str(r).strip() for r in roots if str(r).strip()]


def resolve_dep_tree(
    graph: dict[str, dict[str, str]],
    roots: list[str] | None = None,
) -> dict[str, Any]:
    """Traverse transitive dependency graph computing max depth, unique nodes, and cycles."""
    root_list = _validate_graph(graph, roots)
    visited_all: set[str] = set()
    cycles: list[list[str]] = []
    max_depth = 0
    edge_count = 0

    def dfs(node: str, path: list[str], depth: int) -> None:
        nonlocal max_depth, edge_count
        max_depth = max(max_depth, depth)
        visited_all.add(node)
        deps = graph.get(node) or {}
        for dep in sorted(deps.keys()):
            edge_count += 1
            if dep in path:
                cyc = path[path.index(dep) :] + [dep]
                if cyc not in cycles:
                    cycles.append(cyc)
                continue
            dfs(dep, path + [dep], depth + 1)

    for r in root_list:
        dfs(r, [r], 0)

    return {
        "roots": root_list,
        "unique_packages": len(visited_all),
        "edge_count": edge_count,
        "max_depth": max_depth,
        "has_cycles": bool(cycles),
        "cycle_count": len(cycles),
        "cycles": cycles,
        "packages": sorted(visited_all),
    }


def detect_diamond_conflicts(
    graph: dict[str, dict[str, str]],
    roots: list[str] | None = None,
) -> dict[str, Any]:
    """Find shared transitive dependencies required at conflicting versions."""
    root_list = _validate_graph(graph, roots)
    requirements: dict[str, list[dict[str, str]]] = {}

    def walk(node: str, seen_path: set[str]) -> None:
        deps = graph.get(node) or {}
        for dep, spec in sorted(deps.items()):
            requirements.setdefault(dep, []).append({"required_by": node, "spec": str(spec).strip()})
            if dep not in seen_path and dep in graph:
                walk(dep, seen_path | {dep})

    for r in root_list:
        walk(r, {r})

    conflicts: list[dict[str, Any]] = []
    for pkg in sorted(requirements):
        reqs = requirements[pkg]
        distinct_specs = sorted({r["spec"] for r in reqs})
        if len(distinct_specs) <= 1:
            continue
        parsed_vers = [_parse_ver_tuple(s) for s in distinct_specs]
        majors = {v[0] for v in parsed_vers if v is not None}
        if len(majors) > 1:
            severity = "major_conflict"
        else:
            severity = "minor_divergence"
        conflicts.append(
            {
                "package": pkg,
                "severity": severity,
                "distinct_specs": distinct_specs,
                "major_versions": sorted(majors),
                "requirers": reqs,
            }
        )

    conflicts.sort(key=lambda c: (0 if c["severity"] == "major_conflict" else 1, c["package"]))
    major_count = sum(1 for c in conflicts if c["severity"] == "major_conflict")
    return {
        "has_conflicts": bool(conflicts),
        "conflict_count": len(conflicts),
        "major_conflict_count": major_count,
        "conflicts": conflicts,
    }


def suggest_upgrade_paths(
    graph: dict[str, dict[str, str]],
    roots: list[str] | None = None,
) -> dict[str, Any]:
    """Recommend target version convergence actions for conflicting dependencies."""
    det = detect_diamond_conflicts(graph, roots=roots)
    suggestions: list[dict[str, Any]] = []

    for conflict in det["conflicts"]:
        parsed = [v for v in (_parse_ver_tuple(s) for s in conflict["distinct_specs"]) if v is not None]
        if parsed:
            highest = max(parsed)
            target_ver = f"{highest[0]}.{highest[1]}.{highest[2]}"
        else:
            target_ver = conflict["distinct_specs"][-1]

        to_upgrade = [
            {"package": r["required_by"], "current_spec": r["spec"], "target_spec": f">={target_ver}"}
            for r in conflict["requirers"]
            if _parse_ver_tuple(r["spec"]) != _parse_ver_tuple(target_ver)
        ]
        suggestions.append(
            {
                "dependency": conflict["package"],
                "severity": conflict["severity"],
                "recommended_version": target_ver,
                "upgrade_requirers": to_upgrade,
            }
        )

    return {
        "suggestion_count": len(suggestions),
        "suggestions": suggestions,
    }


def _ascii_tree(graph: dict[str, dict[str, str]], node: str, prefix: str, seen: set[str], lines: list[str]) -> None:
    deps = sorted((graph.get(node) or {}).items())
    for idx, (dep, spec) in enumerate(deps):
        connector = "└── " if idx == len(deps) - 1 else "├── "
        tag = f"{dep}@{spec}"
        if dep in seen:
            lines.append(f"{prefix}{connector}{tag} (cycle)")
            continue
        lines.append(f"{prefix}{connector}{tag}")
        extension = "    " if idx == len(deps) - 1 else "│   "
        if dep in graph:
            _ascii_tree(graph, dep, prefix + extension, seen | {dep}, lines)


def render_dep_tree_report(
    graph: dict[str, dict[str, str]],
    roots: list[str] | None = None,
) -> dict[str, Any]:
    """Render a Markdown report with ASCII dependency tree and conflict summary."""
    tree = resolve_dep_tree(graph, roots=roots)
    conflicts = detect_diamond_conflicts(graph, roots=roots)
    upgrades = suggest_upgrade_paths(graph, roots=roots)

    ascii_lines: list[str] = []
    for r in tree["roots"]:
        ascii_lines.append(r)
        _ascii_tree(graph, r, "", {r}, ascii_lines)

    status = "CLEAN" if (not conflicts["has_conflicts"] and not tree["has_cycles"]) else "ATTENTION"
    lines = [
        f"## Dependency Tree QA — `{status}`",
        "",
        f"- **Unique Packages**: {tree['unique_packages']} | **Max Depth**: {tree['max_depth']} | **Cycles**: {tree['cycle_count']}",
        f"- **Diamond Conflicts**: {conflicts['conflict_count']} (major: {conflicts['major_conflict_count']})",
        "",
        "```text",
        "\n".join(ascii_lines),
        "```",
    ]
    if upgrades["suggestions"]:
        lines.extend(["", "### Recommended Upgrades"])
        for sg in upgrades["suggestions"]:
            lines.append(f"- `{sg['dependency']}` ({sg['severity']}): align to `>={sg['recommended_version']}`")

    return {
        "tree": tree,
        "conflicts": conflicts,
        "upgrades": upgrades,
        "markdown": "\n".join(lines) + "\n",
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "resolve_dep_tree",
        "description": "Traverse a dependency graph computing max depth, unique packages, and cycles.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "graph": {"type": "object"},
                "roots": {"type": ["array", "null"]},
            },
            "required": ["graph"],
        },
    },
    {
        "name": "detect_diamond_conflicts",
        "description": "Detect shared transitive dependencies required at conflicting SemVer versions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "graph": {"type": "object"},
                "roots": {"type": ["array", "null"]},
            },
            "required": ["graph"],
        },
    },
    {
        "name": "suggest_upgrade_paths",
        "description": "Recommend target versions to resolve diamond version conflicts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "graph": {"type": "object"},
                "roots": {"type": ["array", "null"]},
            },
            "required": ["graph"],
        },
    },
    {
        "name": "render_dep_tree_report",
        "description": "Render a Markdown dependency tree QA report with ASCII tree and upgrade hints.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "graph": {"type": "object"},
                "roots": {"type": ["array", "null"]},
            },
            "required": ["graph"],
        },
    },
]


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")

    if name == "resolve_dep_tree":
        return resolve_dep_tree(graph=args["graph"], roots=args.get("roots"))
    if name == "detect_diamond_conflicts":
        return detect_diamond_conflicts(graph=args["graph"], roots=args.get("roots"))
    if name == "suggest_upgrade_paths":
        return suggest_upgrade_paths(graph=args["graph"], roots=args.get("roots"))
    if name == "render_dep_tree_report":
        return render_dep_tree_report(graph=args["graph"], roots=args.get("roots"))
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool / --args."""
    parser = argparse.ArgumentParser(description="Transitive Dependency Tree & Diamond QA MCP plugin")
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
