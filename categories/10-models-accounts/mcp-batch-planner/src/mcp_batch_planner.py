"""Pure-stdlib concurrent MCP tool-call dependency DAG and wave planner."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-mcp-batch-planner"

_WRITE_PREFIXES: tuple[str, ...] = (
    "write", "edit", "update", "delete", "remove", "create", "append",
    "patch", "put", "post", "set", "insert", "drop", "rename", "move",
    "apply", "save", "publish", "send", "run",
)
_READ_PREFIXES: tuple[str, ...] = (
    "read", "get", "list", "search", "find", "fetch", "inspect", "check",
    "validate", "lint", "audit", "diff", "query", "count", "stat", "describe",
    "preview", "parse", "analyze", "estimate", "score",
)

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "plan_execution_waves",
        "description": "Schedule MCP tool calls into safe parallel execution waves with conflict and speedup analysis.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "calls": {"type": "array", "items": {"type": "object"}},
                "max_concurrency": {"type": "integer"},
            },
            "required": ["calls"],
        },
    },
    {
        "name": "detect_conflicts",
        "description": "Detect pairwise write-write and read-write resource conflicts across tool calls.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "calls": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["calls"],
        },
    },
    {
        "name": "classify_call_access",
        "description": "Classify each tool call as read or write and resolve its resource footprint.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "calls": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["calls"],
        },
    },
    {
        "name": "validate_dag",
        "description": "Validate explicit depends_on references and detect circular dependencies.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "calls": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["calls"],
        },
    },
]


def _infer_mode(tool_name: str, explicit: str | None) -> str:
    if isinstance(explicit, str) and explicit.lower() in ("read", "write"):
        return explicit.lower()
    low = tool_name.strip().lower()
    first = low.split("_", 1)[0]
    if first in _WRITE_PREFIXES or any(low.startswith(p + "_") for p in _WRITE_PREFIXES):
        return "write"
    if first in _READ_PREFIXES or any(low.startswith(p + "_") for p in _READ_PREFIXES):
        return "read"
    # Conservative default: treat unknown tools as write-bearing.
    return "write"


def _normalize_resource(res: str) -> str:
    return res.strip().replace("\\", "/").rstrip("/").lower()


def _resources_overlap(a: str, b: str) -> bool:
    if a == b or a == "*" or b == "*":
        return True
    if a.endswith("/*") and b.startswith(a[:-1]):
        return True
    if b.endswith("/*") and a.startswith(b[:-1]):
        return True
    return False


def _normalize_calls(calls: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(calls, list) or not calls:
        raise ValueError("calls must be a non-empty list of objects")
    norm: list[dict[str, Any]] = []
    seen: set[str] = set()
    for idx, raw in enumerate(calls):
        if not isinstance(raw, dict):
            raise ValueError(f"call[{idx}] must be an object")
        cid = str(raw.get("id", f"c-{idx}")).strip()
        if not cid:
            raise ValueError(f"call[{idx}] has empty id")
        if cid in seen:
            raise ValueError(f"duplicate call id '{cid}'")
        seen.add(cid)
        tool = str(raw.get("tool", raw.get("name", ""))).strip()
        if not tool:
            raise ValueError(f"call '{cid}' missing 'tool' name")
        mode = _infer_mode(tool, raw.get("mode") or raw.get("access"))
        reads = [_normalize_resource(str(r)) for r in raw.get("reads", []) if str(r).strip()]
        writes = [_normalize_resource(str(w)) for w in raw.get("writes", []) if str(w).strip()]
        res_list = [_normalize_resource(str(x)) for x in raw.get("resources", []) if str(x).strip()]
        if res_list:
            if mode == "write":
                writes.extend(res_list)
            else:
                reads.extend(res_list)
        if not reads and not writes and raw.get("mode") is None and mode == "write":
            # Keep unknown isolated tools from falsely colliding with named resources unless global.
            pass
        deps = [str(d) for d in raw.get("depends_on", [])] if isinstance(raw.get("depends_on"), list) else []
        est_ms = max(1.0, float(raw.get("est_ms", raw.get("latency_ms", 100.0))))
        norm.append({
            "index": idx,
            "id": cid,
            "tool": tool,
            "mode": mode,
            "reads": sorted(set(reads)),
            "writes": sorted(set(writes)),
            "depends_on": deps,
            "est_ms": est_ms,
        })
    return norm


def classify_call_access(calls: list[dict[str, Any]]) -> dict[str, Any]:
    """Classify tool calls into read vs write with resolved footprints."""
    norm = _normalize_calls(calls)
    reads = sum(1 for c in norm if c["mode"] == "read")
    writes = len(norm) - reads
    return {
        "call_count": len(norm),
        "read_count": reads,
        "write_count": writes,
        "calls": [
            {"id": c["id"], "tool": c["tool"], "mode": c["mode"], "reads": c["reads"], "writes": c["writes"]}
            for c in norm
        ],
    }


def validate_dag(calls: list[dict[str, Any]]) -> dict[str, Any]:
    """Validate depends_on edges and detect cycles."""
    norm = _normalize_calls(calls)
    known = {c["id"]: c for c in norm}
    missing: list[dict[str, str]] = []
    for c in norm:
        for dep in c["depends_on"]:
            if dep not in known:
                missing.append({"call_id": c["id"], "missing_dep": dep})

    state: dict[str, int] = {}
    stack: list[str] = []
    cycles: list[list[str]] = []

    def _dfs(node_id: str) -> None:
        state[node_id] = 1
        stack.append(node_id)
        for dep in known[node_id]["depends_on"]:
            if dep not in known:
                continue
            st = state.get(dep, 0)
            if st == 1:
                pos = stack.index(dep)
                cycles.append(stack[pos:] + [dep])
            elif st == 0:
                _dfs(dep)
        stack.pop()
        state[node_id] = 2

    for cid in known:
        if state.get(cid, 0) == 0:
            _dfs(cid)

    return {
        "valid": not missing and not cycles,
        "missing_dependencies": missing,
        "cycles": cycles,
    }


def _pair_conflict(a: dict[str, Any], b: dict[str, Any]) -> str | None:
    # Check write-write overlap
    for wa in a["writes"]:
        for wb in b["writes"]:
            if _resources_overlap(wa, wb):
                return "write_write"
    # Check write-read overlap (a writes what b reads -> RAW; b writes what a reads -> WAR)
    for wa in a["writes"]:
        for rb in b["reads"]:
            if _resources_overlap(wa, rb):
                return "read_after_write"
    for ra in a["reads"]:
        for wb in b["writes"]:
            if _resources_overlap(ra, wb):
                return "write_after_read"
    return None


def detect_conflicts(calls: list[dict[str, Any]]) -> dict[str, Any]:
    """Detect pairwise WW/RAW/WAR resource conflicts preserving input call order."""
    norm = _normalize_calls(calls)
    conflicts: list[dict[str, str]] = []
    for i in range(len(norm)):
        for j in range(i + 1, len(norm)):
            kind = _pair_conflict(norm[i], norm[j])
            if kind is not None:
                conflicts.append({
                    "first_id": norm[i]["id"],
                    "second_id": norm[j]["id"],
                    "conflict_type": kind,
                })
    return {
        "call_count": len(norm),
        "conflict_count": len(conflicts),
        "conflicts": conflicts,
    }


def plan_execution_waves(calls: list[dict[str, Any]], max_concurrency: int = 8) -> dict[str, Any]:
    """Schedule calls into safe parallel waves obeying explicit deps and resource conflicts."""
    if max_concurrency < 1:
        raise ValueError("max_concurrency must be >= 1")
    dag_check = validate_dag(calls)
    if not dag_check["valid"]:
        raise ValueError(f"Invalid call DAG: missing={dag_check['missing_dependencies']}, cycles={dag_check['cycles']}")

    norm = _normalize_calls(calls)
    by_id = {c["id"]: c for c in norm}
    prereqs: dict[str, set[str]] = {c["id"]: set(c["depends_on"]) for c in norm}

    # Add ordering edges for resource conflicts preserving original submission order.
    conflict_list: list[dict[str, str]] = []
    for i in range(len(norm)):
        for j in range(i + 1, len(norm)):
            kind = _pair_conflict(norm[i], norm[j])
            if kind is not None:
                prereqs[norm[j]["id"]].add(norm[i]["id"])
                conflict_list.append({
                    "first_id": norm[i]["id"],
                    "second_id": norm[j]["id"],
                    "conflict_type": kind,
                })

    completed: set[str] = set()
    remaining = {c["id"] for c in norm}
    waves: list[dict[str, Any]] = []

    while remaining:
        ready = sorted(
            [cid for cid in remaining if prereqs[cid] <= completed],
            key=lambda cid: (by_id[cid]["index"]),
        )
        if not ready:
            raise ValueError("Conflict edges combined with explicit depends_on introduced a cycle")
        batch = ready[:max_concurrency]
        wave_ms = max(by_id[cid]["est_ms"] for cid in batch)
        waves.append({
            "wave": len(waves) + 1,
            "call_ids": batch,
            "concurrency": len(batch),
            "est_wave_ms": round(wave_ms, 2),
        })
        completed.update(batch)
        remaining.difference_update(batch)

    serial_ms = round(sum(c["est_ms"] for c in norm), 2)
    parallel_ms = round(sum(w["est_wave_ms"] for w in waves), 2)
    speedup = round((serial_ms / parallel_ms) if parallel_ms > 0 else 1.0, 3)

    return {
        "call_count": len(norm),
        "wave_count": len(waves),
        "conflict_count": len(conflict_list),
        "max_concurrency": max_concurrency,
        "serial_est_ms": serial_ms,
        "parallel_est_ms": parallel_ms,
        "estimated_speedup": speedup,
        "waves": waves,
        "conflicts": conflict_list,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "plan_execution_waves":
            result = plan_execution_waves(args["calls"], max_concurrency=int(args.get("max_concurrency", 8)))
        elif tool_name == "detect_conflicts":
            result = detect_conflicts(args["calls"])
        elif tool_name == "classify_call_access":
            result = classify_call_access(args["calls"])
        elif tool_name == "validate_dag":
            result = validate_dag(args["calls"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Concurrent MCP tool-call wave planner")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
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
