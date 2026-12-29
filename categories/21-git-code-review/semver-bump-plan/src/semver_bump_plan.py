"""Workspace multi-package linked SemVer bump and release-wave planner (pure stdlib)."""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict, deque
from typing import Any

PLUGIN_ID = "superai-semver-bump-plan"

BUMP_RANK: dict[str, int] = {"none": 0, "patch": 1, "minor": 2, "major": 3}
RANK_TO_BUMP: dict[int, str] = {0: "none", 1: "patch", 2: "minor", 3: "major"}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "plan_workspace_bumps",
        "description": "Propagate SemVer bumps across workspace dependencies in independent or fixed mode.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "packages": {"type": "array", "items": {"type": "object"}},
                "bumps": {"type": "object"},
                "mode": {"type": "string", "enum": ["independent", "fixed"]},
                "cascade_major_as": {"type": "string", "enum": ["major", "minor", "patch"]},
                "cascade_default": {"type": "string", "enum": ["minor", "patch"]},
            },
            "required": ["packages", "bumps"],
        },
    },
    {
        "name": "compute_release_waves",
        "description": "Schedule packages into parallel topological release waves, flagging cycles if present.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "packages": {"type": "array", "items": {"type": "object"}},
                "only_packages": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["packages"],
        },
    },
    {
        "name": "detect_version_cycles",
        "description": "Detect circular dependency cycles in a workspace package graph.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "packages": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["packages"],
        },
    },
    {
        "name": "render_bump_plan_md",
        "description": "Render a Markdown workspace bump and topological release-wave plan.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "packages": {"type": "array", "items": {"type": "object"}},
                "bumps": {"type": "object"},
                "mode": {"type": "string", "enum": ["independent", "fixed"]},
                "workspace_name": {"type": "string"},
            },
            "required": ["packages", "bumps"],
        },
    },
]


def _parse_semver(version: str) -> tuple[int, int, int, str]:
    raw = str(version).strip()
    prefix = "v" if raw.startswith("v") else ""
    body = raw[1:] if prefix else raw
    match = re.match(r"^(\d+)\.(\d+)\.(\d+)$", body)
    if not match:
        raise ValueError(f"Invalid SemVer string '{version}'; expected X.Y.Z.")
    return int(match.group(1)), int(match.group(2)), int(match.group(3)), prefix


def _apply_bump(version: str, bump: str) -> str:
    major, minor, patch, prefix = _parse_semver(version)
    if bump == "major":
        return f"{prefix}{major + 1}.0.0"
    if bump == "minor":
        return f"{prefix}{major}.{minor + 1}.0"
    if bump == "patch":
        return f"{prefix}{major}.{minor}.{patch + 1}"
    return version


def _normalize_packages(packages: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    if not isinstance(packages, list):
        raise ValueError("'packages' must be a list of package objects.")
    pkg_map: dict[str, dict[str, Any]] = {}
    for raw in packages:
        if not isinstance(raw, dict):
            raise ValueError("Each package entry must be a JSON object.")
        name = str(raw.get("name", "")).strip()
        if not name:
            raise ValueError("Each package entry requires a non-empty 'name'.")
        version = str(raw.get("version", "0.0.0")).strip()
        _parse_semver(version)
        deps = [str(d).strip() for d in (raw.get("deps") or raw.get("dependencies") or []) if str(d).strip()]
        pkg_map[name] = {"name": name, "version": version, "deps": deps}
    return pkg_map


def detect_version_cycles(packages: list[dict[str, Any]]) -> dict[str, Any]:
    """Detect circular dependencies among workspace packages using DFS."""
    pkg_map = _normalize_packages(packages)
    state: dict[str, int] = {}  # 0=unvisited, 1=visiting, 2=done
    stack: list[str] = []
    cycles: list[list[str]] = []
    seen_sigs: set[tuple[str, ...]] = set()

    def dfs(node: str) -> None:
        state[node] = 1
        stack.append(node)
        for dep in pkg_map[node]["deps"]:
            if dep not in pkg_map:
                continue
            dst_state = state.get(dep, 0)
            if dst_state == 0:
                dfs(dep)
            elif dst_state == 1:
                idx = stack.index(dep)
                cycle = stack[idx:] + [dep]
                sig = tuple(sorted(cycle[:-1]))
                if sig not in seen_sigs:
                    seen_sigs.add(sig)
                    cycles.append(cycle)
        stack.pop()
        state[node] = 2

    for pkg_name in sorted(pkg_map):
        if state.get(pkg_name, 0) == 0:
            dfs(pkg_name)

    return {
        "package_count": len(pkg_map),
        "has_cycles": bool(cycles),
        "cycle_count": len(cycles),
        "cycles": cycles,
    }


def compute_release_waves(
    packages: list[dict[str, Any]],
    only_packages: list[str] | None = None,
) -> dict[str, Any]:
    """Topologically group packages into parallel release waves (deps before dependents)."""
    pkg_map = _normalize_packages(packages)
    selected = set(only_packages) & set(pkg_map) if only_packages is not None else set(pkg_map)

    indegree: dict[str, int] = {name: 0 for name in selected}
    dependents: dict[str, list[str]] = defaultdict(list)
    for name in sorted(selected):
        for dep in pkg_map[name]["deps"]:
            if dep in selected:
                indegree[name] += 1
                dependents[dep].append(name)

    waves: list[list[str]] = []
    ready = sorted(name for name, deg in indegree.items() if deg == 0)
    visited = 0

    while ready:
        wave = list(ready)
        waves.append(wave)
        visited += len(wave)
        next_ready: list[str] = []
        for node in wave:
            for dep_of in dependents[node]:
                indegree[dep_of] -= 1
                if indegree[dep_of] == 0:
                    next_ready.append(dep_of)
        ready = sorted(next_ready)

    blocked = sorted(name for name, deg in indegree.items() if deg > 0)
    return {
        "package_count": len(selected),
        "wave_count": len(waves),
        "has_cycle": bool(blocked),
        "blocked_packages": blocked,
        "waves": [{"wave": idx, "packages": pkgs} for idx, pkgs in enumerate(waves, 1)],
    }


def plan_workspace_bumps(
    packages: list[dict[str, Any]],
    bumps: dict[str, str],
    mode: str = "independent",
    cascade_major_as: str = "major",
    cascade_default: str = "patch",
) -> dict[str, Any]:
    """Propagate SemVer bumps across workspace dependency graph."""
    pkg_map = _normalize_packages(packages)
    if not isinstance(bumps, dict):
        raise ValueError("'bumps' must be a JSON object mapping package names to bump levels.")
    if mode not in {"independent", "fixed"}:
        raise ValueError("Mode must be 'independent' or 'fixed'.")
    if cascade_major_as not in {"major", "minor", "patch"}:
        raise ValueError("cascade_major_as must be 'major', 'minor', or 'patch'.")
    if cascade_default not in {"minor", "patch"}:
        raise ValueError("cascade_default must be 'minor' or 'patch'.")

    effective_rank: dict[str, int] = {name: 0 for name in pkg_map}
    reasons: dict[str, list[str]] = {name: [] for name in pkg_map}
    reverse_deps: dict[str, list[str]] = defaultdict(list)

    for name, info in pkg_map.items():
        for dep in info["deps"]:
            if dep in pkg_map:
                reverse_deps[dep].append(name)

    for pkg_name, raw_bump in bumps.items():
        lvl = str(raw_bump).strip().lower()
        if lvl not in BUMP_RANK:
            raise ValueError(f"Invalid bump level '{raw_bump}' for package '{pkg_name}'.")
        if pkg_name not in pkg_map:
            raise ValueError(f"Unknown package '{pkg_name}' in bumps.")
        if BUMP_RANK[lvl] > effective_rank[pkg_name]:
            effective_rank[pkg_name] = BUMP_RANK[lvl]
            reasons[pkg_name].append(f"direct:{lvl}")

    if mode == "fixed":
        highest_rank = max(effective_rank.values(), default=0)
        highest_bump = RANK_TO_BUMP[highest_rank]
        if highest_rank > 0:
            # Find the highest current version across workspace for synchronized lockstep bump.
            best_ver = max(pkg_map.values(), key=lambda p: _parse_semver(p["version"])[:3])["version"]
            synced_next = _apply_bump(best_ver, highest_bump)
            for name in pkg_map:
                if effective_rank[name] < highest_rank:
                    reasons[name].append(f"fixed_lockstep:{highest_bump}")
                effective_rank[name] = highest_rank
            wave_plan = compute_release_waves(packages)
            rows = [
                {
                    "name": name,
                    "current_version": pkg_map[name]["version"],
                    "bump": highest_bump,
                    "next_version": synced_next,
                    "reasons": reasons[name],
                }
                for name in sorted(pkg_map)
            ]
            return {
                "mode": mode,
                "changed_count": len(rows),
                "has_cycle": wave_plan["has_cycle"],
                "packages": rows,
                "waves": wave_plan["waves"],
            }

    # Independent cascade propagation via BFS.
    queue: deque[str] = deque(sorted(name for name, rank in effective_rank.items() if rank > 0))
    while queue:
        src = queue.popleft()
        src_rank = effective_rank[src]
        prop_bump = cascade_major_as if src_rank == BUMP_RANK["major"] else cascade_default
        prop_rank = BUMP_RANK[prop_bump]
        for dependent in reverse_deps[src]:
            note = f"dep:{src}({RANK_TO_BUMP[src_rank]})"
            if note not in reasons[dependent]:
                reasons[dependent].append(note)
            if prop_rank > effective_rank[dependent]:
                effective_rank[dependent] = prop_rank
                queue.append(dependent)

    changed_names = sorted(name for name, rank in effective_rank.items() if rank > 0)
    wave_plan = compute_release_waves(packages, only_packages=changed_names)
    rows_out: list[dict[str, Any]] = []
    for name in sorted(pkg_map):
        bump = RANK_TO_BUMP[effective_rank[name]]
        cur_ver = pkg_map[name]["version"]
        rows_out.append(
            {
                "name": name,
                "current_version": cur_ver,
                "bump": bump,
                "next_version": _apply_bump(cur_ver, bump),
                "reasons": reasons[name],
            }
        )

    return {
        "mode": mode,
        "changed_count": len(changed_names),
        "has_cycle": wave_plan["has_cycle"],
        "packages": rows_out,
        "waves": wave_plan["waves"],
    }


def render_bump_plan_md(
    packages: list[dict[str, Any]],
    bumps: dict[str, str],
    mode: str = "independent",
    workspace_name: str = "workspace",
) -> dict[str, Any]:
    """Render a Markdown workspace SemVer bump and release-wave plan."""
    plan = plan_workspace_bumps(packages, bumps=bumps, mode=mode)
    lines = [
        f"# Workspace Bump Plan: {workspace_name}",
        "",
        f"- Mode: **{plan['mode']}** | Packages bumped: **{plan['changed_count']}** | Cycles: **{plan['has_cycle']}**",
        "",
        "## Version Changes / 版本变更清单",
        "",
        "| Package | Current | Bump | Next | Reason |",
        "| --- | --- | --- | --- | --- |",
    ]
    for row in plan["packages"]:
        reason_txt = ", ".join(row["reasons"]) if row["reasons"] else "-"
        lines.append(
            f"| `{row['name']}` | `{row['current_version']}` | **{row['bump']}** | `{row['next_version']}` | {reason_txt} |"
        )
    if plan["waves"]:
        lines.append("")
        lines.append("## Release Waves / 发布波次")
        lines.append("")
        for wave in plan["waves"]:
            lines.append(f"- Wave {wave['wave']}: " + ", ".join(f"`{p}`" for p in wave["packages"]))

    return {
        "workspace_name": workspace_name,
        "changed_count": plan["changed_count"],
        "has_cycle": plan["has_cycle"],
        "markdown": "\n".join(lines).rstrip() + "\n",
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch MCP tool invocations for semver-bump-plan."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "plan_workspace_bumps":
        return plan_workspace_bumps(
            packages=args.get("packages", []),
            bumps=args.get("bumps", {}),
            mode=str(args.get("mode", "independent")),
            cascade_major_as=str(args.get("cascade_major_as", "major")),
            cascade_default=str(args.get("cascade_default", "patch")),
        )
    if name == "compute_release_waves":
        return compute_release_waves(
            packages=args.get("packages", []),
            only_packages=args.get("only_packages"),
        )
    if name == "detect_version_cycles":
        return detect_version_cycles(packages=args.get("packages", []))
    if name == "render_bump_plan_md":
        return render_bump_plan_md(
            packages=args.get("packages", []),
            bumps=args.get("bumps", {}),
            mode=str(args.get("mode", "independent")),
            workspace_name=str(args.get("workspace_name", "workspace")),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog="semver_bump_plan", description="Workspace SemVer bump planner CLI")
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
