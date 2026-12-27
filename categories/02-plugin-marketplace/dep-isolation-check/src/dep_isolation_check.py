"""SemVer/PEP440 dependency constraint conflict solver and plugin isolation health checker."""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict
from typing import Any

PLUGIN_ID = "superai-dep-isolation-check"

_VER_RE = re.compile(
    r"^v?(?:(?P<epoch>\d+)!)?(?P<release>\d+(?:\.\d+)*)"
    r"(?:[-.]?(?P<pre_type>alpha|beta|rc|a|b|pre)[.-]?(?P<pre_num>\d*))?"
    r"(?:\+[0-9A-Za-z.-]+)?$",
    re.IGNORECASE,
)
_CLAUSE_RE = re.compile(r"^(==|!=|>=|<=|~=|~|\^|>|<)\s*(.+)$")
_PRE_RANK = {"a": 0, "alpha": 0, "b": 1, "beta": 1, "pre": 2, "rc": 2}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "evaluate_spec",
        "description": "Evaluate whether a version string satisfies a SemVer/PEP440 constraint expression.",
        "inputSchema": {
            "type": "object",
            "required": ["version", "constraint"],
            "properties": {
                "version": {"type": "string"},
                "constraint": {"type": "string"},
            },
        },
    },
    {
        "name": "resolve_constraints",
        "description": "Solve plugin dependency constraints, detect conflicts and cycles, and compute load order.",
        "inputSchema": {
            "type": "object",
            "required": ["plugins"],
            "properties": {
                "plugins": {
                    "type": "array",
                    "items": {"type": "object"},
                    "description": "Entries with id, version, optional dependencies map, optional conflicts list.",
                },
            },
        },
    },
    {
        "name": "check_isolation",
        "description": "Audit plugin isolation across namespaces, ports, storage roots, shared globals, and permissions.",
        "inputSchema": {
            "type": "object",
            "required": ["plugins"],
            "properties": {
                "plugins": {"type": "array", "items": {"type": "object"}},
            },
        },
    },
]


def _parse_version(text: str) -> tuple[int, tuple[int, ...], int, int]:
    raw = str(text).strip()
    match = _VER_RE.match(raw)
    if not match:
        raise ValueError(f"Invalid version string: {raw}")
    epoch = int(match.group("epoch") or 0)
    release = tuple(int(p) for p in match.group("release").split("."))
    pre_type = match.group("pre_type")
    if pre_type:
        pre_rank = _PRE_RANK[pre_type.lower()]
        pre_num = int(match.group("pre_num") or 0)
    else:
        pre_rank = 3
        pre_num = 0
    return (epoch, release, pre_rank, pre_num)


def _norm_release(rel_a: tuple[int, ...], rel_b: tuple[int, ...]) -> tuple[tuple[int, ...], tuple[int, ...]]:
    width = max(len(rel_a), len(rel_b), 3)
    return (rel_a + (0,) * (width - len(rel_a)), rel_b + (0,) * (width - len(rel_b)))


def _cmp_ver(a: tuple[int, tuple[int, ...], int, int], b: tuple[int, tuple[int, ...], int, int]) -> int:
    if a[0] != b[0]:
        return 1 if a[0] > b[0] else -1
    ra, rb = _norm_release(a[1], b[1])
    if ra != rb:
        return 1 if ra > rb else -1
    if a[2] != b[2]:
        return 1 if a[2] > b[2] else -1
    if a[3] != b[3]:
        return 1 if a[3] > b[3] else -1
    return 0


def _caret_upper(target: tuple[int, tuple[int, ...], int, int]) -> tuple[int, tuple[int, ...], int, int]:
    epoch, rel, _, _ = target
    padded = rel + (0,) * max(0, 3 - len(rel))
    if padded[0] > 0:
        return (epoch, (padded[0] + 1, 0, 0), 0, 0)
    if padded[1] > 0:
        return (epoch, (0, padded[1] + 1, 0), 0, 0)
    return (epoch, (0, 0, padded[2] + 1), 0, 0)


def _tilde_upper(target: tuple[int, tuple[int, ...], int, int]) -> tuple[int, tuple[int, ...], int, int]:
    epoch, rel, _, _ = target
    if len(rel) >= 2:
        prefix = list(rel[:-1])
        prefix[-1] += 1
        return (epoch, tuple(prefix) + (0,), 0, 0)
    return (epoch, (rel[0] + 1, 0, 0), 0, 0)


def _check_clause(version: tuple[int, tuple[int, ...], int, int], op: str, raw_target: str) -> bool:
    if raw_target == "*":
        return True
    target = _parse_version(raw_target)
    cmp_val = _cmp_ver(version, target)
    if op == "==":
        return cmp_val == 0
    if op == "!=":
        return cmp_val != 0
    if op == ">=":
        return cmp_val >= 0
    if op == "<=":
        return cmp_val <= 0
    if op == ">":
        return cmp_val > 0
    if op == "<":
        return cmp_val < 0
    if op == "^":
        return cmp_val >= 0 and _cmp_ver(version, _caret_upper(target)) < 0
    if op in {"~", "~="}:
        return cmp_val >= 0 and _cmp_ver(version, _tilde_upper(target)) < 0
    raise ValueError(f"Unsupported operator: {op}")


def evaluate_spec(version: str, constraint: str) -> dict[str, Any]:
    parsed_ver = _parse_version(version)
    spec = str(constraint or "*").strip()
    if not spec or spec == "*":
        return {"version": version, "constraint": spec or "*", "satisfied": True, "clauses": []}
    results: list[dict[str, Any]] = []
    all_ok = True
    for raw_clause in (c.strip() for c in spec.split(",") if c.strip()):
        if raw_clause == "*":
            results.append({"clause": raw_clause, "ok": True})
            continue
        match = _CLAUSE_RE.match(raw_clause)
        if not match:
            op, target = "==", raw_clause
        else:
            op, target = match.group(1), match.group(2)
        ok = _check_clause(parsed_ver, op, target)
        results.append({"clause": f"{op}{target}", "ok": ok})
        all_ok = all_ok and ok
    return {"version": version, "constraint": spec, "satisfied": all_ok, "clauses": results}


def _find_cycles(graph: dict[str, list[str]]) -> list[list[str]]:
    state: dict[str, int] = {}
    stack: list[str] = []
    cycles: list[list[str]] = []

    def dfs(node: str) -> None:
        state[node] = 1
        stack.append(node)
        for nxt in sorted(graph.get(node, [])):
            nxt_state = state.get(nxt, 0)
            if nxt_state == 0:
                dfs(nxt)
            elif nxt_state == 1 and nxt in stack:
                idx = stack.index(nxt)
                cycles.append(stack[idx:] + [nxt])
        stack.pop()
        state[node] = 2

    for node in sorted(graph):
        if state.get(node, 0) == 0:
            dfs(node)
    return cycles


def resolve_constraints(plugins: list[dict[str, Any]]) -> dict[str, Any]:
    if not isinstance(plugins, list):
        raise ValueError("plugins must be a list")
    installed: dict[str, dict[str, Any]] = {}
    for entry in plugins:
        if not isinstance(entry, dict) or not entry.get("id") or not entry.get("version"):
            raise ValueError("Each plugin must include id and version")
        pid = str(entry["id"])
        _parse_version(str(entry["version"]))
        installed[pid] = entry

    missing: list[dict[str, str]] = []
    version_conflicts: list[dict[str, Any]] = []
    explicit_conflicts: list[dict[str, str]] = []
    graph: dict[str, list[str]] = {pid: [] for pid in sorted(installed)}

    for pid in sorted(installed):
        plugin = installed[pid]
        deps = plugin.get("dependencies") or {}
        if not isinstance(deps, dict):
            raise ValueError(f"dependencies for {pid} must be an object")
        for dep_id, constraint in sorted(deps.items()):
            if dep_id not in installed:
                missing.append({"plugin": pid, "requires": dep_id, "constraint": str(constraint)})
                continue
            graph[pid].append(dep_id)
            dep_ver = str(installed[dep_id]["version"])
            eval_res = evaluate_spec(dep_ver, str(constraint))
            if not eval_res["satisfied"]:
                version_conflicts.append(
                    {
                        "plugin": pid,
                        "requires": dep_id,
                        "constraint": str(constraint),
                        "installed_version": dep_ver,
                    }
                )
        for bad in plugin.get("conflicts") or []:
            bad_id = str(bad)
            if bad_id in installed:
                explicit_conflicts.append({"plugin": pid, "conflicts_with": bad_id})

    cycles = _find_cycles(graph)
    load_order: list[str] = []
    if not cycles:
        visited: set[str] = set()

        def visit(node: str) -> None:
            if node in visited:
                return
            visited.add(node)
            for dep in sorted(graph.get(node, [])):
                visit(dep)
            load_order.append(node)

        for node in sorted(installed):
            visit(node)

    ok = not (missing or version_conflicts or explicit_conflicts or cycles)
    return {
        "ok": ok,
        "plugin_count": len(installed),
        "missing": missing,
        "version_conflicts": version_conflicts,
        "explicit_conflicts": explicit_conflicts,
        "cycles": cycles,
        "load_order": load_order,
    }


def _norm_root(path_text: str) -> str:
    return path_text.replace("\\", "/").rstrip("/").lower()


def check_isolation(plugins: list[dict[str, Any]]) -> dict[str, Any]:
    if not isinstance(plugins, list):
        raise ValueError("plugins must be a list")

    namespaces: dict[str, list[str]] = defaultdict(list)
    ports: dict[int, list[str]] = defaultdict(list)
    globals_map: dict[str, list[str]] = defaultdict(list)
    storage_entries: list[tuple[str, str]] = []
    findings: list[dict[str, Any]] = []
    score = 100

    for plugin in plugins:
        if not isinstance(plugin, dict) or not plugin.get("id"):
            raise ValueError("Each plugin entry must be an object with 'id'")
        pid = str(plugin["id"])
        ns = str(plugin.get("namespace") or pid).strip().lower()
        namespaces[ns].append(pid)

        for port in plugin.get("ports") or []:
            ports[int(port)].append(pid)
        for gname in plugin.get("shared_globals") or []:
            globals_map[str(gname)].append(pid)
        for root in plugin.get("storage_roots") or []:
            storage_entries.append((pid, _norm_root(str(root))))

        perms = {str(p).lower() for p in (plugin.get("permissions") or [])}
        if {"fs_write", "net_egress"}.issubset(perms) and plugin.get("execution_mode") != "cloud_mcp":
            findings.append(
                {
                    "severity": "medium",
                    "code": "broad_permission_combo",
                    "plugins": [pid],
                    "detail": "Combines fs_write and net_egress outside isolated cloud_mcp.",
                }
            )
            score -= 10
        if "admin" in perms or "*" in perms:
            findings.append(
                {
                    "severity": "high",
                    "code": "wildcard_or_admin_perm",
                    "plugins": [pid],
                    "detail": "Requests unrestricted admin or wildcard permissions.",
                }
            )
            score -= 20

    for ns, owners in sorted(namespaces.items()):
        if len(owners) > 1:
            findings.append({"severity": "high", "code": "namespace_collision", "namespace": ns, "plugins": sorted(owners)})
            score -= 20
    for port, owners in sorted(ports.items()):
        if len(owners) > 1:
            findings.append({"severity": "high", "code": "port_collision", "port": port, "plugins": sorted(owners)})
            score -= 15
    for gname, owners in sorted(globals_map.items()):
        if len(owners) > 1:
            findings.append({"severity": "medium", "code": "shared_global_state", "global": gname, "plugins": sorted(owners)})
            score -= 10

    for i in range(len(storage_entries)):
        pid_a, root_a = storage_entries[i]
        for j in range(i + 1, len(storage_entries)):
            pid_b, root_b = storage_entries[j]
            if pid_a == pid_b:
                continue
            if root_a == root_b or root_a.startswith(root_b + "/") or root_b.startswith(root_a + "/"):
                findings.append(
                    {
                        "severity": "high",
                        "code": "storage_root_overlap",
                        "plugins": sorted([pid_a, pid_b]),
                        "roots": [root_a, root_b],
                    }
                )
                score -= 15

    final_score = max(0, score)
    status = "healthy" if final_score >= 85 and not any(f["severity"] == "high" for f in findings) else "attention"
    return {
        "status": status,
        "health_score": final_score,
        "plugin_count": len(plugins),
        "finding_count": len(findings),
        "findings": findings,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be a JSON object"}
    try:
        if tool_name == "evaluate_spec":
            return {"ok": True, "result": evaluate_spec(args["version"], args["constraint"])}
        if tool_name == "resolve_constraints":
            return {"ok": True, "result": resolve_constraints(args["plugins"])}
        if tool_name == "check_isolation":
            return {"ok": True, "result": check_isolation(args["plugins"])}
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (KeyError, ValueError, TypeError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Dependency conflict solver and isolation checker")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specification JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON string of tool arguments")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.print_help(sys.stderr)
        return 2
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON for --args: {exc}"}, ensure_ascii=False))
        return 1
    out = handle_tool(ns.tool, parsed_args)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
