"""Workspace Package Dependency & Build Orderer (monorepo-pkg-graph).

Pure Python 3.12 stdlib implementation providing:
- Workspace package graph normalization and cycle detection
- Kahn topological build/test wave planner for parallel CI execution
- External dependency version-skew detector
- Transitive downstream impact tracer and Mermaid diagram renderer
"""

from __future__ import annotations

import argparse
from collections import deque
import json
from typing import Any

PLUGIN_ID = "superai-monorepo-pkg-graph"


def _normalize_packages(packages: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    if not isinstance(packages, list) or not packages:
        raise ValueError("'packages' must be a non-empty list of package objects.")
    pkg_map: dict[str, dict[str, Any]] = {}
    for idx, raw in enumerate(packages):
        if not isinstance(raw, dict):
            raise ValueError(f"Package entry at index {idx} must be an object.")
        name = str(raw.get("name", "")).strip()
        if not name:
            raise ValueError(f"Package entry at index {idx} is missing 'name'.")
        if name in pkg_map:
            raise ValueError(f"Duplicate package name '{name}'.")
        deps_raw = raw.get("dependencies") or {}
        if isinstance(deps_raw, list):
            deps = {str(d).strip(): "*" for d in deps_raw if str(d).strip()}
        elif isinstance(deps_raw, dict):
            deps = {str(k).strip(): str(v).strip() for k, v in deps_raw.items() if str(k).strip()}
        else:
            raise ValueError(f"Package '{name}': 'dependencies' must be a dict or list.")
        pkg_map[name] = {
            "name": name,
            "version": str(raw.get("version") or "0.0.0"),
            "path": str(raw.get("path") or name).replace("\\", "/"),
            "dependencies": deps,
        }
    return pkg_map


def _internal_edges(pkg_map: dict[str, dict[str, Any]]) -> tuple[dict[str, list[str]], dict[str, list[str]]]:
    internal_names = set(pkg_map.keys())
    deps_of: dict[str, list[str]] = {n: [] for n in sorted(internal_names)}
    dependents_of: dict[str, list[str]] = {n: [] for n in sorted(internal_names)}

    for name, info in sorted(pkg_map.items()):
        internal_deps = sorted(d for d in info["dependencies"] if d in internal_names and d != name)
        deps_of[name] = internal_deps
        for dep in internal_deps:
            dependents_of[dep].append(name)

    for name in dependents_of:
        dependents_of[name] = sorted(dependents_of[name])
    return deps_of, dependents_of


def plan_build_levels(packages: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute parallelizable topological build levels across workspace packages."""
    pkg_map = _normalize_packages(packages)
    deps_of, dependents_of = _internal_edges(pkg_map)

    in_degree = {name: len(deps_of[name]) for name in deps_of}
    ready = sorted(name for name, deg in in_degree.items() if deg == 0)
    levels: list[list[str]] = []
    ordered: list[str] = []

    while ready:
        wave = list(ready)
        levels.append(wave)
        ordered.extend(wave)
        next_ready: list[str] = []
        for node in wave:
            for dep in dependents_of[node]:
                in_degree[dep] -= 1
                if in_degree[dep] == 0:
                    next_ready.append(dep)
        ready = sorted(next_ready)

    blocked = sorted(set(pkg_map.keys()) - set(ordered))
    return {
        "package_count": len(pkg_map),
        "level_count": len(levels),
        "has_cycle": bool(blocked),
        "cycle_blocked_packages": blocked,
        "build_levels": levels,
        "build_order": ordered,
        "dependencies": deps_of,
    }


def detect_version_skew(
    packages: list[dict[str, Any]],
    include_internal: bool = False,
) -> dict[str, Any]:
    """Detect dependencies pinned to conflicting versions across workspace packages."""
    pkg_map = _normalize_packages(packages)
    internal_names = set(pkg_map.keys())
    usage: dict[str, dict[str, list[str]]] = {}

    for pkg_name, info in sorted(pkg_map.items()):
        for dep_name, ver_spec in info["dependencies"].items():
            if not include_internal and dep_name in internal_names:
                continue
            usage.setdefault(dep_name, {}).setdefault(ver_spec, []).append(pkg_name)

    skewed: list[dict[str, Any]] = []
    for dep_name in sorted(usage):
        versions = usage[dep_name]
        if len(versions) > 1:
            sorted_vers = {v: sorted(pkgs) for v, pkgs in sorted(versions.items())}
            dominant = max(sorted_vers.items(), key=lambda kv: (len(kv[1]), kv[0]))[0]
            skewed.append(
                {
                    "dependency": dep_name,
                    "version_count": len(sorted_vers),
                    "recommended_version": dominant,
                    "versions": sorted_vers,
                }
            )

    return {
        "package_count": len(pkg_map),
        "total_external_deps": len(usage),
        "skew_count": len(skewed),
        "has_skew": bool(skewed),
        "skewed_dependencies": skewed,
    }


def trace_downstream_impact(
    packages: list[dict[str, Any]],
    changed_packages: list[str],
) -> dict[str, Any]:
    """Trace all transitively impacted downstream packages for a change set."""
    if not isinstance(changed_packages, list):
        raise ValueError("'changed_packages' must be a list of package names.")

    pkg_map = _normalize_packages(packages)
    _, dependents_of = _internal_edges(pkg_map)
    direct = sorted({str(p).strip() for p in changed_packages if str(p).strip() in pkg_map})
    unknown = sorted({str(p).strip() for p in changed_packages if str(p).strip() and str(p).strip() not in pkg_map})

    distances: dict[str, int] = {p: 0 for p in direct}
    queue: deque[str] = deque(direct)
    while queue:
        cur = queue.popleft()
        for child in dependents_of.get(cur, []):
            if child not in distances:
                distances[child] = distances[cur] + 1
                queue.append(child)

    downstream = sorted(p for p, d in distances.items() if d > 0)
    all_impacted = sorted(distances.keys())
    return {
        "changed_packages": direct,
        "unknown_packages": unknown,
        "downstream_packages": downstream,
        "all_impacted": all_impacted,
        "impact_ratio_pct": round((len(all_impacted) / len(pkg_map)) * 100.0, 1),
        "distances": {p: distances[p] for p in all_impacted},
    }


def render_workspace_report(
    packages: list[dict[str, Any]],
    changed_packages: list[str] | None = None,
) -> dict[str, Any]:
    """Render a Markdown workspace dependency, build-wave, and skew report."""
    build = plan_build_levels(packages)
    skew = detect_version_skew(packages)
    impact = trace_downstream_impact(packages, changed_packages or []) if changed_packages else None

    pkg_names = sorted(build["dependencies"].keys())
    id_map = {n: f"p{i}" for i, n in enumerate(pkg_names)}
    mermaid_lines = ["flowchart LR"]
    for name in pkg_names:
        mermaid_lines.append(f'  {id_map[name]}["{name}"]')
    for name in pkg_names:
        for dep in build["dependencies"][name]:
            mermaid_lines.append(f"  {id_map[name]} --> {id_map[dep]}")

    lines = [
        "## Monorepo Workspace Report",
        "",
        f"- **Packages**: {build['package_count']} | **Build Levels**: {build['level_count']} | **Has Cycle**: `{build['has_cycle']}`",
        f"- **Version Skew Count**: {skew['skew_count']}",
        "",
        "### Parallel Build Waves",
    ]
    for idx, wave in enumerate(build["build_levels"], start=1):
        lines.append(f"- Wave {idx}: {', '.join(f'`{p}`' for p in wave)}")

    if skew["skewed_dependencies"]:
        lines.extend(["", "### Version Skew Findings"])
        for item in skew["skewed_dependencies"]:
            lines.append(
                f"- `{item['dependency']}`: {item['version_count']} versions (recommended: `{item['recommended_version']}`)"
            )

    if impact is not None:
        lines.extend(["", "### Downstream Impact"])
        lines.append(
            f"- Changed: {', '.join(impact['changed_packages']) or 'none'} | Impacted: {len(impact['all_impacted'])}/{build['package_count']} ({impact['impact_ratio_pct']}%)"
        )

    return {
        "build": build,
        "skew": skew,
        "impact": impact,
        "mermaid": "\n".join(mermaid_lines) + "\n",
        "markdown": "\n".join(lines).strip() + "\n",
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "plan_build_levels",
        "description": "Compute parallel topological build/test levels from workspace package manifests.",
        "inputSchema": {
            "type": "object",
            "properties": {"packages": {"type": "array"}},
            "required": ["packages"],
        },
    },
    {
        "name": "detect_version_skew",
        "description": "Detect external dependencies pinned to conflicting versions across workspace packages.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "packages": {"type": "array"},
                "include_internal": {"type": "boolean", "default": False},
            },
            "required": ["packages"],
        },
    },
    {
        "name": "trace_downstream_impact",
        "description": "Compute all transitively impacted downstream packages from changed packages.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "packages": {"type": "array"},
                "changed_packages": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["packages", "changed_packages"],
        },
    },
    {
        "name": "render_workspace_report",
        "description": "Render a Markdown workspace build-wave, skew, and Mermaid dependency report.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "packages": {"type": "array"},
                "changed_packages": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["packages"],
        },
    },
]


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")

    if name == "plan_build_levels":
        return plan_build_levels(packages=args["packages"])
    if name == "detect_version_skew":
        return detect_version_skew(
            packages=args["packages"],
            include_internal=bool(args.get("include_internal", False)),
        )
    if name == "trace_downstream_impact":
        return trace_downstream_impact(
            packages=args["packages"],
            changed_packages=args["changed_packages"],
        )
    if name == "render_workspace_report":
        return render_workspace_report(
            packages=args["packages"],
            changed_packages=args.get("changed_packages"),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool / --args."""
    parser = argparse.ArgumentParser(description="Workspace Package Dependency & Build Orderer MCP plugin")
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
