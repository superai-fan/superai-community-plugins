"""Pure-stdlib plugin dependency lockfile builder, integrity verifier, and graph resolver."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import deque
from typing import Any

PLUGIN_ID = "superai-plugin-lock-graph"

_SEMVER_RE = re.compile(
    r"^v?(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)"
    r"(?:-([0-9A-Za-z.-]+))?(?:\+([0-9A-Za-z.-]+))?$"
)
_COMP_RE = re.compile(r"^(>=|<=|!=|==|>|<|=|\^|~)?\s*(.+)$")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "build_lockfile",
        "description": "Build a deterministic plugin lockfile with SHA-256 digests, install waves, and conflict checks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "plugins": {"type": "array", "items": {"type": "object"}},
                "artifacts": {"type": "object", "description": "Optional mapping of plugin_id -> raw payload string for hashing."},
                "lockfile_version": {"type": "integer"},
            },
            "required": ["plugins"],
        },
    },
    {
        "name": "verify_lockfile",
        "description": "Verify SHA-256 integrity hashes and completeness of a lockfile against supplied payloads.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "lockfile": {"type": "object"},
                "artifacts": {"type": "object", "description": "Mapping of plugin_id -> raw payload string."},
            },
            "required": ["lockfile", "artifacts"],
        },
    },
    {
        "name": "resolve_install_order",
        "description": "Compute topological install order, parallel install waves, and circular dependency paths.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "graph": {"type": "object", "description": "Mapping of plugin_id -> list of dependency plugin_ids."},
            },
            "required": ["graph"],
        },
    },
    {
        "name": "detect_conflicts",
        "description": "Detect missing dependencies, diamond dependencies, and SemVer range conflicts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "plugins": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["plugins"],
        },
    },
    {
        "name": "diff_lockfiles",
        "description": "Compare old and new lockfiles and compute upgrade/downgrade/hash-change blast radius.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_lockfile": {"type": "object"},
                "new_lockfile": {"type": "object"},
            },
            "required": ["old_lockfile", "new_lockfile"],
        },
    },
]


def _parse_ver(version: str) -> tuple[int, int, int, tuple[str | int, ...]]:
    match = _SEMVER_RE.match(str(version).strip())
    if not match:
        raise ValueError(f"Invalid version: {version!r}")
    maj, mn, pt = int(match.group(1)), int(match.group(2)), int(match.group(3))
    pre_raw = match.group(4) or ""
    pre: tuple[str | int, ...] = tuple(int(p) if p.isdigit() else p for p in pre_raw.split(".")) if pre_raw else ()
    return (maj, mn, pt, pre)


def _cmp_ver(a: tuple[int, int, int, tuple[str | int, ...]], b: tuple[int, int, int, tuple[str | int, ...]]) -> int:
    if a[:3] != b[:3]:
        return -1 if a[:3] < b[:3] else 1
    pa, pb = a[3], b[3]
    if not pa and not pb:
        return 0
    if not pa:
        return 1
    if not pb:
        return -1
    for xa, xb in zip(pa, pb):
        if xa == xb:
            continue
        if isinstance(xa, int) and isinstance(xb, int):
            return -1 if xa < xb else 1
        if isinstance(xa, int):
            return -1
        if isinstance(xb, int):
            return 1
        return -1 if str(xa) < str(xb) else 1
    return 0 if len(pa) == len(pb) else (-1 if len(pa) < len(pb) else 1)


def _satisfies(version: str, constraint: str) -> bool:
    expr = str(constraint).strip()
    if not expr or expr in ("*", "x", "X"):
        return True
    ver = _parse_ver(version)
    for branch in expr.split("||"):
        ok = True
        for token in branch.strip().split():
            match = _COMP_RE.match(token)
            if not match:
                ok = False
                break
            op = match.group(1) or "=="
            raw = match.group(2).strip()
            if raw in ("*", "x", "X"):
                continue
            target = _parse_ver(raw)
            if op == "^":
                if target[0] > 0:
                    hi = (target[0] + 1, 0, 0, (0,))
                elif target[1] > 0:
                    hi = (0, target[1] + 1, 0, (0,))
                else:
                    hi = (0, 0, target[2] + 1, (0,))
                if _cmp_ver(ver, target) < 0 or _cmp_ver(ver, hi) >= 0:
                    ok = False
                    break
            elif op == "~":
                hi = (target[0], target[1] + 1, 0, (0,))
                if _cmp_ver(ver, target) < 0 or _cmp_ver(ver, hi) >= 0:
                    ok = False
                    break
            else:
                cv = _cmp_ver(ver, target)
                if op in ("=", "==") and cv != 0:
                    ok = False
                    break
                if op == "!=" and cv == 0:
                    ok = False
                    break
                if op == ">" and cv <= 0:
                    ok = False
                    break
                if op == ">=" and cv < 0:
                    ok = False
                    break
                if op == "<" and cv >= 0:
                    ok = False
                    break
                if op == "<=" and cv > 0:
                    ok = False
                    break
        if ok:
            return True
    return False


def _sha256_text(text: str) -> str:
    return "sha256-" + hashlib.sha256(text.encode("utf-8")).hexdigest()


def _canonical_plugin_digest(plugin: dict[str, Any]) -> str:
    payload = {
        "id": plugin["id"],
        "version": plugin["version"],
        "dependencies": dict(sorted((plugin.get("dependencies") or {}).items())),
    }
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return _sha256_text(raw)


def _find_cycle(graph: dict[str, list[str]]) -> list[str]:
    state: dict[str, int] = {}
    stack: list[str] = []

    def dfs(node: str) -> list[str]:
        state[node] = 1
        stack.append(node)
        for dep in sorted(graph.get(node, [])):
            if dep not in graph:
                continue
            st = state.get(dep, 0)
            if st == 0:
                cyc = dfs(dep)
                if cyc:
                    return cyc
            elif st == 1:
                idx = stack.index(dep)
                return stack[idx:] + [dep]
        stack.pop()
        state[node] = 2
        return []

    for node in sorted(graph):
        if state.get(node, 0) == 0:
            found = dfs(node)
            if found:
                return found
    return []


def resolve_install_order(graph: dict[str, list[str]]) -> dict[str, Any]:
    """Resolve dependency DAG into install order and parallel install waves."""
    if not isinstance(graph, dict):
        raise ValueError("graph must be an object mapping plugin_id to dependency list")
    nodes = set(graph.keys())
    clean_graph: dict[str, list[str]] = {}
    missing_refs: list[dict[str, str]] = []
    for node, deps in graph.items():
        if not isinstance(deps, list):
            raise ValueError(f"Dependencies for {node!r} must be a list")
        dedup = sorted({str(d) for d in deps})
        clean_graph[str(node)] = [d for d in dedup if d in nodes]
        for d in dedup:
            if d not in nodes:
                missing_refs.append({"plugin": str(node), "missing_dependency": d})

    # Reverse edges: dep -> list of dependents
    dependents: dict[str, list[str]] = {n: [] for n in clean_graph}
    indegree: dict[str, int] = {n: 0 for n in clean_graph}
    for node, deps in clean_graph.items():
        for dep in deps:
            dependents[dep].append(node)
            indegree[node] += 1

    ready = sorted(n for n, deg in indegree.items() if deg == 0)
    queue: deque[str] = deque(ready)
    waves: list[list[str]] = []
    order: list[str] = []

    while queue:
        wave = sorted(queue)
        queue.clear()
        waves.append(wave)
        order.extend(wave)
        next_ready: list[str] = []
        for item in wave:
            for child in dependents[item]:
                indegree[child] -= 1
                if indegree[child] == 0:
                    next_ready.append(child)
        queue.extend(sorted(next_ready))

    has_cycle = len(order) != len(clean_graph)
    cycle_path = _find_cycle(clean_graph) if has_cycle else []
    return {
        "has_cycle": has_cycle,
        "cycle_path": cycle_path,
        "install_order": [] if has_cycle else order,
        "waves": [] if has_cycle else waves,
        "missing_references": missing_refs,
        "total_nodes": len(clean_graph),
    }


def detect_conflicts(plugins: list[dict[str, Any]]) -> dict[str, Any]:
    """Detect missing dependencies, version constraint conflicts, and diamond dependencies."""
    if not isinstance(plugins, list):
        raise ValueError("plugins must be a list of plugin objects")
    by_id: dict[str, dict[str, Any]] = {}
    duplicates: list[str] = []
    for raw in plugins:
        if not isinstance(raw, dict) or not raw.get("id") or not raw.get("version"):
            raise ValueError("Each plugin must be an object with 'id' and 'version'")
        pid = str(raw["id"])
        if pid in by_id:
            duplicates.append(pid)
        by_id[pid] = {
            "id": pid,
            "version": str(raw["version"]),
            "dependencies": {str(k): str(v) for k, v in (raw.get("dependencies") or {}).items()},
        }

    missing: list[dict[str, str]] = []
    version_conflicts: list[dict[str, Any]] = []
    requesters: dict[str, list[tuple[str, str]]] = {}

    for pid, meta in sorted(by_id.items()):
        for dep_id, constraint in sorted(meta["dependencies"].items()):
            requesters.setdefault(dep_id, []).append((pid, constraint))
            if dep_id not in by_id:
                missing.append({"plugin": pid, "dependency": dep_id, "constraint": constraint})
                continue
            resolved_ver = by_id[dep_id]["version"]
            try:
                ok = _satisfies(resolved_ver, constraint)
            except ValueError as exc:
                version_conflicts.append({
                    "dependency": dep_id,
                    "resolved_version": resolved_ver,
                    "requested_by": pid,
                    "constraint": constraint,
                    "reason": str(exc),
                })
                continue
            if not ok:
                version_conflicts.append({
                    "dependency": dep_id,
                    "resolved_version": resolved_ver,
                    "requested_by": pid,
                    "constraint": constraint,
                    "reason": "version_mismatch",
                })

    diamonds: list[dict[str, Any]] = []
    for dep_id, reqs in sorted(requesters.items()):
        if len(reqs) >= 2:
            diamonds.append({
                "dependency": dep_id,
                "consumer_count": len(reqs),
                "constraints": [{"by": r[0], "constraint": r[1]} for r in reqs],
            })

    return {
        "has_conflicts": bool(missing or version_conflicts or duplicates),
        "duplicates": sorted(set(duplicates)),
        "missing": missing,
        "version_conflicts": version_conflicts,
        "diamond_dependencies": diamonds,
    }


def build_lockfile(
    plugins: list[dict[str, Any]],
    artifacts: dict[str, str] | None = None,
    lockfile_version: int = 1,
) -> dict[str, Any]:
    """Build a deterministic lockfile from plugin descriptors and optional raw artifacts."""
    conflicts = detect_conflicts(plugins)
    artifact_map = artifacts or {}
    if not isinstance(artifact_map, dict):
        raise ValueError("artifacts must be an object mapping plugin_id to payload string")

    entries: dict[str, dict[str, Any]] = {}
    graph: dict[str, list[str]] = {}
    for raw in sorted(plugins, key=lambda p: str(p["id"])):
        pid = str(raw["id"])
        ver = str(raw["version"])
        _parse_ver(ver)
        deps = {str(k): str(v) for k, v in sorted((raw.get("dependencies") or {}).items())}
        graph[pid] = list(deps.keys())
        if pid in artifact_map:
            integrity = _sha256_text(str(artifact_map[pid]))
            hash_source = "artifact"
        else:
            integrity = _canonical_plugin_digest({"id": pid, "version": ver, "dependencies": deps})
            hash_source = "manifest"
        entries[pid] = {
            "version": ver,
            "integrity": integrity,
            "hash_source": hash_source,
            "dependencies": deps,
        }

    order = resolve_install_order(graph)
    root_digest = _sha256_text(json.dumps(entries, sort_keys=True, separators=(",", ":")))
    return {
        "lockfile_version": int(lockfile_version),
        "root_integrity": root_digest,
        "package_count": len(entries),
        "install_order": order["install_order"],
        "waves": order["waves"],
        "has_cycle": order["has_cycle"],
        "cycle_path": order["cycle_path"],
        "conflicts": conflicts,
        "packages": entries,
    }


def verify_lockfile(lockfile: dict[str, Any], artifacts: dict[str, str]) -> dict[str, Any]:
    """Verify SHA-256 digests in a lockfile against supplied artifact contents."""
    if not isinstance(lockfile, dict) or not isinstance(lockfile.get("packages"), dict):
        raise ValueError("lockfile must be an object containing 'packages'")
    if not isinstance(artifacts, dict):
        raise ValueError("artifacts must be an object mapping plugin_id to payload string")

    packages: dict[str, Any] = lockfile["packages"]
    verified: list[str] = []
    tampered: list[dict[str, str]] = []
    missing: list[str] = []
    unexpected = sorted(set(str(k) for k in artifacts) - set(packages))

    for pid, meta in sorted(packages.items()):
        if pid not in artifacts:
            missing.append(pid)
            continue
        expected = str(meta.get("integrity", ""))
        actual = _sha256_text(str(artifacts[pid]))
        if expected == actual:
            verified.append(pid)
        else:
            tampered.append({"plugin": pid, "expected": expected, "actual": actual})

    return {
        "valid": not tampered and not missing and not unexpected,
        "verified_count": len(verified),
        "verified": verified,
        "tampered": tampered,
        "missing": missing,
        "unexpected": unexpected,
    }


def _collect_impacted(packages: dict[str, Any], changed: set[str]) -> list[str]:
    reverse: dict[str, set[str]] = {}
    for pid, meta in packages.items():
        for dep_id in (meta.get("dependencies") or {}):
            reverse.setdefault(str(dep_id), set()).add(str(pid))
    seen: set[str] = set()
    queue: deque[str] = deque(sorted(changed))
    while queue:
        cur = queue.popleft()
        for parent in sorted(reverse.get(cur, set())):
            if parent not in seen and parent not in changed:
                seen.add(parent)
                queue.append(parent)
    return sorted(seen)


def diff_lockfiles(old_lockfile: dict[str, Any], new_lockfile: dict[str, Any]) -> dict[str, Any]:
    """Compare old and new lockfiles and compute upgrade blast radius."""
    old_pkgs = old_lockfile.get("packages") if isinstance(old_lockfile, dict) else None
    new_pkgs = new_lockfile.get("packages") if isinstance(new_lockfile, dict) else None
    if not isinstance(old_pkgs, dict) or not isinstance(new_pkgs, dict):
        raise ValueError("Both lockfiles must be objects containing 'packages'")

    added = sorted(set(new_pkgs) - set(old_pkgs))
    removed = sorted(set(old_pkgs) - set(new_pkgs))
    upgraded: list[dict[str, str]] = []
    downgraded: list[dict[str, str]] = []
    hash_changed: list[dict[str, str]] = []
    major_bumps: list[str] = []

    for pid in sorted(set(old_pkgs) & set(new_pkgs)):
        ov, nv = str(old_pkgs[pid]["version"]), str(new_pkgs[pid]["version"])
        oh, nh = str(old_pkgs[pid].get("integrity", "")), str(new_pkgs[pid].get("integrity", ""))
        if ov != nv:
            po, pn = _parse_ver(ov), _parse_ver(nv)
            cmp_val = _cmp_ver(po, pn)
            rec = {"plugin": pid, "from": ov, "to": nv}
            if cmp_val < 0:
                upgraded.append(rec)
                if pn[0] > po[0]:
                    major_bumps.append(pid)
            elif cmp_val > 0:
                downgraded.append(rec)
        elif oh != nh:
            hash_changed.append({"plugin": pid, "old_integrity": oh, "new_integrity": nh})

    changed_ids = set(added) | set(removed) | {u["plugin"] for u in upgraded} | {d["plugin"] for d in downgraded} | {h["plugin"] for h in hash_changed}
    impacted = _collect_impacted(new_pkgs, changed_ids)
    return {
        "has_changes": bool(changed_ids),
        "added": added,
        "removed": removed,
        "upgraded": upgraded,
        "downgraded": downgraded,
        "hash_changed": hash_changed,
        "major_bumps": major_bumps,
        "impacted_dependents": impacted,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "build_lockfile":
            res = build_lockfile(
                args["plugins"],
                artifacts=args.get("artifacts"),
                lockfile_version=int(args.get("lockfile_version", 1)),
            )
        elif tool_name == "verify_lockfile":
            res = verify_lockfile(args["lockfile"], args["artifacts"])
        elif tool_name == "resolve_install_order":
            res = resolve_install_order(args["graph"])
        elif tool_name == "detect_conflicts":
            res = detect_conflicts(args["plugins"])
        elif tool_name == "diff_lockfiles":
            res = diff_lockfiles(args["old_lockfile"], args["new_lockfile"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Plugin lockfile and dependency graph resolver")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, payload)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
